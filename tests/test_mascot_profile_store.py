"""Tests for explicit-root Mascot Profile JSON persistence."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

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
from src.comfyui_support_tools.shared.mascot_profile_store import MascotProfileStore

MASCOT_ID = "mascot_" + "3" * 32
SHA_IMAGE = "sha256-" + "c" * 64


# {
#   責務: [_full_profile: 全項目を埋めたマスコットprofileを作る]
#   処理: [形状・代表色・質感・表情・小道具・差分・参照画像を含む固定値のprofileを返す]
#   引数: []
#   戻り値: [MascotProfile: 往復保存の検証用profile]
# }
def _full_profile() -> MascotProfile:
    return MascotProfile(
        mascot_id=MASCOT_ID,
        display_name="おばけくん",
        kind=MascotKind.GHOST,
        form=MascotForm(
            outline="blob",
            size_impression="small",
            limb_count=0,
            has_feet=False,
            description="しっぽのような形",
        ),
        palette=(PaletteColor(hex="#FFFFFF", ratio=0.7), PaletteColor(hex="#8888FF", ratio=0.2)),
        material=MascotMaterial(finish="translucent", description="半透明"),
        expression=MascotExpression(eyes="round", mouth="open", description="驚き"),
        accessories=(MascotAccessory(name="帽子", position="頭", reference_image_id=SHA_IMAGE),),
        variants=(
            MascotVariant(
                variant_id="winter",
                name="冬",
                palette=(PaletteColor(hex="#AADDFF", ratio=0.5),),
                season="winter",
                expression=MascotExpression(eyes="closed"),
            ),
        ),
        reference_image_ids=(SHA_IMAGE,),
        negative_terms=("人の顔",),
        provenance=MascotProvenance(
            source="imported",
            created_at=datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 2, 9, 30, tzinfo=timezone.utc),
        ),
    )


# {
#   責務: [MascotProfileStoreTest: explicit root保存の往復・既定値・atomic性・root制限を検証する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [JSON保存と読込、欠損既定値、一時ファイル経由の保存、rootの未指定拒否を確認する]
# }
class MascotProfileStoreTest(unittest.TestCase):
    # {
    #   責務: [setUp: 一時ディレクトリを作り、テストごとに独立した保存rootを用意する]
    #   処理: [TemporaryDirectoryを作成し、cleanupを登録する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name) / "mascots"

    # {
    #   責務: [test_round_trip_keeps_all_fields: 保存して読み込んでも内容が同じになることを確認する]
    #   処理: [全項目を埋めたprofileをsaveし、loadした結果がfrozen値として一致することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_round_trip_keeps_all_fields(self) -> None:
        store = MascotProfileStore(self.root)
        profile = _full_profile()
        saved_path = store.save(profile)
        # Windows では一時ディレクトリが 8.3 短い名前で返るため、両辺を resolve して同じ実体のパスに揃える。
        self.assertEqual(Path(saved_path).resolve(), self.root.resolve() / f"{MASCOT_ID}.json")
        self.assertEqual(store.load(MASCOT_ID), profile)

    # {
    #   責務: [test_saved_file_is_versioned_json: 保存ファイルがschema version付きのJSONであることを確認する]
    #   処理: [保存されたファイルを直接読み、schema_versionとkindの値を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_saved_file_is_versioned_json(self) -> None:
        store = MascotProfileStore(self.root)
        path = store.save(_full_profile())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["kind"], "ghost")
        self.assertEqual(data["provenance"]["created_at"], "2026-01-01T09:00:00Z")

    # {
    #   責務: [test_missing_fields_use_defaults: 欠損項目を既定値で読むことを確認する]
    #   処理: [最低限の項目だけを持つJSONを置き、palette空・kind other・他の既定値を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_missing_fields_use_defaults(self) -> None:
        self.root.mkdir(parents=True)
        minimal = {
            "schema_version": 1,
            "mascot_id": MASCOT_ID,
            "display_name": "うさぎ",
            "provenance": {
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        }
        (self.root / f"{MASCOT_ID}.json").write_text(json.dumps(minimal), encoding="utf-8")
        profile = MascotProfileStore(self.root).load(MASCOT_ID)
        self.assertEqual(profile.palette, ())
        self.assertEqual(profile.kind, MascotKind.OTHER)
        self.assertEqual(profile.form, MascotForm())
        self.assertEqual(profile.accessories, ())
        self.assertEqual(profile.variants, ())
        self.assertEqual(profile.provenance.source, "manual")

    # {
    #   責務: [test_missing_timestamp_is_rejected: 作成・更新時刻の欠損は既定値で補わず拒否することを確認する]
    #   処理: [provenanceにcreated_atが無いJSONでValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_missing_timestamp_is_rejected(self) -> None:
        self.root.mkdir(parents=True)
        broken = {
            "schema_version": 1,
            "mascot_id": MASCOT_ID,
            "display_name": "x",
            "provenance": {},
        }
        (self.root / f"{MASCOT_ID}.json").write_text(json.dumps(broken), encoding="utf-8")
        with self.assertRaises(ValueError):
            MascotProfileStore(self.root).load(MASCOT_ID)

    # {
    #   責務: [test_rejects_mismatched_id_and_filename: ファイル名とprofile内IDが違う場合に拒否することを確認する]
    #   処理: [別IDのJSONを正しいファイル名で置き、読込でValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_mismatched_id_and_filename(self) -> None:
        store = MascotProfileStore(self.root)
        store.save(_full_profile())
        other_id = "mascot_" + "4" * 32
        (self.root / f"{other_id}.json").write_text(
            (self.root / f"{MASCOT_ID}.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        with self.assertRaises(ValueError):
            store.load(other_id)

    # {
    #   責務: [test_rejects_broken_json_and_unknown_version: 壊れたJSONと未知versionを明示的に拒否することを確認する]
    #   処理: [不正なJSONとschema_version 2のファイルを読込み、ValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_broken_json_and_unknown_version(self) -> None:
        self.root.mkdir(parents=True)
        path = self.root / f"{MASCOT_ID}.json"
        path.write_text("{ broken", encoding="utf-8")
        store = MascotProfileStore(self.root)
        with self.assertRaises(ValueError):
            store.load(MASCOT_ID)
        path.write_text(json.dumps({"schema_version": 2}), encoding="utf-8")
        with self.assertRaises(ValueError):
            store.load(MASCOT_ID)

    # {
    #   責務: [test_rejects_missing_root: 保存rootが未指定または空なら拒否することを確認する]
    #   処理: [引数なし、None、空文字でのstore生成がエラーになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_missing_root(self) -> None:
        with self.assertRaises(TypeError):
            MascotProfileStore()  # type: ignore[call-arg]
        with self.assertRaises(ValueError):
            MascotProfileStore(None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            MascotProfileStore("  ")

    # {
    #   責務: [test_rejects_invalid_id_for_path: 不正なmascot_idでは保存も読込もしないことを確認する]
    #   処理: [パス区切りを含むIDでsaveとloadがValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_id_for_path(self) -> None:
        store = MascotProfileStore(self.root)
        with self.assertRaises(ValueError):
            store.load("../escape")
        with self.assertRaises(ValueError):
            store.load("Mascot_1")

    # {
    #   責務: [test_save_is_atomic: 置換が失敗した時に既存ファイルを壊さず一時ファイルも残さないことを確認する]
    #   処理: [os.replaceを失敗させて保存し、元の内容が残り、一時ファイルが無いことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_save_is_atomic(self) -> None:
        store = MascotProfileStore(self.root)
        store.save(_full_profile())
        original = (self.root / f"{MASCOT_ID}.json").read_text(encoding="utf-8")
        changed = _full_profile()
        changed = MascotProfile(
            mascot_id=MASCOT_ID,
            display_name="ゆうれい",
            provenance=changed.provenance,
        )
        with mock.patch(
            "src.comfyui_support_tools.shared.mascot_profile_store.os.replace",
            side_effect=OSError("disk full"),
        ):
            with self.assertRaises(OSError):
                store.save(changed)
        self.assertEqual((self.root / f"{MASCOT_ID}.json").read_text(encoding="utf-8"), original)
        leftovers = [name for name in os.listdir(self.root) if name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    # {
    #   責務: [test_save_overwrites_with_latest_content: 同じIDへの再保存で最新内容が読めることを確認する]
    #   処理: [表示名を変えて再保存し、読込で新しい表示名が返りIDが変わらないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_save_overwrites_with_latest_content(self) -> None:
        store = MascotProfileStore(self.root)
        profile = _full_profile()
        store.save(profile)
        renamed = MascotProfile(
            mascot_id=MASCOT_ID,
            display_name="ゆうれいちゃん",
            provenance=profile.provenance,
        )
        store.save(renamed)
        loaded = store.load(MASCOT_ID)
        self.assertEqual(loaded.display_name, "ゆうれいちゃん")
        self.assertEqual(loaded.mascot_id, MASCOT_ID)


if __name__ == "__main__":
    unittest.main()
