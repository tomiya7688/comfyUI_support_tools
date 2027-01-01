from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from comfyui_support_tools.entrypoints.main_gui import create_shell_commander  # noqa: E402


# {
# 責務: [ MainGuiUpdFlowTests: メイン GUI の UPD データフローを起動時の状態初期化まで通す検証を行う ]
# フィールド: [ ]
# }
class MainGuiUpdFlowTests(unittest.TestCase):
    # {
    # 責務: [ test_ui_process_data_flow_bootstraps_status: 設定ファイルから起動したシェルが初期化後に準備完了の状態文字列を返すことを確認する ]
    # 処理: [ 1: 一時ディレクトリに設定ファイルを書き出す, 2: メイン GUI のシェル Commander を生成する, 3: 設定パスで初期化し戻り値を比較する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_ui_process_data_flow_bootstraps_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "app.json"
            config.write_text(
                json.dumps({"name": "Kadoka Tools", "version": "1.2.3"}),
                encoding="utf-8",
            )
            commander = create_shell_commander()
            self.assertEqual(
                commander.initialize(config),
                "Kadoka Tools 1.2.3: ready",
            )


if __name__ == "__main__":
    unittest.main()
