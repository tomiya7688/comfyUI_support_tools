"""Tests for pure mascot registration (create/update/rename and reference images)."""

import dataclasses
import hashlib
import inspect
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.comfyui_support_tools.shared.contracts.mascot_profile import (
    MAX_PALETTE_COLORS,
    MascotForm,
    MascotKind,
    MascotProfile,
    MascotProvenance,
)
from src.comfyui_support_tools.shared.mascot_profile_store import MascotProfileStore
from src.comfyui_support_tools.shared.mascot_registration import (
    reference_image_id_for_bytes,
    register_mascot_profile,
    register_reference_image,
)

# 登録時刻の固定値（決定性のテスト用）
_NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
# 人物向けの語（登録APIの引数名・スキーマに含めてはいけない語）
_PERSON_WORDS = re.compile(r"body|outfit|underwear|age", re.IGNORECASE)


# {
#   責務: [_write_png: テスト用のPNG画像を指定パスへ書く]
#   処理: [指定した色の画素を並べた小さなRGBA画像を保存する]
#   引数: [path: 保存先, colors: 画素の色（RGBA）の並び, size: 一辺の画素数]
#   戻り値: []
# }
def _write_png(path: Path, colors: list[tuple[int, int, int, int]], size: int = 4) -> None:
    from PIL import Image

    image = Image.new("RGBA", (size, size))
    pixels = [colors[index % len(colors)] for index in range(size * size)]
    image.putdata(pixels)
    image.save(path, format="PNG")


# {
#   責務: [_created: 新規作成した検証用マスコットを返す]
#   処理: [固定時刻で表示名だけを指定してregister_mascot_profileを呼ぶ]
#   引数: [name: 表示名]
#   戻り値: [MascotProfile: 新規登録されたマスコット]
# }
def _created(name: str = "おばけ") -> MascotProfile:
    return register_mascot_profile(None, now=_NOW, display_name=name)


# {
#   責務: [MascotRegistrationCreateTest: 新規作成と更新・改名の登録規則を確認する]
#   処理: [安定ID・作成元・時刻・既存値の保持・検証の失敗・人物向け項目の不在を確かめる]
#   フィールド: [なし（テストメソッドだけを持つ）]
# }
class MascotRegistrationCreateTest(unittest.TestCase):
    # {
    #   責務: [test_create_assigns_stable_id_and_manual_provenance: 新規作成で安定IDと手動作成元が付くことを確認する]
    #   処理: [ID接頭辞・作成元・時刻・既定値を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_create_assigns_stable_id_and_manual_provenance(self) -> None:
        profile = _created()
        self.assertTrue(profile.mascot_id.startswith("mascot_"))
        self.assertEqual(profile.provenance.source, "manual")
        self.assertEqual(profile.provenance.created_at, _NOW)
        self.assertEqual(profile.provenance.updated_at, _NOW)
        self.assertEqual(profile.kind, MascotKind.OTHER)
        self.assertEqual(profile.palette, ())

    # {
    #   責務: [test_create_generates_distinct_ids: 新規作成のたびに別のIDになることを確認する]
    #   処理: [2回作成してIDが異なることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_create_generates_distinct_ids(self) -> None:
        self.assertNotEqual(_created().mascot_id, _created().mascot_id)

    # {
    #   責務: [test_create_requires_display_name: 新規作成で表示名が無ければ拒否することを確認する]
    #   処理: [表示名を省いて作成しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_create_requires_display_name(self) -> None:
        with self.assertRaises(ValueError):
            register_mascot_profile(None, now=_NOW)

    # {
    #   責務: [test_create_rejects_blank_display_name: 空白だけの表示名を拒否することを確認する]
    #   処理: [空白の表示名で作成しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_create_rejects_blank_display_name(self) -> None:
        with self.assertRaises(ValueError):
            register_mascot_profile(None, now=_NOW, display_name="  ")

    # {
    #   責務: [test_update_keeps_id_created_at_and_unspecified_fields: 更新で安定ID・作成時刻・省略項目が保たれることを確認する]
    #   処理: [種別と形状だけ変えて他の値が残ることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_update_keeps_id_created_at_and_unspecified_fields(self) -> None:
        created = _created()
        later = _NOW + timedelta(days=1)
        updated = register_mascot_profile(
            created, now=later, kind=MascotKind.GHOST, form=MascotForm(outline="round")
        )
        self.assertEqual(updated.mascot_id, created.mascot_id)
        self.assertEqual(updated.provenance.created_at, _NOW)
        self.assertEqual(updated.provenance.updated_at, later)
        self.assertEqual(updated.kind, MascotKind.GHOST)
        self.assertEqual(updated.form.outline, "round")
        self.assertEqual(updated.display_name, created.display_name)

    # {
    #   責務: [test_rename_keeps_mascot_id: 改名しても mascot_id が変わらないことを確認する]
    #   処理: [表示名だけ変えてIDが同じことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_rename_keeps_mascot_id(self) -> None:
        created = _created("おばけ")
        renamed = register_mascot_profile(created, now=_NOW, display_name="ゴースト")
        self.assertEqual(renamed.display_name, "ゴースト")
        self.assertEqual(renamed.mascot_id, created.mascot_id)

    # {
    #   責務: [test_update_rejects_time_before_created: 作成時刻より前の更新時刻を拒否することを確認する]
    #   処理: [1秒前の時刻で更新しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_update_rejects_time_before_created(self) -> None:
        created = _created()
        with self.assertRaises(ValueError):
            register_mascot_profile(
                created, now=_NOW - timedelta(seconds=1), kind=MascotKind.ANIMAL
            )

    # {
    #   責務: [test_update_rejects_naive_time: timezone無しの時刻を拒否することを確認する]
    #   処理: [naiveなdatetimeで更新しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_update_rejects_naive_time(self) -> None:
        with self.assertRaises(ValueError):
            register_mascot_profile(_created(), now=datetime(2026, 1, 3), kind=MascotKind.ANIMAL)

    # {
    #   責務: [test_update_rejects_invalid_value_through_contract: 契約の検証に従い、空の表示名の更新を拒否することを確認する]
    #   処理: [空文字の表示名で更新しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_update_rejects_invalid_value_through_contract(self) -> None:
        with self.assertRaises(ValueError):
            register_mascot_profile(_created(), now=_NOW, display_name="")

    # {
    #   責務: [test_update_rejects_non_profile_existing: 既存値がMascotProfileでなければ拒否することを確認する]
    #   処理: [辞書を渡してValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_update_rejects_non_profile_existing(self) -> None:
        with self.assertRaises(ValueError):
            register_mascot_profile({"mascot_id": "x"}, now=_NOW, display_name="x")  # type: ignore[arg-type]

    # {
    #   責務: [test_update_keeps_imported_source: 更新で取り込み元の作成元が保たれることを確認する]
    #   処理: [importedのprofileを更新し作成元が変わらないことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_update_keeps_imported_source(self) -> None:
        imported = dataclasses.replace(
            _created(),
            provenance=MascotProvenance(source="imported", created_at=_NOW, updated_at=_NOW),
        )
        updated = register_mascot_profile(
            imported, now=_NOW + timedelta(hours=1), display_name="別名"
        )
        self.assertEqual(updated.provenance.source, "imported")

    # {
    #   責務: [test_registration_signature_has_no_palette_or_person_fields: 登録APIに代表色と人物向けの引数が無いことを確認する]
    #   処理: [関数の引数名を取り、palette と人物語が含まれないことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_registration_signature_has_no_palette_or_person_fields(self) -> None:
        # 代表色は手入力させず、人物向けの項目も受け付けない
        names = set(inspect.signature(register_mascot_profile).parameters)
        self.assertNotIn("palette", names)
        for name in names:
            self.assertIsNone(_PERSON_WORDS.search(name), name)

    # {
    #   責務: [test_registration_is_pure_for_same_input: 同じ入力に対して同じ結果になることを確認する]
    #   処理: [同じ引数で2回呼び、結果が等しいことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_registration_is_pure_for_same_input(self) -> None:
        created = _created()
        first = register_mascot_profile(created, now=_NOW, display_name="同じ")
        second = register_mascot_profile(created, now=_NOW, display_name="同じ")
        self.assertEqual(first, second)


# {
#   責務: [MascotReferenceImageTest: 参照画像の登録と代表色の抽出を確認する]
#   処理: [一時ディレクトリにテスト画像を作り、ID・代表色・再登録・置換・失敗を確かめる]
#   フィールド: [なし（テストメソッドだけを持つ）]
# }
class MascotReferenceImageTest(unittest.TestCase):
    # {
    #   責務: [setUp: 一時ディレクトリを用意する]
    #   処理: [TemporaryDirectoryを作り、そのパスをrootに保持する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)

    # {
    #   責務: [tearDown: 一時ディレクトリを後始末する]
    #   処理: [TemporaryDirectoryを閉じて削除する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def tearDown(self) -> None:
        self._temp.cleanup()

    # {
    #   責務: [test_reference_image_adds_id_and_extracts_palette: 参照画像のIDが追加され、代表色が抽出されることを確認する]
    #   処理: [赤一色の画像で、ID形式・代表色・割合・更新時刻を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_reference_image_adds_id_and_extracts_palette(self) -> None:
        image = self.root / "red.png"
        _write_png(image, [(255, 0, 0, 255)])
        profile = register_reference_image(_created(), image, now=_NOW)
        expected_id = f"sha256-{hashlib.sha256(image.read_bytes()).hexdigest()}"
        self.assertEqual(profile.reference_image_ids, (expected_id,))
        self.assertEqual(len(profile.palette), 1)
        self.assertEqual(profile.palette[0].hex, "#F80808")
        self.assertEqual(profile.palette[0].ratio, 1.0)
        self.assertEqual(profile.provenance.updated_at, _NOW)

    # {
    #   責務: [test_palette_extraction_is_deterministic_and_capped: 代表色の抽出が決定的で、上限を超えないことを確認する]
    #   処理: [同じ画像を2回抽出して一致し、件数が上限以下であることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_palette_extraction_is_deterministic_and_capped(self) -> None:
        image = self.root / "many.png"
        colors = [(c, (c * 7) % 256, (c * 13) % 256, 255) for c in range(0, 256, 9)]
        _write_png(image, colors, size=16)
        first = register_reference_image(_created(), image, now=_NOW, max_colors=3)
        second = register_reference_image(_created(), image, now=_NOW, max_colors=3)
        self.assertEqual(first.palette, second.palette)
        self.assertLessEqual(len(first.palette), 3)
        default = register_reference_image(_created(), image, now=_NOW)
        self.assertLessEqual(len(default.palette), MAX_PALETTE_COLORS)

    # {
    #   責務: [test_same_image_twice_is_idempotent: 同じ画像の再登録で内容が変わらないことを確認する]
    #   処理: [2回登録して結果が等しいことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_same_image_twice_is_idempotent(self) -> None:
        image = self.root / "red.png"
        _write_png(image, [(255, 0, 0, 255)])
        once = register_reference_image(_created(), image, now=_NOW)
        twice = register_reference_image(once, image, now=_NOW + timedelta(hours=1))
        self.assertEqual(once, twice)

    # {
    #   責務: [test_second_image_keeps_existing_palette: 2枚目の画像で既存の代表色が保たれることを確認する]
    #   処理: [赤の後に青を登録し、代表色が変わらないことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_second_image_keeps_existing_palette(self) -> None:
        red = self.root / "red.png"
        blue = self.root / "blue.png"
        _write_png(red, [(255, 0, 0, 255)])
        _write_png(blue, [(0, 0, 255, 255)])
        first = register_reference_image(_created(), red, now=_NOW)
        second = register_reference_image(first, blue, now=_NOW)
        self.assertEqual(len(second.reference_image_ids), 2)
        self.assertEqual(second.palette, first.palette)

    # {
    #   責務: [test_replace_palette_uses_new_image: replace_palette指定で代表色が新しい画像から作り直されることを確認する]
    #   処理: [赤の後に青を置換登録し、代表色が青になることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_replace_palette_uses_new_image(self) -> None:
        red = self.root / "red.png"
        blue = self.root / "blue.png"
        _write_png(red, [(255, 0, 0, 255)])
        _write_png(blue, [(0, 0, 255, 255)])
        first = register_reference_image(_created(), red, now=_NOW)
        replaced = register_reference_image(first, blue, now=_NOW, replace_palette=True)
        self.assertEqual(replaced.palette[0].hex, "#0808F8")
        self.assertEqual(len(replaced.reference_image_ids), 2)

    # {
    #   責務: [test_transparent_only_image_leaves_palette_empty: 透明だけの画像では代表色が空のままになることを確認する]
    #   処理: [全透明画像を登録し、代表色が空でIDだけ追加されることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_transparent_only_image_leaves_palette_empty(self) -> None:
        image = self.root / "clear.png"
        _write_png(image, [(255, 255, 255, 0)])
        profile = register_reference_image(_created(), image, now=_NOW)
        self.assertEqual(profile.palette, ())
        self.assertEqual(len(profile.reference_image_ids), 1)

    # {
    #   責務: [test_missing_image_raises_file_not_found: 存在しない画像パスを拒否することを確認する]
    #   処理: [存在しないパスで登録しFileNotFoundErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_missing_image_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            register_reference_image(_created(), self.root / "none.png", now=_NOW)

    # {
    #   責務: [test_non_image_file_is_rejected: 画像として読めないファイルを拒否することを確認する]
    #   処理: [画像でない内容で登録しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_non_image_file_is_rejected(self) -> None:
        not_image = self.root / "memo.png"
        not_image.write_bytes(b"not an image at all")
        with self.assertRaises(ValueError):
            register_reference_image(_created(), not_image, now=_NOW)

    # {
    #   責務: [test_empty_file_is_rejected: 空のファイルを拒否することを確認する]
    #   処理: [空の内容で登録しValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_empty_file_is_rejected(self) -> None:
        empty = self.root / "empty.png"
        empty.write_bytes(b"")
        with self.assertRaises(ValueError):
            register_reference_image(_created(), empty, now=_NOW)

    # {
    #   責務: [test_reference_image_keeps_id_after_rename: 改名後も参照画像IDと代表色が保たれることを確認する]
    #   処理: [画像登録後に改名し、ID・参照画像・代表色が同じことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_reference_image_keeps_id_after_rename(self) -> None:
        image = self.root / "red.png"
        _write_png(image, [(255, 0, 0, 255)])
        created = _created()
        with_image = register_reference_image(created, image, now=_NOW)
        renamed = register_mascot_profile(with_image, now=_NOW, display_name="改名後")
        self.assertEqual(renamed.mascot_id, created.mascot_id)
        self.assertEqual(renamed.reference_image_ids, with_image.reference_image_ids)
        self.assertEqual(renamed.palette, with_image.palette)

    # {
    #   責務: [test_image_id_helper_matches_format_and_rejects_empty: 参照画像IDの形式と空入力の拒否を確認する]
    #   処理: [sha256形式の結果と空バイト列のValueErrorを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_image_id_helper_matches_format_and_rejects_empty(self) -> None:
        image_id = reference_image_id_for_bytes(b"abc")
        self.assertRegex(image_id, r"sha256-[0-9a-f]{64}")
        with self.assertRaises(ValueError):
            reference_image_id_for_bytes(b"")

    # {
    #   責務: [test_registered_profile_round_trips_through_store: 登録結果がStoreで往復保存できることを確認する]
    #   処理: [登録してsaveし、loadした結果が等しいことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_registered_profile_round_trips_through_store(self) -> None:
        image = self.root / "red.png"
        _write_png(image, [(255, 0, 0, 255)])
        profile = register_reference_image(_created(), image, now=_NOW)
        store_dir = self.root / "store"
        store = MascotProfileStore(store_dir)
        store.save(profile)
        self.assertEqual(store.load(profile.mascot_id), profile)

    # {
    #   責務: [test_reference_image_rejects_non_profile: profileでない入力を参照画像登録が拒否することを確認する]
    #   処理: [文字列を渡してValueErrorになることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_reference_image_rejects_non_profile(self) -> None:
        image = self.root / "red.png"
        _write_png(image, [(255, 0, 0, 255)])
        with self.assertRaises(ValueError):
            register_reference_image("not a profile", image, now=_NOW)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
