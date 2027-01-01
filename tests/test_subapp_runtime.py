from pathlib import Path
import os
import tempfile
import unittest
from unittest import mock

from scripts import subapp_runtime


# {
# 責務: [ SubAppRuntimeTests: サブアプリの実行ファイルの解決と起動方法を検証する ]
# フィールド: [ ]
# }
class SubAppRuntimeTests(unittest.TestCase):
    # {
    # 責務: [ test_resolves_packaged_exe_from_app_root: アプリのルートにある同梱の実行ファイルが解決されることを確認する ]
    # 処理: [ 1: ルートに実行ファイルを置く, 2: 解決を実行する, 3: そのファイルが選ばれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_resolves_packaged_exe_from_app_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "Tool.exe"
            exe.write_bytes(b"MZ")
            with mock.patch.object(subapp_runtime, "APP_DIR", root):
                self.assertEqual(subapp_runtime.packaged_executable("Tool"), exe)

    # {
    # 責務: [ test_resolves_packaged_exe_from_apps_directory: apps ディレクトリにある同梱の実行ファイルが解決されることを確認する ]
    # 処理: [ 1: apps ディレクトリに実行ファイルを置く, 2: 解決を実行する, 3: そのファイルが選ばれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_resolves_packaged_exe_from_apps_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "apps" / "Tool" / "Tool.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"MZ")
            with mock.patch.object(subapp_runtime, "APP_DIR", root):
                self.assertEqual(subapp_runtime.packaged_executable("Tool"), exe)

    # {
    # 責務: [ test_environment_override_is_explicit_executable_path: 環境変数による指定が明示的な実行ファイルのパスとして扱われることを確認する ]
    # 処理: [ 1: 環境変数に実行ファイルのパスを設定する, 2: 解決を実行する, 3: 明示したパスが使われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_environment_override_is_explicit_executable_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Custom.exe"
            with mock.patch.dict(os.environ, {"KADOKA_TOOLS_TOOL_EXE": str(exe)}):
                self.assertEqual(subapp_runtime.packaged_executable("Tool"), exe.resolve())

    # {
    # 責務: [ test_launch_rejects_missing_executable_without_python_fallback: 実行ファイルが無い時、Python による代替なしに起動が拒否されることを確認する ]
    # 処理: [ 1: 実行ファイルの無い状態を用意する, 2: 起動を試す, 3: 代替なしに拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_launch_rejects_missing_executable_without_python_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "Missing.exe"
            with self.assertRaises(FileNotFoundError):
                subapp_runtime.launch_packaged_executable(missing)

    # {
    # 責務: [ test_launch_uses_executable_directly: 起動時に実行ファイルが直接使われることを確認する ]
    # 処理: [ 1: 実行ファイルを用意する, 2: 起動を実行する, 3: 直接起動されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_launch_uses_executable_directly(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Tool.exe"
            exe.write_bytes(b"MZ")
            with mock.patch("scripts.subapp_runtime.subprocess.Popen") as popen:
                subapp_runtime.launch_packaged_executable(exe, "--health")
                command = popen.call_args.args[0]
                self.assertEqual(command, [str(exe), "--health"])


if __name__ == "__main__":
    unittest.main()
