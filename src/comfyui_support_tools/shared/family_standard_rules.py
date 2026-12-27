"""既存の家族判定（tensor_model_signals）を再現する標準の署名ルールデータ。

段階1の family_signature_rules の上に、SD1.5 / SDXL / FLUX / Anima の標準ルールを
宣言データとして置く。ファイル・torch・safetensorsを読まず、既存の判定関数は変更しない。
標準ルールは接頭辞（prefix）ごとに全clauseを揃えて照合する（接頭辞の混在は一致させない）。
既存の判定との差分（本段階で表現できない条件）は doc/model_family_registry/README.md に記す。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial

from src.comfyui_support_tools.shared.family_signature_rules import (
    ALL_KINDS,
    ANY_DIM,
    UNKNOWN_FAMILY,
    FamilyRuleResult,
    RuleMatch,
    SignatureClause,
    SignatureRule,
    SignatureRuleRegistry,
    match_rule,
    resolve_rule_matches,
)

# UNet（checkpoint と LoRA の接頭辞）の候補。既存の判定と同じく、空の接頭辞も含む
_UNET_PREFIXES = ("model.diffusion_model.", "diffusion_model.", "unet.", "")
# transformer系（FLUX / Anima）の接頭辞の候補。既存の判定と同じ候補を列挙する
_TRANSFORMER_PREFIXES = ("", "model.diffusion_model.", "diffusion_model.", "net.", "transformer.")
# UNet の cross-attention 入力（attn2.to_k / to_v）の tensor 名の接頭辞以降の部分
_UNET_CROSS_ATTN_BODY = r"(?:input_blocks|output_blocks|middle_block|down_blocks|up_blocks|mid_block)\..*\.attn2\.to_[kv]\.weight"
# UNet の入力畳み込み（SD系の320チャネル）の tensor 名の接頭辞以降の部分
_UNET_INPUT_CONV_BODY = r"(?:input_blocks\.0\.0|conv_in)\.weight"
# SD系の cross-attention 次元と、対応する家族
_UNET_FAMILIES = ((768, "sd1.5"), (2048, "sdxl"))
# SD系の cross-attention 出力次元として認める値（既存の判定と同じ）
_UNET_OUTPUT_DIMS = (320, 640, 1280)
# 対応済みの cross-attention 文脈次元の集合（対応外の次元の判定に使う）
_SUPPORTED_CONTEXT_DIMS = frozenset(dimension for dimension, _ in _UNET_FAMILIES)
# 対応外の SD cross-attention 証拠を表すルールID（家族はunknown）
_UNSUPPORTED_UNET_RULE_ID = "unet-cross-attn-unsupported"
# Anima backbone の固定 shape（接頭辞を除いたtensor名と期待shape）
_ANIMA_BACKBONE_KEYS = (
    ("blocks.0.mlp.layer1.weight", (8192, 2048)),
    ("x_embedder.proj.1.weight", (2048, 68)),
)
# Anima の LLM adapter の判定用 tensor 名（接頭辞を除く）と期待shape
_ANIMA_ADAPTER_KEY = "llm_adapter.blocks.0.cross_attn.q_proj.weight"
_ANIMA_ADAPTER_SHAPE = (1024, 1024)
# LLM adapter の無い対応外 Anima backbone の証拠を表すルールID（家族はunknown）
_UNSUPPORTED_ANIMA_RULE_ID = "unsupported-anima-backbone-without-adapter"


# {
#   責務: [
#     _PrefixedRule: 接頭辞ごとに全clauseを揃えた署名ルールを作る標準ルールの定義を表す不変データ
#   ]
#   フィールド: [
#     rule_id: ルールの一意な識別子（展開しても同じ値を使う）
#     prefixes: 試す接頭辞の列（順に照合し、最初に全clauseが一致したものを採用する）
#     build: 接頭辞を受け取り、その接頭辞で揃ったSignatureRuleを返す関数
#     kinds: 適用するモデル種別の集合（ALL_KINDSなら全種別に適用）
#   ]
#   補足: [
#     clauseを独立に照合すると、img_inとtxt_inのように接頭辞が異なるtensorが混ざって一致するため、
#     接頭辞ごとに全clauseを同じ接頭辞で揃えて照合する
#   ]
# }
@dataclass(frozen=True)
class _PrefixedRule:
    """接頭辞ごとに全clauseを揃えて照合する標準ルールの定義。"""

    rule_id: str
    prefixes: tuple[str, ...]
    build: Callable[[str], SignatureRule]
    kinds: frozenset[str] | None = ALL_KINDS


# {
#   責務: [
#     _unet_cross_attn_key: 接頭辞を付けたUNet cross-attention（attn2.to_k / to_v）の tensor 名パターンを作る
#   ]
#   処理: [
#     1: 接頭辞を正規表現として全体一致するようエスケープする
#     2: UNetのcross-attention本体のパターンを後ろに連結する
#   ]
#   引数: [
#     prefix: 照合する接頭辞（空文字も可）
#   ]
#   戻り値: [
#     pattern: 接頭辞付きのcross-attention tensor 名の正規表現
#   ]
# }
def _unet_cross_attn_key(prefix: str) -> str:
    """接頭辞付きのUNet cross-attention tensor名パターンを作る。"""
    return re.escape(prefix) + _UNET_CROSS_ATTN_BODY


# {
#   責務: [
#     _unet_input_conv_key: 接頭辞を付けたUNet入力畳み込みの tensor 名パターンを作る
#   ]
#   処理: [
#     1: 接頭辞を正規表現として全体一致するようエスケープする
#     2: UNetの入力畳み込み本体のパターンを後ろに連結する
#   ]
#   引数: [
#     prefix: 照合する接頭辞（空文字も可）
#   ]
#   戻り値: [
#     pattern: 接頭辞付きの入力畳み込み tensor 名の正規表現
#   ]
# }
def _unet_input_conv_key(prefix: str) -> str:
    """接頭辞付きのUNet入力畳み込みtensor名パターンを作る。"""
    return re.escape(prefix) + _UNET_INPUT_CONV_BODY


# {
#   責務: [
#     _sd_unet_rule: 指定した接頭辞で揃ったSD1.5 / SDXL のUNet署名ルールを作る
#   ]
#   処理: [
#     1: cross-attention と入力畳み込みの clause を同じ接頭辞で作る
#     2: 与えられた rule_id・家族・次元で SignatureRule を組み立てる
#   ]
#   引数: [
#     prefix: 両clauseに付ける接頭辞
#     rule_id: ルールの識別子
#     family: ルールが支持する家族の値
#     output_dim: cross-attentionの出力次元
#     context_dim: cross-attentionの文脈次元
#   ]
#   戻り値: [
#     rule: 接頭辞で揃ったSignatureRule
#   ]
# }
def _sd_unet_rule(
    prefix: str, *, rule_id: str, family: str, output_dim: int, context_dim: int
) -> SignatureRule:
    """接頭辞で揃ったSD系のUNet署名ルールを作る。"""
    return SignatureRule(
        rule_id=rule_id,
        family=family,
        version=1,
        clauses=(
            SignatureClause(_unet_cross_attn_key(prefix), (output_dim, context_dim)),
            SignatureClause(_unet_input_conv_key(prefix), (320, ANY_DIM, 3, 3)),
        ),
        description=f"{family} UNet cross-attention {output_dim}x{context_dim} with 320-channel input conv",
    )


# {
#   責務: [
#     _sd_unet_rules: SD1.5 / SDXL の UNet 署名ルールを次元の組ごとに作る
#   ]
#   処理: [
#     1: cross-attention 次元と家族の組、出力次元の組を走査する
#     2: rule_id を家族・出力次元・cross-attention 次元から決定的に作る
#     3: 接頭辞ごとに全clauseを揃えるルールとして登録する
#   ]
#   引数: []
#   戻り値: [
#     rules: SD系の _PrefixedRule のタプル
#   ]
# }
def _sd_unet_rules() -> tuple[_PrefixedRule, ...]:
    """SD1.5 / SDXL の UNet 署名ルールを作る。"""
    rules: list[_PrefixedRule] = []
    for context_dim, family in _UNET_FAMILIES:
        for output_dim in _UNET_OUTPUT_DIMS:
            rule_id = f"{family}-unet-attn2-{output_dim}x{context_dim}"
            rules.append(
                _PrefixedRule(
                    rule_id=rule_id,
                    prefixes=_UNET_PREFIXES,
                    build=partial(
                        _sd_unet_rule,
                        rule_id=rule_id,
                        family=family,
                        output_dim=output_dim,
                        context_dim=context_dim,
                    ),
                )
            )
    return tuple(rules)


# {
#   責務: [
#     _flux_base_clauses: 指定した接頭辞で揃ったFLUX.1 base の署名clauseを作る
#   ]
#   処理: [
#     1: image/text 射影と double-stream QKV の clause を同じ接頭辞で作る
#   ]
#   引数: [
#     prefix: 全clauseに付ける接頭辞
#   ]
#   戻り値: [
#     clauses: FLUX.1 base の SignatureClause のタプル
#   ]
# }
def _flux_base_clauses(prefix: str) -> tuple[SignatureClause, ...]:
    """接頭辞で揃ったFLUX.1 base の署名clauseを作る。"""
    return (
        SignatureClause(re.escape(prefix) + r"img_in\.weight", (3072, 64)),
        SignatureClause(re.escape(prefix) + r"txt_in\.weight", (3072, 4096)),
        SignatureClause(
            re.escape(prefix) + r"double_blocks\.0\.img_attn\.qkv\.weight", (9216, 3072)
        ),
        SignatureClause(
            re.escape(prefix) + r"double_blocks\.0\.txt_attn\.qkv\.weight", (9216, 3072)
        ),
    )


# {
#   責務: [
#     _flux_base_rule: 指定した接頭辞で揃ったFLUX.1 base の署名ルールを作る
#   ]
#   処理: [
#     1: _flux_base_clauses で接頭辞付きのclauseを作る
#     2: FLUX.1 base の SignatureRule を組み立てる
#   ]
#   引数: [
#     prefix: 全clauseに付ける接頭辞
#   ]
#   戻り値: [
#     rule: 接頭辞で揃ったFLUX.1 base のSignatureRule
#   ]
# }
def _flux_base_rule(prefix: str) -> SignatureRule:
    """接頭辞で揃ったFLUX.1 base の署名ルールを作る。"""
    return SignatureRule(
        rule_id="flux-base-projections",
        family="flux",
        version=1,
        clauses=_flux_base_clauses(prefix),
        description="FLUX.1 base image/text projections and double-stream QKV shapes",
    )


# {
#   責務: [
#     _chroma_rule: 指定した接頭辞で、完全なFLUX署名と揃ったChroma distilled guidance layer の署名ルールを作る
#   ]
#   処理: [
#     1: FLUX.1 base と同じ接頭辞のclause（_flux_base_clauses）を全て含める
#     2: distilled_guidance_layer の tensor 名を同じ接頭辞で加える
#     3: unknown の家族として SignatureRule を組み立てる
#   ]
#   引数: [
#     prefix: 全clauseに付ける接頭辞
#   ]
#   戻り値: [
#     rule: Chroma の SignatureRule（家族は unknown、FLUX署名が同じ接頭辞で揃う時だけ一致する）
#   ]
# }
def _chroma_rule(prefix: str) -> SignatureRule:
    """同じ接頭辞の完全なFLUX署名とdistilled guidanceが揃うChroma署名ルールを作る。"""
    return SignatureRule(
        rule_id="chroma-distilled-guidance",
        family="unknown",
        version=1,
        clauses=(
            *_flux_base_clauses(prefix),
            SignatureClause(
                re.escape(prefix) + r"distilled_guidance_layer\..*\.weight", (ANY_DIM, ANY_DIM)
            ),
        ),
        description="Chroma-specific distilled guidance layer on a complete FLUX-like layout; ambiguous",
    )


# {
#   責務: [
#     _flux_rules: FLUX.1 base と、それと衝突させる Chroma の署名ルールを作る
#   ]
#   処理: [
#     1: FLUX.1 base を接頭辞ごとに全clauseを揃えるルールとして作る
#     2: Chroma の distilled guidance layer を unknown の家族として持つルールを作る
#     3: FLUX と Chroma が同時に一致したら競合として unknown になる構成を返す
#   ]
#   引数: []
#   戻り値: [
#     rules: FLUX系の _PrefixedRule のタプル
#   ]
# }
def _flux_rules() -> tuple[_PrefixedRule, ...]:
    """FLUX と Chroma の署名ルールを作る。"""
    flux = _PrefixedRule(
        rule_id="flux-base-projections",
        prefixes=_TRANSFORMER_PREFIXES,
        build=_flux_base_rule,
    )
    # Chroma 固有の distilled guidance layer は unknown として登録し、FLUX と競合させる
    chroma = _PrefixedRule(
        rule_id="chroma-distilled-guidance",
        prefixes=_TRANSFORMER_PREFIXES,
        build=_chroma_rule,
    )
    return (flux, chroma)


# {
#   責務: [
#     _anima_rule: 指定した接頭辞で揃ったAnima（2B backbone と LLM adapter）の署名ルールを作る
#   ]
#   処理: [
#     1: backbone の固定 shape と LLM adapter の固定 shape の clause を同じ接頭辞で作る
#     2: Anima の SignatureRule を組み立てる
#   ]
#   引数: [
#     prefix: 全clauseに付ける接頭辞
#   ]
#   戻り値: [
#     rule: 接頭辞で揃ったAnima のSignatureRule
#   ]
# }
def _anima_rule(prefix: str) -> SignatureRule:
    """接頭辞で揃ったAnima の署名ルールを作る。"""
    return SignatureRule(
        rule_id="anima-backbone-llm-adapter",
        family="anima",
        version=1,
        clauses=(
            *(
                SignatureClause(re.escape(prefix) + re.escape(key), shape)
                for key, shape in _ANIMA_BACKBONE_KEYS
            ),
            SignatureClause(
                re.escape(prefix) + re.escape(_ANIMA_ADAPTER_KEY), _ANIMA_ADAPTER_SHAPE
            ),
        ),
        description="Anima 2B backbone combined with the LLM adapter signature",
    )


# {
#   責務: [
#     _anima_rules: Anima（2B backbone と LLM adapter）の署名ルールを作る
#   ]
#   処理: [
#     1: backbone の固定 shape と LLM adapter の固定 shape を接頭辞ごとに揃えるルールとして作る
#     2: LLM adapter が無い場合は一致しないため、対応外の証拠として別に扱う
#   ]
#   引数: []
#   戻り値: [
#     rules: Anima の _PrefixedRule のタプル
#   ]
# }
def _anima_rules() -> tuple[_PrefixedRule, ...]:
    """Anima の署名ルールを作る。"""
    return (
        _PrefixedRule(
            rule_id="anima-backbone-llm-adapter",
            prefixes=_TRANSFORMER_PREFIXES,
            build=_anima_rule,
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
#     _is_covered: 一致した登録ルールのclauseが、tensor名とshapeを対応済みとして受け入れるかを判定する
#   ]
#   処理: [
#     1: 各一致ルールのclauseについて、期待shapeの次元数が合い、key_patternがtensor名に全一致するかを確かめる
#     2: 期待shapeの各次元（ANY_DIMを含む）がshapeと一致するかを確かめる
#     3: 1つでも受け入れるclauseがあればTrueを返し、無ければFalseを返す
#   ]
#   引数: [
#     name: 判定するtensor名
#     shape: tensor名に対応する有効なshape（無効なら空のtuple）
#     covering_rules: 一致した登録ルールの列
#   ]
#   戻り値: [
#     covered: 登録ルールが対応済みとして受け入れるならTrue、無ければFalse
#   ]
# }
def _is_covered(name: str, shape: tuple[int, ...], covering_rules: Sequence[SignatureRule]) -> bool:
    """一致した登録ルールがこのtensorを対応済みとして受け入れるかを返す。"""
    if not shape:
        return False
    for rule in covering_rules:
        for clause in rule.clauses:
            if len(clause.expected_shape) != len(shape):
                continue
            if re.fullmatch(clause.key_pattern, name) is None:
                continue
            if all(
                expected is ANY_DIM or expected == actual
                for expected, actual in zip(clause.expected_shape, shape, strict=True)
            ):
                return True
    return False


# {
#   責務: [
#     _unsupported_unet_match: 対応外のSD cross-attentionを、同じ接頭辞の入力畳み込みと同居し登録ルールに覆われない場合だけunknownの一致として作る
#   ]
#   処理: [
#     1: 接頭辞ごとに、320チャネルの入力畳み込みと対応外のcross-attentionが揃うかを確かめる
#     2: 出力次元が320/640/1280で文脈次元が対応外のcross-attentionを名前順に集める
#     3: 集めたもののうち、一致した登録ルールが受け入れるtensorを除く
#     4: 残った対応外の証拠があればRuleMatchを返し、無ければNoneを返す
#   ]
#   引数: [
#     shapes: tensor名からshapeへの対応（Noneなら空）
#     covering_rules: 一致した登録ルールの列（対応済みとして受け入れられたtensorの判定に使う）
#   ]
#   戻り値: [
#     match: 対応外の証拠のRuleMatch、無ければNone
#   ]
# }
def _unsupported_unet_match(
    shapes: Mapping[str, object] | None, covering_rules: Sequence[SignatureRule]
) -> RuleMatch | None:
    """対応外のSD cross-attention証拠をunknownの一致として作る。"""
    if not shapes:
        return None
    names = sorted(name for name in shapes if isinstance(name, str))
    for prefix in _UNET_PREFIXES:
        input_conv_pattern = re.compile(_unet_input_conv_key(prefix))
        cross_attn_pattern = re.compile(_unet_cross_attn_key(prefix))
        # 入力畳み込みは既存の判定と同じく、320チャネルの3x3を要求する（同じ接頭辞で揃える）
        has_input_conv = False
        unsupported: list[str] = []
        for name in names:
            shape = _shape_of(shapes, name)
            if (
                input_conv_pattern.fullmatch(name)
                and len(shape) == 4
                and shape[0] == 320
                and shape[2:] == (3, 3)
            ):
                has_input_conv = True
            if (
                cross_attn_pattern.fullmatch(name)
                and len(shape) == 2
                and shape[0] in _UNET_OUTPUT_DIMS
                and shape[1] not in _SUPPORTED_CONTEXT_DIMS
            ):
                unsupported.append(name)
        # 登録ルールが受け入れたtensorは対応済みとして外し、残りだけを対応外の証拠にする
        uncovered = [
            name
            for name in unsupported
            if not _is_covered(name, _shape_of(shapes, name), covering_rules)
        ]
        if has_input_conv and uncovered:
            return RuleMatch(
                rule_id=_UNSUPPORTED_UNET_RULE_ID,
                family=UNKNOWN_FAMILY,
                version=1,
                matched_keys=tuple(uncovered),
            )
    return None


# {
#   責務: [
#     _unsupported_anima_match: LLM adapterの無い対応外Anima backboneを、同じ接頭辞でunknownの一致として作る
#   ]
#   処理: [
#     1: 接頭辞ごとに、backboneの固定shapeが揃い、LLM adapterの固定shapeが無いかを確かめる
#     2: 登録ルールが受け入れるbackboneのtensorを除き、残りがある最初の接頭辞について、そのtensor名を並べてRuleMatchを作る
#     3: 条件を満たす接頭辞が無ければNoneを返す
#   ]
#   引数: [
#     shapes: tensor名からshapeへの対応（Noneなら空）
#     covering_rules: 一致した登録ルールの列（対応済みとして受け入れられたtensorの判定に使う）
#   ]
#   戻り値: [
#     match: 対応外の証拠のRuleMatch、無ければNone
#   ]
# }
def _unsupported_anima_match(
    shapes: Mapping[str, object] | None, covering_rules: Sequence[SignatureRule]
) -> RuleMatch | None:
    """LLM adapterの無い対応外Anima backboneをunknownの一致として作る。"""
    if not shapes:
        return None
    for prefix in _TRANSFORMER_PREFIXES:
        backbone_ok = all(
            _shape_of(shapes, prefix + key) == shape for key, shape in _ANIMA_BACKBONE_KEYS
        )
        if not backbone_ok:
            continue
        if _shape_of(shapes, prefix + _ANIMA_ADAPTER_KEY) == _ANIMA_ADAPTER_SHAPE:
            continue
        uncovered = tuple(
            prefix + key
            for key, _ in _ANIMA_BACKBONE_KEYS
            if not _is_covered(prefix + key, _shape_of(shapes, prefix + key), covering_rules)
        )
        if not uncovered:
            continue
        return RuleMatch(
            rule_id=_UNSUPPORTED_ANIMA_RULE_ID,
            family=UNKNOWN_FAMILY,
            version=1,
            matched_keys=uncovered,
        )
    return None


# {
#   責務: [
#     _match_prefixed: 接頭辞ごとに全clauseを揃えて照合し、最初に一致した揃えたルールとRuleMatchを返す
#   ]
#   処理: [
#     1: ルールの接頭辞を順に試し、各接頭辞で揃えた SignatureRule を作る
#     2: match_rule で全clauseが一致するかを確かめる
#     3: 一致した最初の接頭辞の揃えたルールとRuleMatchを返し、どの接頭辞でも一致しなければNoneを返す
#   ]
#   引数: [
#     rule: 照合する _PrefixedRule
#     shapes: tensor名からshapeへの対応
#   ]
#   戻り値: [
#     found: 一致した揃えたSignatureRuleとRuleMatchの組、一致しなければNone
#   ]
# }
def _match_prefixed(
    rule: _PrefixedRule, shapes: Mapping[str, object]
) -> tuple[SignatureRule, RuleMatch] | None:
    """接頭辞ごとに揃えたルールのうち、最初に一致したものを返す。"""
    for prefix in rule.prefixes:
        built = rule.build(prefix)
        match = match_rule(built, shapes)
        if match is not None:
            return built, match
    return None


# {
#   責務: [
#     _StandardSignatureRegistry: 標準ルールを接頭辞ごとに照合し、対応外の証拠を競合として加えるregistry
#   ]
#   処理: [
#     1: 登録済みルールを種別に応じて選び、接頭辞付きルールは接頭辞ごとの照合で一致を得る
#     2: 対応外のSD cross-attention証拠と対応外Anima backboneの証拠があれば一致一覧へ加える
#     3: 合わせた一致をresolve_rule_matchesで1つの家族判定へ解決する
#   ]
#   フィールド: [ なし（SignatureRuleRegistryの_rulesを継承する） ]
#   補足: [
#     対応外の証拠は種別に依らず扱う（標準のルールが全種別に適用されるのと同じ）
#     対応済みの一致と並ぶことで、競合解決から消えず unknown になる
#   ]
# }
class _StandardSignatureRegistry(SignatureRuleRegistry):
    """標準ルールの評価に、接頭辞ごとの照合と対応外の証拠を加えるregistry。"""

    # {
    #   責務: [
    #     evaluate: 標準ルールと対応外の証拠を合わせて家族を判定する
    #   ]
    #   処理: [
    #     1: shapesがNoneなら空の対応として扱う
    #     2: 種別が適用対象のルールを登録順に選び、接頭辞付きルールは_match_prefixedで照合する
    #     3: 一致したルールを対応済みの証拠として集め、登録データで対応済みと宣言されたtensorの判定に使う
    #     4: 対応外の証拠（SD cross-attention・Anima backbone）を、一致した登録ルールに覆われない分だけ一致一覧に加える
    #     5: 一致一覧をresolve_rule_matchesで解決する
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
        shape_map: Mapping[str, object] = {} if shapes is None else shapes
        matches: list[RuleMatch] = []
        matched_rules: list[SignatureRule] = []
        for rule in self._rules:
            if rule.kinds is not None and kind not in rule.kinds:
                continue
            # 接頭辞付きルールは接頭辞ごとに揃えて照合し、通常のルールは従来どおり照合する
            if isinstance(rule, _PrefixedRule):
                found = _match_prefixed(rule, shape_map)
                if found is None:
                    continue
                built, match = found
            else:
                match = match_rule(rule, shape_map)
                if match is None:
                    continue
                built = rule
            matches.append(match)
            matched_rules.append(built)
        # 登録ルールが対応済みと受け入れたtensorは、対応外の証拠から外す（登録データで拡張できる）
        for unsupported in (
            _unsupported_unet_match(shapes, matched_rules),
            _unsupported_anima_match(shapes, matched_rules),
        ):
            if unsupported is not None:
                matches.append(unsupported)
        return resolve_rule_matches(matches)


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
