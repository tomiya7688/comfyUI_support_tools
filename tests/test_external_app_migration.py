import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.maintenance.move_external_apps import MigrationError, migrate


# {
# 責務: [ ExternalAppMigrationTests: 外部アプリの移行で、ドライラン、衝突時の停止、適用時の移動と設定保持を検証する ]
# フィールド: [ ]
# }
class ExternalAppMigrationTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前に一時的な旧配置と移行先を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "ComfyUI"
        self.source.mkdir()
        (self.source / "keep.txt").write_text("external app", encoding="utf-8")
        self.config_path = self.root / "user_data" / "input" / "config" / "common" / "paths.json"
        self.config_path.parent.mkdir(parents=True)
        self.config = {"comfyui_dir": str(self.source), "unknown_setting": {"keep": True}}
        self.config_path.write_text(json.dumps(self.config), encoding="utf-8")

    # {
    # 責務: [ tearDown: 各テストの後に一時ディレクトリを削除する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def tearDown(self):
        self.temporary_directory.cleanup()

    # {
    # 責務: [ test_dry_run_does_not_move_or_rewrite: ドライランではファイルの移動も書き換えも行われないことを確認する ]
    # 処理: [ 1: 旧配置を用意する, 2: ドライランを実行する, 3: 配置と内容が変わらないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_dry_run_does_not_move_or_rewrite(self):
        before = self.config_path.read_text(encoding="utf-8")

        migrate(self.root)

        self.assertTrue(self.source.exists())
        self.assertFalse((self.root / "external" / "ComfyUI").exists())
        self.assertEqual(self.config_path.read_text(encoding="utf-8"), before)

    # {
    # 責務: [ test_dry_run_log_supports_legacy_console_encoding: 旧式のコンソールの文字コードでもドライランのログが出力できることを確認する ]
    # 処理: [ 1: cp1252 のコンソールを模擬する, 2: ドライランを実行する, 3: ログが出力できることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_dry_run_log_supports_legacy_console_encoding(self):
        # {
        # 責務: [ Cp1252Console: cp1252 のコンソールを模擬し、書き込み可能な文字を制限する ]
        # フィールド: [ ]
        # }
        class Cp1252Console(io.StringIO):
            encoding = "cp1252"

            # {
            # 責務: [ write: cp1252 で表せない文字を置き換えて書き込む ]
            # 処理: [ 1: 文字コードで変換できない文字を置換する, 2: 変換後の文字列を書き込む ]
            # 引数: [ value: 書き込む文字列 ]
            # 戻り値: [ ]
            # }
            def write(self, value):
                value.encode(self.encoding)
                return super().write(value)

        console = Cp1252Console()
        with patch("sys.stdout", console):
            migrate(self.root)

        self.assertIn("\\u5916", console.getvalue())

    # {
    # 責務: [ test_collision_stops_before_any_move: 移行先に衝突があると、移動の前に停止することを確認する ]
    # 処理: [ 1: 衝突する移行先を用意する, 2: 移行を実行する, 3: 何も移動されないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_collision_stops_before_any_move(self):
        destination = self.root / "external" / "ComfyUI"
        destination.mkdir(parents=True)

        with self.assertRaises(MigrationError):
            migrate(self.root, apply=True)

        self.assertTrue(self.source.exists())
        self.assertTrue(destination.exists())

    # {
    # 責務: [ test_apply_moves_folder_and_preserves_unknown_config: 適用時にフォルダが移動され、未知の設定が保持されることを確認する ]
    # 処理: [ 1: 旧配置を用意する, 2: 移行を適用する, 3: フォルダの移動と未知の設定の保持を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_apply_moves_folder_and_preserves_unknown_config(self):
        migrate(self.root, apply=True)

        destination = self.root / "external" / "ComfyUI"
        updated = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertFalse(self.source.exists())
        self.assertEqual((destination / "keep.txt").read_text(encoding="utf-8"), "external app")
        self.assertEqual(Path(updated["comfyui_dir"]), destination)
        self.assertEqual(updated["unknown_setting"], {"keep": True})

    # {
    # 責務: [ test_models_and_output_stay_at_original_paths: モデルと出力は元の配置に残ることを確認する ]
    # 処理: [ 1: モデルと出力を用意する, 2: 移行を適用する, 3: 元の配置に残ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_models_and_output_stay_at_original_paths(self):
        models = self.source / "models"
        output = self.source / "output"
        models.mkdir()
        output.mkdir()
        (models / "model.txt").write_text("model data", encoding="utf-8")
        (output / "image.txt").write_text("generated data", encoding="utf-8")

        migrate(self.root, apply=True)

        destination = self.root / "external" / "ComfyUI"
        self.assertEqual((models / "model.txt").read_text(encoding="utf-8"), "model data")
        self.assertEqual((output / "image.txt").read_text(encoding="utf-8"), "generated data")
        self.assertEqual((destination / "models" / "model.txt").read_text(encoding="utf-8"), "model data")
        self.assertEqual((destination / "output" / "image.txt").read_text(encoding="utf-8"), "generated data")


if __name__ == "__main__":
    unittest.main()
