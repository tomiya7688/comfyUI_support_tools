"""Infer architecture evidence from tensor names and shapes, without weights."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence


_FULL_CONTEXT = re.compile(
    r"^(?P<prefix>(?:model\.diffusion_model\.|diffusion_model\.|unet\.)?)"
    r"(?:input_blocks|output_blocks|middle_block|down_blocks|up_blocks|mid_block)"
    r"\..*\.attn2\.to_[kv]\.weight$"
)
_LORA_CONTEXT = re.compile(
    r"^lora_unet_(?:input_blocks|output_blocks|middle_block|down_blocks|up_blocks|mid_block)"
    r"_.*_attn2_to_[kv]\.lora_down\.weight$"
    r"|^(?:base_model\.model\.)?(?:unet\.)?"
    r"(?:input_blocks|output_blocks|middle_block|down_blocks|up_blocks|mid_block)"
    r"\..*\.attn2\.to_[kv]\.(?:lora_down|lora_A)\.weight$"
)
_TRANSFORMER_PREFIXES = ("", "model.diffusion_model.", "diffusion_model.", "net.", "transformer.")


# {
# 責務: [ _shape: 指定テンソルの形状を安全に取り出す ]
# 処理: [ 1: 存在しなければ空を返す, 2: 正の整数の列でなければ空を返す, 3: tupleで返す ]
# 引数: [ shapes: テンソル名から形状への対応, name: テンソル名 ]
# 戻り値: [ shape: 形状のtuple（不正なら空） ]
# }
def _shape(shapes: Mapping[str, Sequence[int]], name: str) -> tuple[int, ...]:
    value = shapes.get(name, ())
    if not isinstance(value, (list, tuple)) or any(type(dimension) is not int or dimension <= 0 for dimension in value):
        return ()
    return tuple(value)


# {
# 責務: [ _has_sd_input: SD系UNetの入力convの形状があるか判定する ]
# 処理: [ 1: 候補のテンソル名を順に確認する, 2: 形状が[320, 4/8/9, 3, 3]なら真を返す ]
# 引数: [ shapes: テンソル形状, prefix: テンソル名の接頭辞 ]
# 戻り値: [ found: 一致すればTrue ]
# }
def _has_sd_input(shapes: Mapping[str, Sequence[int]], prefix: str) -> bool:
    for name in ("input_blocks.0.0.weight", "conv_in.weight"):
        shape = _shape(shapes, prefix + name)
        if len(shape) == 4 and shape[0] == 320 and shape[1] in {4, 8, 9} and shape[2:] == (3, 3):
            return True
    return False


# {
# 責務: [ _paired_lora: LoRAのdownに対応するupテンソルが整合するか判定する ]
# 処理: [ 1: down名からup名を作る, 2: up形状が2次元でdownの入力次元と一致し、出力が320・640・1280のいずれかか確認する ]
# 引数: [ shapes: テンソル形状, name: down側のテンソル名, down: down側の形状 ]
# 戻り値: [ paired: 整合すればTrue ]
# }
def _paired_lora(shapes: Mapping[str, Sequence[int]], name: str, down: tuple[int, ...]) -> bool:
    up_name = name.replace(".lora_down.weight", ".lora_up.weight").replace(".lora_A.weight", ".lora_B.weight")
    up = _shape(shapes, up_name)
    return len(up) == 2 and up[1] == down[0] and up[0] in {320, 640, 1280}


# {
# 責務: [ _unet_signals: UNet系テンソル（full・LoRA）からcross-attention次元の信号を作る ]
# 処理: [ 1: 2次元テンソルを候補にする, 2: fullならSD入力の形状を、LoRAなら対応upを確認する, 3: 次元が1つならSD1.5(768)・SDXL(2048)へ対応づけ、競合や未知はunknownにする ]
# 引数: [ shapes: テンソル形状 ]
# 戻り値: [ signals: (家族, 理由)のlist ]
# }
def _unet_signals(shapes: Mapping[str, Sequence[int]]) -> list[tuple[str, str]]:
    entries = []
    for name in shapes:
        shape = _shape(shapes, name)
        if len(shape) != 2:
            continue
        full = _FULL_CONTEXT.fullmatch(name)
        if full and shape[0] in {320, 640, 1280} and _has_sd_input(shapes, full.group("prefix")):
            entries.append((name, shape[1]))
        elif _LORA_CONTEXT.fullmatch(name) and _paired_lora(shapes, name, shape):
            entries.append((name, shape[1]))
    dimensions = {dimension for _, dimension in entries}
    if not dimensions:
        return []
    if len(dimensions) != 1:
        return [("unknown", f"Tensor UNet cross-attention dimensions conflict: {sorted(dimensions)}.")]
    dimension = next(iter(dimensions))
    family = {768: "sd1.5", 2048: "sdxl"}.get(dimension)
    if family is None:
        return [("unknown", f"Tensor UNet cross-attention dimension {dimension} is not a supported SD1.x/SDXL base signature.")]
    return [(family, f"tensor {entries[0][0]!r} has cross-attention input dimension {dimension}; architectural family evidence, not an exact model release.")]


# {
# 責務: [ _transformer_signals: Anima・FLUX系のtransformer形状から信号を作る ]
# 処理: [ 1: 接頭辞ごとにAnima形状を照合し、LLM adapterの有無で判定する, 2: FLUX形状を照合し、Chroma固有キーがあればunknownにする ]
# 引数: [ shapes: テンソル形状 ]
# 戻り値: [ signals: (家族, 理由)のlist ]
# }
def _transformer_signals(shapes: Mapping[str, Sequence[int]]) -> list[tuple[str, str]]:
    signals = []
    for prefix in _TRANSFORMER_PREFIXES:
        anima = {
            "blocks.0.mlp.layer1.weight": (8192, 2048),
            "x_embedder.proj.1.weight": (2048, 68),
        }
        if all(_shape(shapes, prefix + key) == value for key, value in anima.items()):
            if _shape(shapes, prefix + "llm_adapter.blocks.0.cross_attn.q_proj.weight") == (1024, 1024):
                signals.append(("anima", f"tensor layout at {prefix!r} combines the Anima 2B backbone and LLM adapter signatures."))
            else:
                signals.append(("unknown", "Cosmos-like tensor backbone lacks the supported Anima LLM adapter signature."))
        flux = {
            "img_in.weight": (3072, 64),
            "txt_in.weight": (3072, 4096),
            "double_blocks.0.img_attn.qkv.weight": (9216, 3072),
            "double_blocks.0.txt_attn.qkv.weight": (9216, 3072),
        }
        if all(_shape(shapes, prefix + key) == value for key, value in flux.items()):
            if any(key.startswith(prefix + "distilled_guidance_layer.") for key in shapes):
                signals.append(("unknown", "Flux-like tensor layout also contains Chroma-specific distilled guidance; family is ambiguous."))
            else:
                signals.append(("flux", f"tensor layout at {prefix!r} matches FLUX.1 base image/text projections and double-stream QKV shapes."))
    return signals


# {
# 責務: [ tensor_family_signals: テンソル形状から独立した家族信号を返す ]
# 処理: [ 1: 形状が空なら空listを返す, 2: UNet信号とtransformer信号を連結する ]
# 引数: [ shapes: テンソル形状（None可） ]
# 戻り値: [ signals: (家族, 理由)のlist。競合の解決は呼出し側が行う ]
# }
def tensor_family_signals(shapes: Mapping[str, Sequence[int]] | None) -> list[tuple[str, str]]:
    """Return independent family signals; the caller resolves conflicting evidence."""
    if not shapes:
        return []
    return _unet_signals(shapes) + _transformer_signals(shapes)
