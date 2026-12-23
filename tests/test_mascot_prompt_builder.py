"""Tests for the deterministic mascot prompt builder."""

import re
import unittest
from datetime import datetime, timezone

from src.comfyui_support_tools.shared.contracts.mascot_profile import (
    MascotAccessory,
    MascotExpression,
    MascotForm,
    MascotKind,
    MascotMaterial,
    MascotProfile,
    MascotProvenance,
    MascotVariant,
    PaletteColor,
)
from src.comfyui_support_tools.shared.contracts.mascot_prompt import AdoptedItem
from src.comfyui_support_tools.shared.mascot_prompt_builder import build_mascot_prompt

# 人物向けの語（出力に含めてはいけない語）
_PERSON_WORDS = re.compile(r"\b(?:body|outfit|underwear|age)\b", re.IGNORECASE)


# {
#   責務: [_profile: 採用項目の並びを確認できる固定のマスコットprofileを作る]
#   処理: [形状・代表色・質感・表情・小道具・差分・negative_termsを持つprofileを返す]
#   引数: []
#   戻り値: [MascotProfile: テスト用profile]
# }
def _profile() -> MascotProfile:
    return MascotProfile(
        mascot_id="ghost-test",
        display_name="おばけくん",
        kind=MascotKind.GHOST,
        form=MascotForm(
            outline="round",
            size_impression="small",
            limb_count=2,
            has_feet=False,
            description="soft cloud shape",
        ),
        # 割合は意図的に順不同で入れ、降順の並べ替えを確認する
        palette=(
            PaletteColor(hex="#0808F8", ratio=0.1),
            PaletteColor(hex="#F80808", ratio=0.5),
            PaletteColor(hex="#08F808", ratio=0.3),
            PaletteColor(hex="#F8F808", ratio=0.05),
        ),
        material=MascotMaterial(finish="translucent", description=""),
        expression=MascotExpression(eyes="dot", mouth="smile", description=""),
        accessories=(
            MascotAccessory(name="hat", position="top"),
            MascotAccessory(name="scarf"),
        ),
        variants=(
            MascotVariant(
                variant_id="winter",
                name="冬",
                palette=(PaletteColor(hex="#FFFFFF", ratio=0.9),),
                season="winter",
                pose="waving",
                material=MascotMaterial(finish="fabric"),
            ),
        ),
        negative_terms=("realistic", "human face"),
        provenance=MascotProvenance(created_at=datetime(2026, 1, 1, tzinfo=timezone.utc)),
    )


# {
#   責務: [_fields: 採用項目の項目名だけを順序どおりに取り出す]
#   処理: [adoptedの各項目のfieldを並べる]
#   引数: [result: プロンプト展開の結果]
#   戻り値: [list[str]: 項目名の一覧]
# }
def _fields(result) -> list[str]:
    return [item.field for item in result.adopted]


# {
#   責務: [MascotPromptBuilderTest: prompt builderの決定性・項目順・由来記録・人物語の除外を確認する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [同一入力の再現、固定順序、variant適用と由来、不正variant、人物向け語の不在、negative_termsの順序を検証する]
# }
class MascotPromptBuilderTest(unittest.TestCase):
    # {
    #   責務: [test_same_input_gives_same_result: 同じ入力で同じ結果が返ることを確認する]
    #   処理: [同じprofileとvariantで2回展開し、prompt・negative_prompt・adoptedが一致することを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_same_input_gives_same_result(self) -> None:
        first = build_mascot_prompt(_profile(), "winter")
        second = build_mascot_prompt(_profile(), "winter")
        self.assertEqual(first, second)

    # {
    #   責務: [test_item_order_is_fixed: 項目の順序が kind → form → palette → material → expression → 小道具 の順になることを確認する]
    #   処理: [variant無しで展開し、採用項目の項目名が固定順序と一致することを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_item_order_is_fixed(self) -> None:
        result = build_mascot_prompt(_profile())
        self.assertEqual(
            _fields(result),
            [
                "kind",
                "form.outline",
                "form.size_impression",
                "form.limb_count",
                "form.has_feet",
                "form.description",
                "palette",
                "palette",
                "palette",
                "material",
                "expression.eyes",
                "expression.mouth",
                "accessory:hat",
                "accessory:scarf",
            ],
        )

    # {
    #   責務: [test_palette_is_top_n_by_ratio: 代表色が割合の降順の上位N色だけになることを確認する]
    #   処理: [max_palette_colors=2で展開し、割合の高い2色が#RRGGBBの順で採用されることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_palette_is_top_n_by_ratio(self) -> None:
        result = build_mascot_prompt(_profile(), max_palette_colors=2)
        palette_values = [item.value for item in result.adopted if item.field == "palette"]
        self.assertEqual(palette_values, ["#F80808", "#08F808"])

    # {
    #   責務: [test_include_palette_false_skips_palette: include_palette=Falseで代表色を含めないことを確認する]
    #   処理: [include_palette=Falseで展開し、paletteの項目が無いことを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_include_palette_false_skips_palette(self) -> None:
        result = build_mascot_prompt(_profile(), include_palette=False)
        self.assertNotIn("palette", _fields(result))

    # {
    #   責務: [test_every_item_records_source: 採用項目すべてに由来が入ることを確認する]
    #   処理: [variant無しの全項目のsourceがprofileであることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_every_item_records_source(self) -> None:
        result = build_mascot_prompt(_profile())
        self.assertTrue(result.adopted)
        for item in result.adopted:
            self.assertIsInstance(item, AdoptedItem)
            self.assertEqual(item.source, "profile")

    # {
    #   責務: [test_variant_overrides_and_records_source: variantの上書きが適用され、由来がvariant:<id>になることを確認する]
    #   処理: [variant指定で展開し、代表色・質感は上書き値、季節・ポーズは注記として由来付きで採用されることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_variant_overrides_and_records_source(self) -> None:
        result = build_mascot_prompt(_profile(), "winter")
        by_field = {item.field: item for item in result.adopted}
        self.assertEqual(by_field["palette"].value, "#FFFFFF")
        self.assertEqual(by_field["palette"].source, "variant:winter")
        self.assertEqual(by_field["material"].value, "fabric texture")
        self.assertEqual(by_field["material"].source, "variant:winter")
        self.assertEqual(by_field["expression.eyes"].source, "profile")
        self.assertEqual(by_field["variant.season"].value, "winter")
        self.assertEqual(by_field["variant.pose"].source, "variant:winter")
        self.assertEqual(by_field["kind"].source, "profile")

    # {
    #   責務: [test_unknown_variant_raises_value_error: 存在しないvariant_idでValueErrorになることを確認する]
    #   処理: [存在しないIDで展開し、ValueErrorを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 期待したValueErrorが出ない場合]
    # }
    def test_unknown_variant_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            build_mascot_prompt(_profile(), "summer")

    # {
    #   責務: [test_person_words_are_absent: 出力に人物向けの語が一切含まれないことを確認する]
    #   処理: [variant付きで展開し、prompt・negative_prompt・採用項目の値に人物語が無いことを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 人物向けの語が含まれる場合]
    # }
    def test_person_words_are_absent(self) -> None:
        result = build_mascot_prompt(_profile(), "winter")
        self.assertIsNone(_PERSON_WORDS.search(result.prompt))
        self.assertIsNone(_PERSON_WORDS.search(result.negative_prompt))
        for item in result.adopted:
            self.assertIsNone(_PERSON_WORDS.search(item.value))

    # {
    #   責務: [test_person_words_in_free_text_are_dropped: 自由記述に人物向けの語があっても採用しないことを確認する]
    #   処理: [descriptionに人物語を含むprofileを展開し、その項目が採用されないことを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 人物語を含む項目が採用された場合]
    # }
    def test_person_words_in_free_text_are_dropped(self) -> None:
        profile = _profile()
        profile = MascotProfile(
            mascot_id=profile.mascot_id,
            display_name=profile.display_name,
            kind=profile.kind,
            form=MascotForm(description="outfit with a bow"),
            provenance=profile.provenance,
        )
        result = build_mascot_prompt(profile)
        self.assertNotIn("form.description", _fields(result))
        self.assertNotIn("outfit", result.prompt)

    # {
    #   責務: [test_negative_terms_keep_order: negative_termsが登録順のまま連結されることを確認する]
    #   処理: [negative_termsを展開し、既定の区切りで元の順序どおりに連結されることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_negative_terms_keep_order(self) -> None:
        result = build_mascot_prompt(_profile())
        self.assertEqual(result.negative_prompt, "realistic, human face")

    # {
    #   責務: [test_known_values_use_fixed_vocabulary: 列挙値が固定語彙へ変換され、未知の値は自由記述のまま残ることを確認する]
    #   処理: [kindとoutlineの変換後の語を確認し、対応表にない自由記述がそのまま採用されることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_known_values_use_fixed_vocabulary(self) -> None:
        profile = MascotProfile(
            mascot_id="blob-test",
            display_name="ぷに",
            kind=MascotKind.GHOST,
            form=MascotForm(outline="blob", description="jelly-like"),
        )
        result = build_mascot_prompt(profile)
        by_field = {item.field: item.value for item in result.adopted}
        self.assertEqual(by_field["kind"], "ghost")
        self.assertEqual(by_field["form.outline"], "blob shape")
        self.assertEqual(by_field["form.description"], "jelly-like")

    # {
    #   責務: [test_invalid_max_palette_colors_raises: max_palette_colorsの範囲外でValueErrorになることを確認する]
    #   処理: [0と上限超過の値で展開し、ValueErrorを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 期待したValueErrorが出ない場合]
    # }
    def test_invalid_max_palette_colors_raises(self) -> None:
        for value in (0, 9):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_mascot_prompt(_profile(), max_palette_colors=value)


if __name__ == "__main__":
    unittest.main()
