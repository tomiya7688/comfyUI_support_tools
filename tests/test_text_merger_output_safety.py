from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.text_merger_settings import TextMergerSettings
from scripts.backend.tag_text_merger import TagTextMerger


# {
#   責務: [TextMergerOutputSafetyTests: 入力不在・空フォルダ・既存出力保持の挙動を検証する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class TextMergerOutputSafetyTests(unittest.TestCase):
    # {
    #   責務: [test_missing_folder_raises_and_keeps_output: 入力フォルダ不在で例外になり既存出力が残ることを検証する]
    #   処理: [既存内容を持つ出力を用意し、存在しないフォルダでmergeして例外と内容不変を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_folder_raises_and_keeps_output(self):
        with tempfile.TemporaryDirectory() as work_dir:
            output = Path(work_dir) / "out.txt"
            output.write_text("keep me\n", encoding="utf-8")
            missing = Path(work_dir) / "missing"
            with self.assertRaises(FileNotFoundError):
                TagTextMerger().merge(str(missing), str(output), True)
            self.assertEqual(output.read_text(encoding="utf-8"), "keep me\n")

    # {
    #   責務: [test_empty_folder_does_not_create_output_by_default: 空フォルダでは既定で出力を作らないことを検証する]
    #   処理: [空フォルダと未作成の出力先でmergeし、書き換え無しで出力が作られないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_folder_does_not_create_output_by_default(self):
        with tempfile.TemporaryDirectory() as work_dir:
            folder = Path(work_dir) / "input"
            folder.mkdir()
            output = Path(work_dir) / "out.txt"
            result = TagTextMerger().merge(str(folder), str(output), True)
            self.assertEqual(result["written"], 0)
            self.assertFalse(output.exists())

    # {
    #   責務: [test_empty_folder_creates_empty_output_when_allowed: 明示指定時だけ空出力を作ることを検証する]
    #   処理: [空フォルダと未作成の出力先でallow_emptyを有効にしてmergeし、空ファイルが作られることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_folder_creates_empty_output_when_allowed(self):
        with tempfile.TemporaryDirectory() as work_dir:
            folder = Path(work_dir) / "input"
            folder.mkdir()
            output = Path(work_dir) / "out.txt"
            result = TagTextMerger().merge(str(folder), str(output), True, True)
            self.assertEqual(result["written"], 1)
            self.assertEqual(output.read_text(encoding="utf-8"), "")

    # {
    #   責務: [test_empty_folder_keeps_existing_output: 空フォルダでも既存出力を保持することを検証する]
    #   処理: [既存内容を持つ出力と空フォルダでmergeし、内容が変わらないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_folder_keeps_existing_output(self):
        with tempfile.TemporaryDirectory() as work_dir:
            folder = Path(work_dir) / "input"
            folder.mkdir()
            output = Path(work_dir) / "out.txt"
            output.write_text("tag1\n", encoding="utf-8")
            result = TagTextMerger().merge(str(folder), str(output), True)
            self.assertEqual(result["written"], 0)
            self.assertEqual(output.read_text(encoding="utf-8"), "tag1\n")

    # {
    #   責務: [test_merge_appends_keeping_existing_content: 既存出力を保ったまま追記することを検証する]
    #   処理: [既存内容を持つ出力とタグ入りTXTでmergeし、既存行が残り追加行が末尾に入ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_merge_appends_keeping_existing_content(self):
        with tempfile.TemporaryDirectory() as work_dir:
            folder = Path(work_dir) / "input"
            folder.mkdir()
            (folder / "a.txt").write_text("tagA, tagB\n", encoding="utf-8")
            output = Path(work_dir) / "out.txt"
            output.write_text("old\n", encoding="utf-8")
            result = TagTextMerger().merge(str(folder), str(output), True)
            self.assertEqual(result["written"], 1)
            self.assertEqual(result["added"], 2)
            self.assertEqual(output.read_text(encoding="utf-8"), "old\ntagA, tagB\n")

    # {
    #   責務: [test_output_inside_folder_is_not_used_as_input: 出力自身が入力として読まれないことを検証する]
    #   処理: [出力をフォルダ内に置いてmergeし、既存内容が重複せず追記だけされることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_output_inside_folder_is_not_used_as_input(self):
        with tempfile.TemporaryDirectory() as work_dir:
            folder = Path(work_dir) / "input"
            folder.mkdir()
            output = folder / "out.txt"
            output.write_text("old\n", encoding="utf-8")
            (folder / "b.txt").write_text("new\n", encoding="utf-8")
            result = TagTextMerger().merge(str(folder), str(output), True)
            self.assertEqual(result["files"], 1)
            self.assertEqual(result["added"], 1)
            self.assertEqual(output.read_text(encoding="utf-8"), "old\nnew\n")


# {
#   責務: [TextMergerSettingsPresetTests: 空出力作成指定のプリセット互換を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class TextMergerSettingsPresetTests(unittest.TestCase):
    # {
    #   責務: [test_preset_round_trip_keeps_allow_empty_output: 空出力作成指定が保存と復元で保たれることを検証する]
    #   処理: [有効にした設定をto_presetし、from_presetで元に戻ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preset_round_trip_keeps_allow_empty_output(self):
        saved = TextMergerSettings(
            folder="in",
            output="out.txt",
            deduplicate=False,
            allow_empty_output=True,
        )
        restored = TextMergerSettings.from_preset(saved.to_preset(), TextMergerSettings())
        self.assertEqual(restored, saved)

    # {
    #   責務: [test_legacy_preset_keeps_current_allow_empty_output: 項目を持たない旧プリセットの互換を検証する]
    #   処理: [allow_empty_outputを含まない旧形式のプリセットからfrom_presetし、現在値が維持されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_legacy_preset_keeps_current_allow_empty_output(self):
        current = TextMergerSettings(folder="in", output="out.txt", allow_empty_output=True)
        restored = TextMergerSettings.from_preset({"folder": "old"}, current)
        self.assertEqual(restored.allow_empty_output, True)
        self.assertEqual(restored.folder, "old")


if __name__ == "__main__":
    unittest.main()
