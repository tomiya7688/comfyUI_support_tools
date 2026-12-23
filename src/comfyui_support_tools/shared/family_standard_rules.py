"""既存の家族判定（tensor_model_signals）を再現する標準の署名ルールデータ。

段階1の family_signature_rules の上に、SD1.5 / SDXL / FLUX / Anima の標準ルールを
宣言データとして置く。ファイル・torch・safetensorsを読まず、既存の判定関数は変更しない。
既存の判定との差分（本段階で表現できない条件）は doc/model_family_registry/README.md に記す。
"""

from __future__ import annotations

from src.comfyui_support_tools.shared.family_signature_rules import (
    ANY_DIM,
    SignatureClause,
    SignatureRule,
    SignatureRuleRegistry,
)

# 既存の判定と同じく、checkpoint と LoRA の接頭辞のうち checkpoint 側だけを表す
_UNET_PREFIX = r"(?:model\.diffusion_model\.|diffusion_model\.|unet\.)?"
# UNet の cross-attention 入力（attn2.to_k / to_v）の tensor 名パターン
_UNET_CROSS_ATTN_KEY = (
    _UNET_PREFIX
    + r"(?:input_blocks|output_blocks|middle_block|down_blocks|up_blocks|mid_block)\..*\.attn2\.to_[kv]\.weight"
)
# UNet の入力畳み込み（SD系の320チャネル）の tensor 名パターン
_UNET_INPUT_CONV_KEY = _UNET_PREFIX + r"(?:input_blocks\.0\.0|conv_in)\.weight"
# transformer系（FLUX / Anima）の接頭辞。既存の判定と同じ候補を列挙する
_TRANSFORMER_PREFIX = r"(?:(?:model\.diffusion_model\.|diffusion_model\.|net\.|transformer\.)?)"
# SD系の cross-attention 次元と、対応する家族
_UNET_FAMILIES = ((768, "sd1.5"), (2048, "sdxl"))
# SD系の cross-attention 出力次元として認める値（既存の判定と同じ）
_UNET_OUTPUT_DIMS = (320, 640, 1280)


# {
#   責務: [
#     _sd_unet_rules: SD1.5 / SDXL の UNet 署名ルールを次元の組ごとに作る
#   ]
#   処理: [
#     1: cross-attention 次元と家族の組、出力次元の組を走査する
#     2: 入力畳み込み（320チャネル）と cross-attention の clause を持つルールを作る
#     3: rule_id を家族・出力次元・cross-attention 次元から決定的に作る
#   ]
#   引数: []
#   戻り値: [
#     rules: SD系の SignatureRule のタプル
#   ]
# }
def _sd_unet_rules() -> tuple[SignatureRule, ...]:
    """SD1.5 / SDXL の UNet 署名ルールを作る。"""
    rules: list[SignatureRule] = []
    for context_dim, family in _UNET_FAMILIES:
        for output_dim in _UNET_OUTPUT_DIMS:
            rules.append(
                SignatureRule(
                    rule_id=f"{family}-unet-attn2-{output_dim}x{context_dim}",
                    family=family,
                    version=1,
                    clauses=(
                        SignatureClause(_UNET_CROSS_ATTN_KEY, (output_dim, context_dim)),
                        SignatureClause(_UNET_INPUT_CONV_KEY, (320, ANY_DIM, 3, 3)),
                    ),
                    description=f"{family} UNet cross-attention {output_dim}x{context_dim} with 320-channel input conv",
                )
            )
    return tuple(rules)


# {
#   責務: [
#     _flux_rules: FLUX.1 base と、それと衝突させる Chroma の署名ルールを作る
#   ]
#   処理: [
#     1: FLUX.1 base の image/text 射影と double-stream QKV の clause を持つルールを作る
#     2: Chroma の distilled guidance layer を unknown の家族として持つルールを作る
#     3: FLUX と Chroma が同時に一致したら競合として unknown になる構成を返す
#   ]
#   引数: []
#   戻り値: [
#     rules: FLUX系の SignatureRule のタプル
#   ]
# }
def _flux_rules() -> tuple[SignatureRule, ...]:
    """FLUX と Chroma の署名ルールを作る。"""
    flux = SignatureRule(
        rule_id="flux-base-projections",
        family="flux",
        version=1,
        clauses=(
            SignatureClause(_TRANSFORMER_PREFIX + r"img_in\.weight", (3072, 64)),
            SignatureClause(_TRANSFORMER_PREFIX + r"txt_in\.weight", (3072, 4096)),
            SignatureClause(
                _TRANSFORMER_PREFIX + r"double_blocks\.0\.img_attn\.qkv\.weight", (9216, 3072)
            ),
            SignatureClause(
                _TRANSFORMER_PREFIX + r"double_blocks\.0\.txt_attn\.qkv\.weight", (9216, 3072)
            ),
        ),
        description="FLUX.1 base image/text projections and double-stream QKV shapes",
    )
    # Chroma 固有の distilled guidance layer は unknown として登録し、FLUX と競合させる
    chroma = SignatureRule(
        rule_id="chroma-distilled-guidance",
        family="unknown",
        version=1,
        clauses=(
            SignatureClause(
                _TRANSFORMER_PREFIX + r"distilled_guidance_layer\..*\.weight", (ANY_DIM, ANY_DIM)
            ),
        ),
        description="Chroma-specific distilled guidance layer; FLUX-like layout is ambiguous",
    )
    return (flux, chroma)


# {
#   責務: [
#     _anima_rules: Anima（2B backbone と LLM adapter）の署名ルールを作る
#   ]
#   処理: [
#     1: backbone の固定 shape と LLM adapter の固定 shape の clause を持つルールを作る
#     2: LLM adapter が無い場合は一致しないため unknown になる構成を返す
#   ]
#   引数: []
#   戻り値: [
#     rules: Anima の SignatureRule のタプル
#   ]
# }
def _anima_rules() -> tuple[SignatureRule, ...]:
    """Anima の署名ルールを作る。"""
    return (
        SignatureRule(
            rule_id="anima-backbone-llm-adapter",
            family="anima",
            version=1,
            clauses=(
                SignatureClause(
                    _TRANSFORMER_PREFIX + r"blocks\.0\.mlp\.layer1\.weight", (8192, 2048)
                ),
                SignatureClause(_TRANSFORMER_PREFIX + r"x_embedder\.proj\.1\.weight", (2048, 68)),
                SignatureClause(
                    _TRANSFORMER_PREFIX + r"llm_adapter\.blocks\.0\.cross_attn\.q_proj\.weight",
                    (1024, 1024),
                ),
            ),
            description="Anima 2B backbone combined with the LLM adapter signature",
        ),
    )


# {
#   責務: [
#     build_standard_registry: 標準の署名ルールを登録したregistryを作る
#   ]
#   処理: [
#     1: SD系・FLUX系・Anima のルールを順に並べる
#     2: SignatureRuleRegistry へ登録した結果を返す
#   ]
#   引数: []
#   戻り値: [
#     registry: 標準ルールを登録済みの SignatureRuleRegistry
#   ]
#   エラー: [ ValueError: rule_idが重複する場合（標準ルールの定義誤り） ]
# }
def build_standard_registry() -> SignatureRuleRegistry:
    """標準の署名ルールを登録したregistryを作る。"""
    return SignatureRuleRegistry(_sd_unet_rules() + _flux_rules() + _anima_rules())
