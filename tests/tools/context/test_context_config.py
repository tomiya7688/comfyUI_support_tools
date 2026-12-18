import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[3] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

import context_config  # noqa: E402
from context_config import ContextConfig, load_config, resolve_output_path  # noqa: E402


# {
#   責務: [context_config の読込・出力先検証・CLI をユニットテストする]
#   フィールド: []
# }
class ContextConfigTests(unittest.TestCase):
    # {
    #   責務: [テスト用に .codex/context_config.json を書く]
    #   処理: [1: .codex を作る, 2: 指定内容を UTF-8 で書く]
    #   引数: [root: テスト用ルート, content: 書き込む文字列]
    #   戻り値: []
    # }
    def write_config(self, root: Path, content: str) -> None:
        (root / ".codex").mkdir(parents=True, exist_ok=True)
        (root / ".codex" / "context_config.json").write_text(content, encoding="utf-8")

    # {
    #   責務: [設定ファイルが無い時は既定値になることを検査する]
    #   処理: [1: 空の一時ディレクトリで読む, 2: 既定値と比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_defaults_when_config_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_config(Path(tmp)), ContextConfig())

    # {
    #   責務: [一部のキーだけの上書きで他の既定値が残ることを検査する]
    #   処理: [1: 2キーだけの設定を書く, 2: 上書き値と既定値を比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_partial_override_keeps_other_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_config(root, json.dumps({"repo_map": False, "max_patch_lines": 40}))
            config = load_config(root)
            self.assertFalse(config.repo_map)
            self.assertTrue(config.task_packet)
            self.assertEqual(config.max_patch_lines, 40)

    # {
    #   責務: [未知のキーが設定エラーになることを検査する]
    #   処理: [1: 未知キーを書く, 2: ValueErrorを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_config(root, json.dumps({"typo_flag": True}))
            with self.assertRaises(ValueError):
                load_config(root)

    # {
    #   責務: [型と範囲が不正な値が設定エラーになることを検査する]
    #   処理: [1: 文字列の真偽値を書いて検査, 2: bool型の整数を書いて検査]
    #   引数: []
    #   戻り値: []
    # }
    def test_wrong_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_config(root, json.dumps({"task_packet": "yes"}))
            with self.assertRaises(ValueError):
                load_config(root)
            self.write_config(root, json.dumps({"max_patch_lines": True}))
            with self.assertRaises(ValueError):
                load_config(root)

    # {
    #   責務: [壊れたJSONが設定エラーになることを検査する]
    #   処理: [1: 不正なJSONを書く, 2: ValueErrorを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_json_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_config(root, "{not json")
            with self.assertRaises(ValueError):
                load_config(root)

    # {
    #   責務: [正常な相対パスが .codex/ 配下に解決されることを検査する]
    #   処理: [1: 相対パスを解決する, 2: 期待パスと比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_path_stays_under_codex_dir(self):
        root = Path("/repo")
        path = resolve_output_path(root, "tasks/44/task.json")
        self.assertEqual(path, root / ".codex" / "tasks" / "44" / "task.json")

    # {
    #   責務: [.codex/ 外へ出るパスが拒否されることを検査する]
    #   処理: [1: 不正パスを順に解決する, 2: 各々ValueErrorを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_path_rejects_escape(self):
        root = Path("/repo")
        for bad in ["", "../x", "a/../../x", "/abs/x", "C:/abs", "a\\b"]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    resolve_output_path(root, bad)

    # {
    #   責務: [有効な設定の表示が終了コード0になることを検査する]
    #   処理: [1: 標準出力を抑止する, 2: main を実行し0を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_main_prints_config_and_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(context_config.main(["--root", tmp]), 0)

    # {
    #   責務: [設定不正時に終了コード1になることを検査する]
    #   処理: [1: 配列のJSONを書く, 2: main の戻り値1を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_main_returns_one_on_invalid_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_config(Path(tmp), "[]")
            self.assertEqual(context_config.main(["--root", tmp]), 1)


if __name__ == "__main__":
    unittest.main()
