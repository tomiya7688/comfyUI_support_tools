from pathlib import Path
import unittest


ROOT = Path(__file__).parents[1]


# {
# 責務: [ PackagedSubAppBoundaryTests: 同梱のサブアプリが Python や外部のレイアウトに依存しないことを検証する ]
# フィールド: [ ]
# }
class PackagedSubAppBoundaryTests(unittest.TestCase):
    # {
    # 責務: [ test_touka_tab_has_no_python_or_external_layout_dependency: Touka タブが Python や外部のレイアウトに依存しないことを確認する ]
    # 処理: [ 1: Touka タブの定義を読み込む, 2: 依存の有無を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_touka_tab_has_no_python_or_external_layout_dependency(self):
        source = (ROOT / "scripts" / "tabs" / "touka_enhancer.py").read_text(encoding="utf-8")
        for forbidden in ("venv_python", "sys.executable", "NUNO_TOUKA_DIR", "touka_batch.py", "image_enhancer.py"):
            self.assertNotIn(forbidden, source)

    # {
    # 責務: [ test_youtube_tab_has_no_python_or_external_layout_dependency: YouTube タブが Python や外部のレイアウトに依存しないことを確認する ]
    # 処理: [ 1: YouTube タブの定義を読み込む, 2: 依存の有無を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_youtube_tab_has_no_python_or_external_layout_dependency(self):
        source = (ROOT / "scripts" / "tabs" / "youtube_downloader.py").read_text(encoding="utf-8")
        for forbidden in ("venv_python", "sys.executable", "YOUTUBE_DOWNLOADER_DIR", "youtube_dl.py"):
            self.assertNotIn(forbidden, source)

    # {
    # 責務: [ test_tabs_resolve_packaged_executables: 各タブが同梱の実行ファイルを解決することを確認する ]
    # 処理: [ 1: 各タブの解決を実行する, 2: 同梱の実行ファイルが解決されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_tabs_resolve_packaged_executables(self):
        touka = (ROOT / "scripts" / "tabs" / "touka_enhancer.py").read_text(encoding="utf-8")
        youtube = (ROOT / "scripts" / "tabs" / "youtube_downloader.py").read_text(encoding="utf-8")
        self.assertIn('packaged_executable("Touka")', touka)
        self.assertIn('packaged_executable("ToukaEditor")', touka)
        self.assertIn('packaged_executable("ToukaFashionpediaPresets")', touka)
        self.assertIn('packaged_executable("YouTubeDownloader")', youtube)


if __name__ == "__main__":
    unittest.main()
