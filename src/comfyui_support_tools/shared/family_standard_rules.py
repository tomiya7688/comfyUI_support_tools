"""既存の家族判定（tensor_model_signals）を再現する標準の署名ルールデータ。

段階1の family_signature_rules の上に、SD1.5 / SDXL / FLUX / Anima の標準ルールを
宣言データとして置く。ファイル・torch・safetensorsを読まず、既存の判定関数は変更しない。
既存の判定との差分（本段階で表現できない条件）は doc/model_family_registry/README.md に記す。
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from src.comfyui_support_tools.shared.family_signature_rules import (
    ANY_DIM,
    UNKNOWN_FAMILY,
    FamilyRuleResult,
    RuleMatch,
    SignatureClause,
    SignatureRule,
    SignatureRuleRegistry,
    resolve_rule_matches,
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
# 対応済みの cross-attention 文脈次元の集合（対応外の次元の判定に使う）
_SUPPORTED_CONTEXT_DIMS = frozenset(dimension for dimension, _ in _UNET_FAMILIES)
# 対応外の SD cross-attention 証拠を表すルールID（家族はunknown）
_UNSUPPORTED_UNET_RULE_ID = "unet-cross-attn-unsupported"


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
#     _shape_of: tensor名に対応する正の整数のshapeを取り出す
#   ]
#   処理: [
#     1: shapesから名前を引き、list/tupleでなければ空を返す
#     2: boolや非整数・0以下の次元が含まれる場合は空を返す
#     3: 全次元が正の整数ならtupleにして返す
#   ]
#   引数: [
#     shapes: tensor名からshapeへの対応
#     name: 取り出すtensor名
#   ]
#   戻り値: [
#     shape: 有効なshape、無効なら空のtuple
#   ]
# }
def _shape_of(shapes: Mapping[str, object], name: str) -> tuple[int, ...]:
    """tensor名のshapeを正の整数tupleとして取り出す。"""
    value = shapes.get(name)
    if not isinstance(value, (list, tuple)) or not value:
        return ()
    for dimension in value:
        if isinstance(dimension, bool) or not isinstance(dimension, int) or dimension <= 0:
            return ()
    return tuple(value)


# {
#   責務: [
#     _unsupported_unet_match: 対応外のSD cross-attentionを、入力畳み込みと同居する場合だけunknownの一致として作る
#   ]
#   処理: [
#     1: 320チャネルの入力畳み込みが無ければ一致しないとして None を返す
#     2: 出力次元が320/640/1280で文脈次元が対応外のcross-attentionを名前順に集める
#     3: 1つも無ければNoneを返し、あれば未対応の証拠としてRuleMatchを作る
#   ]
#   引数: [
#     shapes: tensor名からshapeへの対応（Noneなら空）
#   ]
#   戻り値: [
#     match: 対応外の証拠のRuleMatch、無ければNone
#   ]
# }
def _unsupported_unet_match(shapes: Mapping[str, object] | None) -> RuleMatch | None:
    """対応外のSD cross-attention証拠をunknownの一致として作る。"""
    if not shapes:
        return None
    names = sorted(name for name in shapes if isinstance(name, str))
    # 入力畳み込みは既存の判定と同じく、320チャネルの3x3を要求する
    has_input_conv = False
    unsupported: list[str] = []
    for name in names:
        shape = _shape_of(shapes, name)
        if (
            re.fullmatch(_UNET_INPUT_CONV_KEY, name)
            and len(shape) == 4
            and shape[0] == 320
            and shape[2:] == (3, 3)
        ):
            has_input_conv = True
        if (
            re.fullmatch(_UNET_CROSS_ATTN_KEY, name)
            and len(shape) == 2
            and shape[0] in _UNET_OUTPUT_DIMS
            and shape[1] not in _SUPPORTED_CONTEXT_DIMS
        ):
            unsupported.append(name)
    if not has_input_conv or not unsupported:
        return None
    return RuleMatch(
        rule_id=_UNSUPPORTED_UNET_RULE_ID,
        family=UNKNOWN_FAMILY,
        version=1,
        matched_keys=tuple(unsupported),
    )


# {
#   責務: [
#     _StandardSignatureRegistry: 標準ルールの一致に、対応外のSD cross-attention証拠を競合として加えるregistry
#   ]
#   処理: [
#     1: 登録済みルールの評価結果（一致一覧）を得る
#     2: 対応外のSD cross-attention証拠があれば一致一覧へ加える
#     3: 合わせた一致をresolve_rule_matchesで1つの家族判定へ解決する
#   ]
#   フィールド: [ なし（SignatureRuleRegistryの_rulesを継承する） ]
#   補足: [
#     対応外の証拠は種別に依らず扱う（標準のSD系ルールが全種別に適用されるのと同じ）
#     対応済みの一致と並ぶことで、競合解決から消えず unknown になる
#   ]
# }
class _StandardSignatureRegistry(SignatureRuleRegistry):
    """標準ルールの評価に、対応外のSD cross-attention証拠を保持するregistry。"""

    # {
    #   責務: [
    #     evaluate: 標準ルールと対応外の証拠を合わせて家族を判定する
    #   ]
    #   処理: [
    #     1: 親registryのevaluateで登録済みルールの評価結果を得る
    #     2: 対応外の証拠が無ければその結果を返す
    #     3: 対応外の証拠があれば一致一覧に加え、resolve_rule_matchesで解決する
    #   ]
    #   引数: [
    #     shapes: tensor名からshapeへの対応（Noneなら空）
    #     kind: 判定対象のモデル種別の値
    #   ]
    #   戻り値: [
    #     result: 解決後の家族・理由・一致一覧
    #   ]
    # }
    def evaluate(self, shapes: Mapping[str, object] | None, kind: str) -> FamilyRuleResult:
        """標準ルールの一致と対応外の証拠を合わせて家族を判定する。"""
        base = super().evaluate(shapes, kind)
        unsupported = _unsupported_unet_match(shapes)
        if unsupported is None:
            return base
        return resolve_rule_matches((*base.matches, unsupported))


# {
#   責務: [
#     build_standard_registry: 標準の署名ルールを登録したregistryを作る
#   ]
#   処理: [
#     1: SD系・FLUX系・Anima のルールを順に並べる
#     2: 対応外の証拠を保持する_StandardSignatureRegistryへ登録した結果を返す
#   ]
#   引数: []
#   戻り値: [
#     registry: 標準ルールを登録済みの SignatureRuleRegistry（実体は _StandardSignatureRegistry）
#   ]
#   エラー: [ ValueError: rule_idが重複する場合（標準ルールの定義誤り） ]
# }
def build_standard_registry() -> SignatureRuleRegistry:
    """標準の署名ルールを登録したregistryを作る。"""
    return _StandardSignatureRegistry(_sd_unet_rules() + _flux_rules() + _anima_rules())
