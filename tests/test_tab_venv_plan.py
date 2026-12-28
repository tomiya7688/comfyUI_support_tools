from __future__ import annotations

import unittest
from pathlib import PurePath, PurePosixPath, PureWindowsPath

from comfyui_support_tools.shared.tab_venv_plan import (
    DependencyReport,
    VersionMismatch,
    build_launch_command,
    check_dependencies,
    normalize_package_name,
    normalize_tab_name,
    resolve_tab_venv_dir,
    venv_python_path,
)


# {
#   責務: [TabVenvPlanTest: タブ専用venv計画の純粋関数を単体テストで確認する]
#   フィールド: []
#   引数: []
#   戻り値: []
# }
class TabVenvPlanTest(unittest.TestCase):
    # {
    #   責務: [test_two_tabs_resolve_to_distinct_venv_dirs: 異なるタブが別々のvenv配置先になることを確認する]
    #   処理: [
    #     1: 2種類のタブ名から配置パスを計算する
    #     2: 配置パスが互いに異なり、共通の親配下にあることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_two_tabs_resolve_to_distinct_venv_dirs(self) -> None:
        base = PurePosixPath("/opt/app")
        tab_a = resolve_tab_venv_dir(base, "pixel_art")
        tab_b = resolve_tab_venv_dir(base, "mmd-rig")

        self.assertEqual(tab_a, PurePosixPath("/opt/app/venvs/pixel_art"))
        self.assertEqual(tab_b, PurePosixPath("/opt/app/venvs/mmd-rig"))
        self.assertNotEqual(tab_a, tab_b)
        self.assertEqual(tab_a.parent, tab_b.parent)

    # {
    #   責務: [test_normalize_tab_name_accepts_safe_names: 安全なタブ名をそのまま受け入れることを確認する]
    #   処理: [
    #     1: 英数字・_・- からなる代表的なタブ名を検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_tab_name_accepts_safe_names(self) -> None:
        for name in ("tab1", "Pixel_Art", "mmd-rig", "a"):
            with self.subTest(name=name):
                self.assertEqual(normalize_tab_name(name), name)

    # {
    #   責務: [test_normalize_tab_name_rejects_unsafe_names: パス区切りや不正文字を含むタブ名を拒否することを確認する]
    #   処理: [
    #     1: 空、..、区切り文字、空白、先頭記号、非文字列を順に拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 想定どおり拒否されることをassertRaisesで確認する]
    # }
    def test_normalize_tab_name_rejects_unsafe_names(self) -> None:
        for name in ("", "..", "a/b", "a\\b", "with space", "-leading", "x" * 65):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    normalize_tab_name(name)
        with self.assertRaises(ValueError):
            normalize_tab_name(None)  # type: ignore[arg-type]

    # {
    #   責務: [test_venv_python_path_per_platform: OSごとのvenv内Python配置を確認する]
    #   処理: [
    #     1: POSIX向けに bin/python が選ばれることを確認する
    #     2: Windows向けに Scripts/python.exe が選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_venv_python_path_per_platform(self) -> None:
        venv = PurePosixPath("/opt/app/venvs/tab1")
        self.assertEqual(
            venv_python_path(venv, is_windows=False),
            PurePosixPath("/opt/app/venvs/tab1/bin/python"),
        )
        self.assertEqual(
            venv_python_path(PureWindowsPath("C:/app/venvs/tab1"), is_windows=True),
            PureWindowsPath("C:/app/venvs/tab1/Scripts/python.exe"),
        )

    # {
    #   責務: [test_build_launch_command_uses_tab_venv_python: 起動コマンドが対象タブのvenvのPythonを先頭に使うことを確認する]
    #   処理: [
    #     1: 2種類のタブそれぞれの起動コマンドを組み立てる
    #     2: 先頭が各venvのPython、続けてスクリプトと追加引数になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_launch_command_uses_tab_venv_python(self) -> None:
        base = PurePosixPath("/opt/app")
        command_a = build_launch_command(
            resolve_tab_venv_dir(base, "tab_a"),
            is_windows=False,
            script_path="run_a.py",
            args=("--port", "8000"),
        )
        command_b = build_launch_command(
            resolve_tab_venv_dir(base, "tab_b"),
            is_windows=False,
            script_path="run_b.py",
        )

        self.assertEqual(
            command_a,
            ("/opt/app/venvs/tab_a/bin/python", "run_a.py", "--port", "8000"),
        )
        self.assertEqual(command_b, ("/opt/app/venvs/tab_b/bin/python", "run_b.py"))
        self.assertNotEqual(command_a[0], command_b[0])

    # {
    #   責務: [test_build_launch_command_rejects_empty_script: 空の起動スクリプトパスを拒否することを確認する]
    #   処理: [
    #     1: 空文字のスクリプトパスで起動コマンドを組み立てる
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 空のスクリプトパスは拒否される]
    # }
    def test_build_launch_command_rejects_empty_script(self) -> None:
        with self.assertRaises(ValueError):
            build_launch_command(PurePath("/opt/app/venvs/t"), False, "")

    # {
    #   責務: [test_check_dependencies_detects_missing: 導入されていない必要依存を不足として検出することを確認する]
    #   処理: [
    #     1: 必要依存に未導入のパッケージを含めて突き合わせる
    #     2: 不足に含まれ、満たされていない判定になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_check_dependencies_detects_missing(self) -> None:
        report = check_dependencies({"numpy": None, "pillow": "10.0.0"}, {"pillow": "10.0.0"})

        self.assertEqual(report.missing, ("numpy",))
        self.assertFalse(report.is_satisfied)

    # {
    #   責務: [test_check_dependencies_reports_extra_without_failing: 過剰な依存を情報として返し満足判定には使わないことを確認する]
    #   処理: [
    #     1: 宣言されていない導入済みパッケージを含めて突き合わせる
    #     2: extra に含まれ、必要依存は満たされたままであることを確認する
    #     3: 無視対象のパッケージは extra に含まれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_check_dependencies_reports_extra_without_failing(self) -> None:
        report = check_dependencies(
            {"numpy": None},
            {"numpy": "1.26.0", "extra-pkg": "2.0", "pip": "24.0"},
        )

        self.assertEqual(report.extra, ("extra-pkg",))
        self.assertEqual(report.missing, ())
        self.assertTrue(report.is_satisfied)

    # {
    #   責務: [test_check_dependencies_detects_version_mismatch: 版指定と導入版の不一致を検出することを確認する]
    #   処理: [
    #     1: 版を固定した依存と異なる版を導入した状態で突き合わせる
    #     2: 版不一致として必要版と導入版が返ることを確認する
    #     3: 版指定のない依存は版不一致にならないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_check_dependencies_detects_version_mismatch(self) -> None:
        report = check_dependencies(
            {"torch": "2.1.0", "requests": None},
            {"torch": "2.3.1", "requests": "2.31.0"},
        )

        self.assertEqual(
            report.version_mismatch,
            (VersionMismatch(name="torch", required="2.1.0", installed="2.3.1"),),
        )
        self.assertEqual(report.missing, ())
        self.assertFalse(report.is_satisfied)

    # {
    #   責務: [test_check_dependencies_normalizes_names: パッケージ名の表記揺れを同一視することを確認する]
    #   処理: [
    #     1: 大文字・区切り文字の違う名前同士を突き合わせる
    #     2: 不足や過剰として誤検出されないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_check_dependencies_normalizes_names(self) -> None:
        self.assertEqual(normalize_package_name("My_Pkg.Name"), "my-pkg-name")
        report = check_dependencies(
            {"Pillow": None, "my_pkg": None}, {"pillow": "10.0", "My-Pkg": "1.0"}
        )

        self.assertTrue(report.is_satisfied)
        self.assertEqual(report.extra, ())

    # {
    #   責務: [test_check_dependencies_rejects_duplicate_after_normalization: 正規化後に重複する必要依存を拒否することを確認する]
    #   処理: [
    #     1: 表記だけが違う同じ依存を必要依存に並べて突き合わせる
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 正規化後の重複は拒否される]
    # }
    def test_check_dependencies_rejects_duplicate_after_normalization(self) -> None:
        with self.assertRaises(ValueError):
            check_dependencies({"my_pkg": None, "my-pkg": None}, {})

    # {
    #   責務: [test_dependency_report_default_is_satisfied: 既定の確認結果が満足扱いになることを確認する]
    #   処理: [
    #     1: 既定値のDependencyReportを作る
    #     2: 満足判定がTrueになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_dependency_report_default_is_satisfied(self) -> None:
        self.assertTrue(DependencyReport().is_satisfied)


if __name__ == "__main__":
    unittest.main()
