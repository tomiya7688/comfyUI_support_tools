"""Tests for the immutable Mascot Profile schema contracts."""

import unittest
from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timezone

from src.comfyui_support_tools.shared.contracts.character_id import is_valid_character_id
from src.comfyui_support_tools.shared.contracts.mascot_profile import (
    MAX_PALETTE_COLORS,
    MascotAccessory,
    MascotExpression,
    MascotForm,
    MascotKind,
    MascotMaterial,
    MascotProfile,
    MascotProvenance,
    MascotVariant,
    PaletteColor,
    create_mascot_id,
)

SHA_A = "sha256-" + "a" * 64
SHA_B = "sha256-" + "b" * 64


# {
#   責務: [_provenance: 固定時刻のMascotProvenanceを作る]
#   処理: [UTCの固定時刻でmanual作成元を返す]
#   引数: []
#   戻り値: [MascotProvenance: テスト用の作成元]
# }
def _provenance() -> MascotProvenance:
    return MascotProvenance(
        source="manual",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


# {
#   責務: [_profile: テスト用の最小マスコットprofileを作る]
#   処理: [固定IDと表示名で、既定値の項目を持つMascotProfileを返す]
#   引数: [display_name: 表示名]
#   戻り値: [MascotProfile: テスト用profile]
# }
def _profile(display_name: str = "おばけくん") -> MascotProfile:
    return MascotProfile(
        mascot_id="mascot_" + "1" * 32,
        display_name=display_name,
        kind=MascotKind.GHOST,
        provenance=_provenance(),
    )


# {
#   責務: [MascotProfileContractTest: マスコットprofileの不変性と検証規則を確認する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [不変性、ID生成、色・割合・variant・時刻・人物項目の不在を検証する]
# }
class MascotProfileContractTest(unittest.TestCase):
    # {
    #   責務: [test_profile_is_immutable: profileの項目へ直接代入できないことを確認する]
    #   処理: [frozen dataclassへの代入でFrozenInstanceErrorが出ることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_profile_is_immutable(self) -> None:
        profile = _profile()
        with self.assertRaises(FrozenInstanceError):
            profile.display_name = "別名"  # type: ignore[misc]

    # {
    #   責務: [test_create_mascot_id_is_valid_and_unique: 生成IDが形式を満たし毎回異なることを確認する]
    #   処理: [2回生成し、形式検証と一意性を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_create_mascot_id_is_valid_and_unique(self) -> None:
        first = create_mascot_id()
        second = create_mascot_id()
        self.assertTrue(is_valid_character_id(first))
        self.assertTrue(first.startswith("mascot_"))
        self.assertNotEqual(first, second)

    # {
    #   責務: [test_display_name_change_keeps_mascot_id: 表示名を変えてもmascot_idが変わらないことを確認する]
    #   処理: [replaceで表示名だけ変更し、mascot_idの一致を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_display_name_change_keeps_mascot_id(self) -> None:
        profile = _profile("おばけくん")
        renamed = replace(profile, display_name="ゆうれいちゃん")
        self.assertEqual(profile.mascot_id, renamed.mascot_id)
        self.assertEqual(renamed.display_name, "ゆうれいちゃん")

    # {
    #   責務: [test_rejects_empty_display_name: 空または空白だけの表示名を拒否することを確認する]
    #   処理: [空文字と空白の表示名でValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_empty_display_name(self) -> None:
        for name in ("", "   "):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    _profile(name)

    # {
    #   責務: [test_rejects_invalid_mascot_id: 形式が不正なmascot_idを拒否することを確認する]
    #   処理: [大文字、空、記号を含むIDでValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_mascot_id(self) -> None:
        for mascot_id in ("", "Mascot_1", "bad id", "x" * 65):
            with self.subTest(mascot_id=mascot_id):
                with self.assertRaises(ValueError):
                    replace(_profile(), mascot_id=mascot_id)

    # {
    #   責務: [test_rejects_invalid_palette_color: 色コードと割合の不正を拒否することを確認する]
    #   処理: [#RRGGBB以外の色コード、0以下・1超・非有限の割合でValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_palette_color(self) -> None:
        for hex_value in ("#ff00aa", "#FFF", "red", "#GGGGGG", "FF00AA"):
            with self.subTest(hex=hex_value):
                with self.assertRaises(ValueError):
                    PaletteColor(hex=hex_value, ratio=0.5)
        for ratio in (0, -0.1, 1.01, float("nan"), float("inf"), True):
            with self.subTest(ratio=ratio):
                with self.assertRaises(ValueError):
                    PaletteColor(hex="#FF00AA", ratio=ratio)
        self.assertEqual(PaletteColor(hex="#FF00AA", ratio=1).ratio, 1)

    # {
    #   責務: [test_rejects_too_many_palette_colors: 代表色の件数上限を超えると拒否することを確認する]
    #   処理: [上限+1件の代表色でValueErrorを確認し、上限ちょうどは受け付けることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_too_many_palette_colors(self) -> None:
        colors = tuple(
            PaletteColor(hex=f"#{index:02X}0000", ratio=0.1)
            for index in range(MAX_PALETTE_COLORS + 1)
        )
        with self.assertRaises(ValueError):
            replace(_profile(), palette=colors)
        self.assertEqual(
            len(replace(_profile(), palette=colors[:MAX_PALETTE_COLORS]).palette),
            MAX_PALETTE_COLORS,
        )

    # {
    #   責務: [test_rejects_duplicate_variant_ids: 重複するvariant IDを拒否することを確認する]
    #   処理: [同じvariant_idを2件持つprofileでValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_duplicate_variant_ids(self) -> None:
        variant = MascotVariant(variant_id="winter", name="冬")
        with self.assertRaises(ValueError):
            replace(_profile(), variants=(variant, variant))

    # {
    #   責務: [test_rejects_naive_timestamp: timezone無しの時刻を拒否することを確認する]
    #   処理: [timezone無しのcreated_atとupdated_atでValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_naive_timestamp(self) -> None:
        with self.assertRaises(ValueError):
            MascotProvenance(created_at=datetime(2026, 1, 1))
        with self.assertRaises(ValueError):
            MascotProvenance(
                created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                updated_at=datetime(2026, 1, 2),
            )

    # {
    #   責務: [test_updated_at_defaults_to_created_at: 更新時刻の未指定を作成時刻で補うことを確認する]
    #   処理: [updated_atを省略したprovenanceのupdated_atがcreated_atと一致することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_updated_at_defaults_to_created_at(self) -> None:
        provenance = MascotProvenance(created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(provenance.updated_at, provenance.created_at)

    # {
    #   責務: [test_rejects_invalid_provenance_source: 作成元が手動/取り込み以外なら拒否することを確認する]
    #   処理: [未知のsourceでValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_provenance_source(self) -> None:
        with self.assertRaises(ValueError):
            MascotProvenance(source="ai", created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))

    # {
    #   責務: [test_rejects_invalid_form_and_enum_values: 形状・質感・表情の列挙外の値を拒否することを確認する]
    #   処理: [列挙外の輪郭・目・質感と、範囲外の手足数でValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_form_and_enum_values(self) -> None:
        with self.assertRaises(ValueError):
            MascotForm(outline="star")
        with self.assertRaises(ValueError):
            MascotForm(limb_count=-1)
        with self.assertRaises(ValueError):
            MascotForm(limb_count=True)
        with self.assertRaises(ValueError):
            MascotMaterial(finish="metal")
        with self.assertRaises(ValueError):
            MascotExpression(eyes="laser")

    # {
    #   責務: [test_rejects_invalid_accessory_and_reference_ids: 小道具と参照画像IDの不正を拒否することを確認する]
    #   処理: [空名の小道具、sha256形式でない参照ID、形式不正の参照画像IDでValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_accessory_and_reference_ids(self) -> None:
        with self.assertRaises(ValueError):
            MascotAccessory(name="  ")
        with self.assertRaises(ValueError):
            MascotAccessory(name="帽子", reference_image_id="image-1")
        with self.assertRaises(ValueError):
            replace(_profile(), reference_image_ids=("sha256-XYZ",))

    # {
    #   責務: [test_variant_rejects_invalid_id_and_name: variantのIDと名前の不正を拒否することを確認する]
    #   処理: [不正なvariant_idと空の名前でValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_variant_rejects_invalid_id_and_name(self) -> None:
        with self.assertRaises(ValueError):
            MascotVariant(variant_id="Bad ID", name="色違い")
        with self.assertRaises(ValueError):
            MascotVariant(variant_id="blue", name="")

    # {
    #   責務: [test_profile_has_no_person_specific_fields: 人物向けの項目を持たないことを確認する]
    #   処理: [MascotProfileのフィールド名に体型・衣装・インナー・年齢の語が無いことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_profile_has_no_person_specific_fields(self) -> None:
        tokens = {token for item in fields(MascotProfile) for token in item.name.split("_")}
        forbidden = {"body", "outfit", "innerwear", "age", "clothing", "wear"}
        self.assertEqual(tokens & forbidden, set())

    # {
    #   責務: [test_defaults_match_spec: 欠損時の既定値（種別other、空の代表色）を確認する]
    #   処理: [表示名とIDだけで作ったprofileの既定値を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_defaults_match_spec(self) -> None:
        profile = MascotProfile(mascot_id="mascot_" + "2" * 32, display_name="うさぎ")
        self.assertEqual(profile.kind, MascotKind.OTHER)
        self.assertEqual(profile.palette, ())
        self.assertEqual(profile.accessories, ())
        self.assertEqual(profile.variants, ())


if __name__ == "__main__":
    unittest.main()
