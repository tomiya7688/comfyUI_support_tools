"""Tests for the standard signature rules (#443 stage 2): regression against the existing signal logic and fixture-only extension."""

import unittest

from src.comfyui_support_tools.shared.family_signature_rules import (
    ANY_DIM,
    UNKNOWN_FAMILY,
    SignatureClause,
    SignatureRule,
)
from src.comfyui_support_tools.shared.family_standard_rules import build_standard_registry
from src.comfyui_support_tools.shared.tensor_model_signals import tensor_family_signals

_KIND = "checkpoint"
_SD_INPUT = "model.diffusion_model.input_blocks.0.0.weight"
_SD_ATTN = "model.diffusion_model.input_blocks.1.1.transformer_blocks.0.attn2.to_k.weight"


# {
# 責務: [ _sd_shapes: SD系のUNetの入力畳み込みとcross-attentionの最小tensor集合を作る ]
# 処理: [ 1: 320チャネル入力畳み込みを加える 2: 指定した次元のcross-attentionを加える ]
# 引数: [ output_dim: cross-attentionの出力次元, context_dim: cross-attentionの入力（文脈）次元 ]
# 戻り値: [ shapes: tensor名からshapeへの対応 ]
# }
def _sd_shapes(output_dim: int, context_dim: int) -> dict[str, list[int]]:
    """SD系のUNetを表す最小のtensor shape集合を作る。"""
    return {_SD_INPUT: [320, 4, 3, 3], _SD_ATTN: [output_dim, context_dim]}


# {
# 責務: [ _flux_shapes: FLUX.1 base の射影とdouble-stream QKVのtensor集合を作る ]
# 処理: [ 1: 既存判定と同じ4つのtensor shapeを並べる ]
# 引数: []
# 戻り値: [ shapes: tensor名からshapeへの対応 ]
# }
def _flux_shapes() -> dict[str, list[int]]:
    """FLUX.1 base を表す最小のtensor shape集合を作る。"""
    return {
        "img_in.weight": [3072, 64],
        "txt_in.weight": [3072, 4096],
        "double_blocks.0.img_attn.qkv.weight": [9216, 3072],
        "double_blocks.0.txt_attn.qkv.weight": [9216, 3072],
    }


# {
# 責務: [ _anima_shapes: Anima（backbone と LLM adapter）のtensor集合を作る ]
# 処理: [ 1: backbone の固定 shape を並べる 2: LLM adapter の q_proj を加える（with_adapter時） ]
# 引数: [ with_adapter: LLM adapter を含めるか ]
# 戻り値: [ shapes: tensor名からshapeへの対応 ]
# }
def _anima_shapes(with_adapter: bool) -> dict[str, list[int]]:
    """Anima を表すtensor shape集合を作る。"""
    shapes = {
        "blocks.0.mlp.layer1.weight": [8192, 2048],
        "x_embedder.proj.1.weight": [2048, 68],
    }
    if with_adapter:
        shapes["llm_adapter.blocks.0.cross_attn.q_proj.weight"] = [1024, 1024]
    return shapes


# {
# 責務: [ _legacy_family: 既存の判定関数の結果を家族1つへ畳み込む ]
# 処理: [ 1: tensor_family_signalsの家族集合を作る 2: 家族が1つだけならその値、それ以外はunknownを返す ]
# 引数: [ shapes: tensor名からshapeへの対応 ]
# 戻り値: [ family: 既存判定の家族の値 ]
# }
def _legacy_family(shapes: dict[str, list[int]] | None) -> str:
    """既存の判定関数の結果を家族の値へ畳み込む。"""
    families = {family for family, _ in tensor_family_signals(shapes)}
    return next(iter(families)) if len(families) == 1 else UNKNOWN_FAMILY


# {
# 責務: [ StandardRuleRegressionTest: 標準ルールと既存判定が同じ家族を返すことを確かめる ]
# フィールド: [ registry: 標準ルールのregistry ]
# }
class StandardRuleRegressionTest(unittest.TestCase):
    """標準ルールが既存の判定（tensor_model_signals）と同じ家族を返すことを確かめる。"""

    # {
    # 責務: [ setUp: 標準ルールのregistryを準備する ]
    # 処理: [ 1: build_standard_registryでregistryを作り、テストのfieldへ保持する ]
    # 引数: []
    # 戻り値: [ None ]
    # }
    def setUp(self) -> None:
        """標準ルールのregistryを準備する。"""
        self.registry = build_standard_registry()

    # {
    # 責務: [ _assert_same_family: 標準ルールと既存判定の家族が期待値と一致するか確かめる ]
    # 処理: [ 1: 標準ルールの判定結果を期待値と比べる, 2: 既存判定の結果を期待値と比べる ]
    # 引数: [ shapes: tensor shapeの辞書（Noneも可）, expected: 期待する家族名 ]
    # 戻り値: [ None ]
    # }
    def _assert_same_family(self, shapes: dict[str, list[int]] | None, expected: str) -> None:
        """標準ルールと既存判定が、同じ期待家族を返すことを確かめる。"""
        self.assertEqual(self.registry.evaluate(shapes, _KIND).family, expected)
        self.assertEqual(_legacy_family(shapes), expected)

    # {
    # 責務: [ test_sd15_positive_matches_legacy: SD1.5の正例が両方の判定でsd1.5になることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sd15_positive_matches_legacy(self) -> None:
        """SD1.5（cross-attention 768）の正例は両方でsd1.5になる。"""
        self._assert_same_family(_sd_shapes(320, 768), "sd1.5")

    # {
    # 責務: [ test_sdxl_positive_matches_legacy: SDXLの正例が両方の判定でsdxlになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sdxl_positive_matches_legacy(self) -> None:
        """SDXL（cross-attention 2048）の正例は両方でsdxlになる。"""
        self._assert_same_family(_sd_shapes(640, 2048), "sdxl")

    # {
    # 責務: [ test_sd_cross_attention_near_match_is_unknown: cross-attention 1024の近似例がunknownになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sd_cross_attention_near_match_is_unknown(self) -> None:
        """cross-attention 1024の近似例は両方でunknownになる。"""
        self._assert_same_family(_sd_shapes(640, 1024), UNKNOWN_FAMILY)

    # {
    # 責務: [ test_sd_output_dimension_near_match_is_unknown: 出力次元321の近似例がunknownになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sd_output_dimension_near_match_is_unknown(self) -> None:
        """出力次元が対応外（321）の近似例は両方でunknownになる。"""
        self._assert_same_family(_sd_shapes(321, 768), UNKNOWN_FAMILY)

    # {
    # 責務: [ test_sd_conflicting_dimensions_are_unknown: SD1.5とSDXLの次元競合がunknownになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sd_conflicting_dimensions_are_unknown(self) -> None:
        """SD1.5とSDXLの次元が同時に現れる競合は両方でunknownになる。"""
        shapes = {
            **_sd_shapes(320, 768),
            "model.diffusion_model.middle_block.1.transformer_blocks.0.attn2.to_v.weight": [
                640,
                2048,
            ],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_supported_and_unsupported_cross_attention_conflict_is_unknown: 対応済みと対応外のcross-attentionが同居する時にunknownになり、対応外の証拠が残ることを確かめる ]
    # 処理: [ 1: 768（対応済み）と1024（対応外）のcross-attentionを含むshapesを用意する, 2: _assert_same_family で両方の家族を確かめる, 3: 一致一覧に対応済みと対応外の両方のルールが残ることを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_supported_and_unsupported_cross_attention_conflict_is_unknown(self) -> None:
        """対応済み（768）と対応外（1024）のcross-attentionが同居すると両方でunknownになり、対応外の証拠も残る。"""
        shapes = {
            **_sd_shapes(320, 768),
            "model.diffusion_model.middle_block.1.transformer_blocks.0.attn2.to_v.weight": [
                640,
                1024,
            ],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)
        rule_ids = {match.rule_id for match in self.registry.evaluate(shapes, _KIND).matches}
        self.assertIn("sd1.5-unet-attn2-320x768", rule_ids)
        self.assertIn("unet-cross-attn-unsupported", rule_ids)

    # {
    # 責務: [ test_flux_positive_matches_legacy: FLUX.1 baseの正例が両方の判定でfluxになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_flux_positive_matches_legacy(self) -> None:
        """FLUX.1 baseの正例は両方でfluxになる。"""
        self._assert_same_family(_flux_shapes(), "flux")

    # {
    # 責務: [ test_chroma_distilled_guidance_is_unknown: Chroma固有のdistilled guidance layerを含む配置がunknownになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_chroma_distilled_guidance_is_unknown(self) -> None:
        """Chroma固有のdistilled guidance layerを含むFLUX様の配置は両方でunknownになる。"""
        shapes = {**_flux_shapes(), "distilled_guidance_layer.in_layer.weight": [3072, 64]}
        self._assert_same_family(shapes, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_chroma_mismatched_prefix_does_not_conflict_with_flux: 完全なFLUX（net.）とdistilled guidance（接頭辞なし）が別接頭辞の時にChromaの証拠を出さず既存判定と同じになることを確かめる ]
    # 処理: [ 1: net.の完全なFLUX署名と接頭辞なしのdistilled guidance tensorを含むshapesを用意する, 2: 標準ルールと既存判定の家族がfluxで一致することを確かめる, 3: 一致一覧にchroma-distilled-guidanceが無いことを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_chroma_mismatched_prefix_does_not_conflict_with_flux(self) -> None:
        """別接頭辞のdistilled guidanceはChroma証拠にならず、既存判定と同じくfluxになる。"""
        shapes = {
            **{f"net.{name}": shape for name, shape in _flux_shapes().items()},
            "distilled_guidance_layer.in_layer.weight": [3072, 64],
        }
        self._assert_same_family(shapes, "flux")
        rule_ids = {match.rule_id for match in self.registry.evaluate(shapes, _KIND).matches}
        self.assertNotIn("chroma-distilled-guidance", rule_ids)

    # {
    # 責務: [ test_chroma_same_prefix_with_complete_flux_is_unknown: 同じ接頭辞の完全なFLUX署名とdistilled guidanceが揃うとunknownになることを確かめる ]
    # 処理: [ 1: net.の完全なFLUX署名とnet.のdistilled guidance tensorを含むshapesを用意する, 2: _assert_same_family で両方の家族がunknownになることを確かめる, 3: 一致一覧にFLUXとChromaの両方が残ることを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_chroma_same_prefix_with_complete_flux_is_unknown(self) -> None:
        """同じ接頭辞で揃った完全なFLUX署名とdistilled guidanceは両方でunknownになり、両方の証拠が残る。"""
        shapes = {
            **{f"net.{name}": shape for name, shape in _flux_shapes().items()},
            "net.distilled_guidance_layer.in_layer.weight": [3072, 64],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)
        rule_ids = {match.rule_id for match in self.registry.evaluate(shapes, _KIND).matches}
        self.assertIn("flux-base-projections", rule_ids)
        self.assertIn("chroma-distilled-guidance", rule_ids)

    # {
    # 責務: [ test_anima_positive_matches_legacy: LLM adapter付きAnimaの正例が両方の判定でanimaになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_anima_positive_matches_legacy(self) -> None:
        """Animaの正例（LLM adapter あり）は両方でanimaになる。"""
        self._assert_same_family(_anima_shapes(with_adapter=True), "anima")

    # {
    # 責務: [ test_anima_without_adapter_is_unknown: LLM adapterの無いbackboneがunknownになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_anima_without_adapter_is_unknown(self) -> None:
        """LLM adapterの無いbackboneは両方でunknownになる。"""
        self._assert_same_family(_anima_shapes(with_adapter=False), UNKNOWN_FAMILY)

    # {
    # 責務: [ test_empty_or_none_shapes_are_unknown: 空・Noneの入力が両方の判定でunknownになることを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_empty_or_none_shapes_are_unknown(self) -> None:
        """入力が空・Noneなら両方でunknownになる。"""
        self._assert_same_family({}, UNKNOWN_FAMILY)
        self._assert_same_family(None, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_flux_mixed_prefix_is_unknown: img_inとtxt_inに別のprefixを混ぜた配置がunknownになることを確かめる ]
    # 処理: [ 1: img_inだけmodel.diffusion_model.を付けた4 tensorのshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_flux_mixed_prefix_is_unknown(self) -> None:
        """img_inとtxt_inの接頭辞が混ざるFLUX様の配置は両方でunknownになる。"""
        shapes = {
            "model.diffusion_model.img_in.weight": [3072, 64],
            "txt_in.weight": [3072, 4096],
            "double_blocks.0.img_attn.qkv.weight": [9216, 3072],
            "double_blocks.0.txt_attn.qkv.weight": [9216, 3072],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_flux_complete_prefix_matches_legacy: 1つのprefixで揃ったFLUX（net.）が両方の判定でfluxになることを確かめる ]
    # 処理: [ 1: 全tensorにnet.を付けたshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_flux_complete_prefix_matches_legacy(self) -> None:
        """全tensorが同じprefix（net.）で揃ったFLUXは両方でfluxになる。"""
        shapes = {f"net.{name}": shape for name, shape in _flux_shapes().items()}
        self._assert_same_family(shapes, "flux")

    # {
    # 責務: [ test_anima_mixed_prefix_is_unknown: backboneとLLM adapterに別のprefixを混ぜた配置がunknownになることを確かめる ]
    # 処理: [ 1: backbone のlayer1だけmodel.diffusion_model.を付けたshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_anima_mixed_prefix_is_unknown(self) -> None:
        """backboneとLLM adapterの接頭辞が混ざるAnimaの配置は両方でunknownになる。"""
        shapes = {
            "model.diffusion_model.blocks.0.mlp.layer1.weight": [8192, 2048],
            "x_embedder.proj.1.weight": [2048, 68],
            "llm_adapter.blocks.0.cross_attn.q_proj.weight": [1024, 1024],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_unsupported_backbone_with_complete_flux_is_unknown: LLM adapterの無い対応外backboneが完全なFLUX署名と同居する時にunknownになることを確かめる ]
    # 処理: [ 1: 接頭辞なしの完全なFLUX署名と、transformer.接頭辞のadapter無しbackboneを含むshapesを用意する, 2: _assert_same_family で両方の家族を確かめる, 3: 一致一覧に対応外backboneの証拠が残ることを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_unsupported_backbone_with_complete_flux_is_unknown(self) -> None:
        """対応外backbone（adapter無し）と完全なFLUX署名が同居すると両方でunknownになり、対応外の証拠も残る。"""
        shapes = {
            **_flux_shapes(),
            "transformer.blocks.0.mlp.layer1.weight": [8192, 2048],
            "transformer.x_embedder.proj.1.weight": [2048, 68],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)
        rule_ids = {match.rule_id for match in self.registry.evaluate(shapes, _KIND).matches}
        self.assertIn("flux-base-projections", rule_ids)
        self.assertIn("unsupported-anima-backbone-without-adapter", rule_ids)

    # {
    # 責務: [ test_sd_mixed_prefix_is_unknown: 入力畳み込みとcross-attentionに別のprefixを混ぜたSD配置がunknownになることを確かめる ]
    # 処理: [ 1: 入力畳み込みは接頭辞なし、cross-attentionはunet.のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sd_mixed_prefix_is_unknown(self) -> None:
        """入力畳み込みとcross-attentionの接頭辞が混ざるSD配置は両方でunknownになる。"""
        shapes = {
            "input_blocks.0.0.weight": [320, 4, 3, 3],
            "unet.input_blocks.1.1.transformer_blocks.0.attn2.to_k.weight": [320, 768],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_unsupported_cross_attention_mixed_prefix_is_not_evidence: 対応外cross-attentionが入力畳み込みと別prefixの時に対応外の証拠とならないことを確かめる ]
    # 処理: [ 1: 入力畳み込みと対応外cross-attentionの接頭辞を変えたshapesを用意する, 2: _assert_same_family で家族を確かめる, 3: 一致一覧に対応外の証拠が無いことを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_unsupported_cross_attention_mixed_prefix_is_not_evidence(self) -> None:
        """入力畳み込みと接頭辞の異なる対応外cross-attentionは、対応外の証拠として一致しない。"""
        shapes = {
            "model.diffusion_model.input_blocks.0.0.weight": [320, 4, 3, 3],
            "unet.input_blocks.1.1.transformer_blocks.0.attn2.to_v.weight": [640, 1024],
        }
        self._assert_same_family(shapes, UNKNOWN_FAMILY)
        rule_ids = {match.rule_id for match in self.registry.evaluate(shapes, _KIND).matches}
        self.assertNotIn("unet-cross-attn-unsupported", rule_ids)

    # {
    # 責務: [ test_sd_complete_prefix_matches_legacy: 1つのprefix（unet.）で揃ったSDが両方の判定でsd1.5になることを確かめる ]
    # 処理: [ 1: 入力畳み込みとcross-attentionにunet.を付けたshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_sd_complete_prefix_matches_legacy(self) -> None:
        """入力畳み込みとcross-attentionが同じprefix（unet.）で揃ったSDは両方でsd1.5になる。"""
        shapes = {
            "unet.input_blocks.0.0.weight": [320, 4, 3, 3],
            "unet.input_blocks.1.1.transformer_blocks.0.attn2.to_k.weight": [320, 768],
        }
        self._assert_same_family(shapes, "sd1.5")

    # {
    # 責務: [ test_anima_near_match_names_are_unknown: "."を任意1文字と誤認しうる近似名のAnimaがunknownになることを確かめる ]
    # 処理: [ 1: 正例のtensor名の「.」を「X」に置き換えたshapesを用意する, 2: 標準ルールの家族がunknownであることを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_anima_near_match_names_are_unknown(self) -> None:
        """「.」を任意1文字とみなすと一致してしまう近似名は、標準ルールでunknownになる。"""
        shapes = {
            "blocksX0XmlpXlayer1Xweight": [8192, 2048],
            "x_embedderXprojX1Xweight": [2048, 68],
            "llm_adapterXblocksX0Xcross_attnXq_projXweight": [1024, 1024],
        }
        self.assertEqual(self.registry.evaluate(shapes, _KIND).family, UNKNOWN_FAMILY)

    # {
    # 責務: [ test_flux_prefix_dot_is_literal: FLUXの接頭辞「net.」の「.」が任意1文字として一致しないことを確かめる ]
    # 処理: [ 1: 接頭辞の「.」を「X」に置き換えた全tensorのshapesを用意する, 2: 標準ルールの家族がunknownであることを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_flux_prefix_dot_is_literal(self) -> None:
        """接頭辞「net.」の「.」は任意1文字として一致せず、netXで揃ったFLUXはunknownになる。"""
        shapes = {f"netX{name}": shape for name, shape in _flux_shapes().items()}
        self.assertEqual(self.registry.evaluate(shapes, _KIND).family, UNKNOWN_FAMILY)


# {
# 責務: [ StandardRuleRegistryTest: 標準ルールの登録内容と拡張性を確かめる ]
# フィールド: [ なし ]
# }
class StandardRuleRegistryTest(unittest.TestCase):
    """標準ルールの登録内容と、fixtureだけで新familyを追加できることを確かめる。"""

    # {
    # 責務: [ test_standard_rule_ids_are_unique_and_complete: 標準ルールのrule IDが重複なく必要な家族を含むことを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_standard_rule_ids_are_unique_and_complete(self) -> None:
        """標準ルールは重複なく登録され、SD1.5/SDXL/FLUX/Chroma/Animaを含む。"""
        registry = build_standard_registry()
        rule_ids = registry.rule_ids
        self.assertEqual(len(rule_ids), len(set(rule_ids)))
        self.assertEqual(len(rule_ids), 9)
        self.assertIn("flux-base-projections", rule_ids)
        self.assertIn("chroma-distilled-guidance", rule_ids)
        self.assertIn("anima-backbone-llm-adapter", rule_ids)

    # {
    # 責務: [ test_fixture_family_registers_without_editing_standard_rules: fixtureの新familyを登録しても標準ルールの判定が変わらないことを確かめる ]
    # 処理: [ 1: 対象のshapesを用意する, 2: _assert_same_family で標準ルールと既存判定の家族を確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_fixture_family_registers_without_editing_standard_rules(self) -> None:
        """fixtureの新familyを登録しても、標準ルールの判定結果は変わらない。"""
        registry = build_standard_registry()
        registry.register(
            SignatureRule(
                rule_id="fixture-new-family",
                family="fixture_new",
                version=1,
                clauses=(SignatureClause(r"fixture_new\.weight", (ANY_DIM, 4)),),
            )
        )
        fixture_result = registry.evaluate({"fixture_new.weight": [8, 4]}, _KIND)
        self.assertEqual(fixture_result.family, "fixture_new")
        self.assertEqual(registry.evaluate(_flux_shapes(), _KIND).family, "flux")
        self.assertEqual(registry.evaluate(_sd_shapes(320, 768), _KIND).family, "sd1.5")

    # {
    # 責務: [ test_registered_sd2_rule_supports_unsupported_cross_attention: 登録したSD2ルールが対応済みと宣言した文脈次元を、対応外の証拠にせず家族sd2として判定することを確かめる ]
    # 処理: [ 1: SD2の署名ルールを登録する, 2: 1024のcross-attentionを含むshapesでsd2になり対応外の証拠が残らないことを確かめる, 3: 登録していない1536のcross-attentionは従来どおり対応外の証拠のunknownになることを確かめる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_registered_sd2_rule_supports_unsupported_cross_attention(self) -> None:
        """登録データで新しく対応したSD2は、対応外の証拠を外して家族sd2になる（判定関数の編集は不要）。"""
        registry = build_standard_registry()
        registry.register(
            SignatureRule(
                rule_id="fixture-sd2-unet-attn2-320x1024",
                family="sd2",
                version=1,
                clauses=(
                    SignatureClause(
                        r"model\.diffusion_model\.input_blocks\.0\.0\.weight",
                        (320, ANY_DIM, 3, 3),
                    ),
                    SignatureClause(
                        r"model\.diffusion_model\.(?:input_blocks|output_blocks|middle_block)\..*\.attn2\.to_[kv]\.weight",
                        (ANY_DIM, 1024),
                    ),
                ),
            )
        )
        # 同じ接頭辞の入力畳み込みと、複数blockの1024 cross-attentionを含める（全件が対応済みとして外れる）
        sd2_shapes = {
            **_sd_shapes(320, 1024),
            "model.diffusion_model.middle_block.1.transformer_blocks.0.attn2.to_v.weight": [
                640,
                1024,
            ],
        }
        sd2_result = registry.evaluate(sd2_shapes, _KIND)
        self.assertEqual(sd2_result.family, "sd2")
        self.assertNotIn("unet-cross-attn-unsupported", {m.rule_id for m in sd2_result.matches})
        # 登録していない文脈次元（1536）は、従来どおり対応外の証拠としてunknownになる
        unsupported_result = registry.evaluate(_sd_shapes(320, 1536), _KIND)
        self.assertEqual(unsupported_result.family, UNKNOWN_FAMILY)
        self.assertIn(
            "unet-cross-attn-unsupported", {m.rule_id for m in unsupported_result.matches}
        )


if __name__ == "__main__":
    unittest.main()
