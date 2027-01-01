"""タブごとの専用venvの配置パス・起動コマンド・依存確認結果を計算する純粋ロジック。

venvの作成・pip実行・プロセス起動は行わず、パスとコマンドの組み立て、
および必要依存と導入済み依存の突き合わせだけを担当する。
ファイルシステムやサブプロセスには一切触れない。
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath, PureWindowsPath

# タブ専用venvを置く親ディレクトリ名。base_dir直下に作る。
TAB_VENV_ROOT_NAME = "venvs"
# タブ名として許可する形式。英数字で始まり、英数字・_・- のみ、最大64文字。パス区切りや..を拒否する。
TAB_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
# 過剰扱いしないパッケージ名（venv作成時に標準で入るもの）。PEP 503 正規化後の名前。
DEFAULT_IGNORED_PACKAGES = frozenset({"pip", "setuptools", "wheel"})


# {
#   責務: [VersionMismatch: 必要版と導入済み版が一致しない依存1件を表現する]
#   フィールド: [
#     name: PEP 503 正規化済みのパッケージ名
#     required: 宣言された必要版
#     installed: 導入済みの版
#   ]
#   処理: []
#   引数: []
#   戻り値: []
# }
@dataclass(frozen=True)
class VersionMismatch:
    name: str
    required: str
    installed: str


# {
#   責務: [DependencyReport: 必要依存と導入済み依存の突き合わせ結果を保持する]
#   フィールド: [
#     missing: 必要だが導入されていないパッケージ名の並び
#     extra: 導入されているが宣言されていないパッケージ名の並び（情報扱い）
#     version_mismatch: 必要版と導入済み版が異なる依存の並び
#   ]
#   処理: [
#     1: 不足と版不一致の有無から、必要依存を満たしているかを判定する
#   ]
#   引数: []
#   戻り値: []
#   補足: [extra は満足判定に影響させない。判定は is_satisfied で行う]
# }
@dataclass(frozen=True)
class DependencyReport:
    missing: tuple[str, ...] = ()
    extra: tuple[str, ...] = ()
    version_mismatch: tuple[VersionMismatch, ...] = ()

    # {
    #   責務: [is_satisfied: 必要依存がすべて満たされているかを返す]
    #   処理: [
    #     1: 不足がないかを確認する
    #     2: 版不一致がないかを確認する
    #   ]
    #   引数: []
    #   戻り値: [satisfied: 不足・版不一致がどちらも無い場合 True]
    # }
    @property
    def is_satisfied(self) -> bool:
        # 過剰（extra）は情報扱いのため判定に含めない
        return not self.missing and not self.version_mismatch


# {
#   責務: [normalize_package_name: パッケージ名を PEP 503 形式へ正規化する]
#   処理: [
#     1: 区切り文字（-, _, .）の連続を - に置換する
#     2: 小文字へ変換する
#   ]
#   引数: [name: 正規化前のパッケージ名]
#   戻り値: [normalized: 正規化後のパッケージ名]
# }
def normalize_package_name(name: str) -> str:
    # Pillow と pillow、my_pkg と my-pkg を同じ依存として扱う
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


# {
#   責務: [normalize_tab_name: タブ名がvenv配置名として安全な形式か検証する]
#   処理: [
#     1: 文字列であり、許可形式に完全一致するかを確認する
#     2: 検証済みのタブ名を返す
#   ]
#   引数: [tab_name: タブの名前]
#   戻り値: [tab_name: 検証済みのタブ名]
#   エラー: [ValueError: 文字列でない、または許可形式に合わない場合]
# }
def normalize_tab_name(tab_name: str) -> str:
    if not isinstance(tab_name, str) or not TAB_NAME_PATTERN.fullmatch(tab_name):
        raise ValueError(f"タブ名がvenv配置名として不正です: {tab_name!r}")
    return tab_name


# {
#   責務: [resolve_tab_venv_dir: タブ専用venvの配置パスを計算する]
#   処理: [
#     1: タブ名を検証する
#     2: base_dir / venvs / タブ名 のパスを組み立てる
#   ]
#   引数: [
#     base_dir: venv群を置く基準ディレクトリ
#     tab_name: タブの名前
#   ]
#   戻り値: [venv_dir: タブ専用venvのディレクトリパス（作成はしない）]
#   エラー: [ValueError: タブ名が不正な場合]
# }
def resolve_tab_venv_dir(base_dir: PurePath, tab_name: str) -> PurePath:
    return base_dir / TAB_VENV_ROOT_NAME / normalize_tab_name(tab_name)


# {
#   責務: [venv_python_path: venv内のPython実行ファイルのパスを計算する]
#   処理: [
#     1: Windowsでは Scripts/python.exe、それ以外では bin/python を選ぶ
#     2: venvディレクトリ配下のパスを組み立てる
#   ]
#   引数: [
#     venv_dir: venvのディレクトリパス
#     is_windows: Windows向けのパス規則を使う場合 True
#   ]
#   戻り値: [python_path: venv内のPython実行ファイルのパス（存在確認はしない）]
# }
def venv_python_path(venv_dir: PurePath, is_windows: bool) -> PurePath:
    if is_windows:
        return PureWindowsPath(str(venv_dir)) / "Scripts" / "python.exe"
    return PurePath(venv_dir) / "bin" / "python"


# {
#   責務: [build_launch_command: タブ専用venvのPythonでスクリプトを起動する引数列を組み立てる]
#   処理: [
#     1: スクリプトパスが空でないかを確認する
#     2: venv内のPython、スクリプト、追加引数の順に並べる
#   ]
#   引数: [
#     venv_dir: 起動に使うvenvのディレクトリパス
#     is_windows: Windows向けのパス規則を使う場合 True
#     script_path: 起動するスクリプトのパス
#     args: スクリプトへ渡す追加引数
#   ]
#   戻り値: [command: subprocessへ渡せる引数列（起動はしない）]
#   エラー: [ValueError: スクリプトパスが空の場合]
# }
def build_launch_command(
    venv_dir: PurePath,
    is_windows: bool,
    script_path: str,
    args: Sequence[str] = (),
) -> tuple[str, ...]:
    if not script_path:
        raise ValueError("起動スクリプトのパスが空です")
    python_path = venv_python_path(venv_dir, is_windows)
    return (str(python_path), script_path, *args)


# {
#   責務: [check_dependencies: 必要依存と導入済み依存を突き合わせ、不足・過剰・版不一致を求める]
#   処理: [
#     1: 必要依存と導入済み依存のパッケージ名を正規化する
#     2: 必要依存の名前が正規化後も重複しないか確認する
#     3: 導入されていない必要依存を不足として集める
#     4: 版指定のある必要依存と導入済み版を比べ、不一致を集める
#     5: 宣言されず無視対象でもない導入済み依存を過剰として集める
#     6: 各結果を名前順に並べて返す
#   ]
#   引数: [
#     required: 必要依存の名前から必要版への対応（版None は版を問わない）
#     installed: 導入済み依存の名前から導入版への対応
#     ignored: 過剰扱いしないパッケージ名の集合
#   ]
#   戻り値: [report: 不足・過剰・版不一致を保持する DependencyReport]
#   エラー: [ValueError: 必要依存の名前が正規化後に重複する場合]
# }
def check_dependencies(
    required: Mapping[str, str | None],
    installed: Mapping[str, str],
    ignored: Iterable[str] = DEFAULT_IGNORED_PACKAGES,
) -> DependencyReport:
    required_versions = {
        normalize_package_name(name): (version.strip() if version else None)
        for name, version in required.items()
    }
    if len(required_versions) != len(required):
        raise ValueError("必要依存のパッケージ名が正規化後に重複しています")

    installed_versions = {
        normalize_package_name(name): version.strip() for name, version in installed.items()
    }
    ignored_names = {normalize_package_name(name) for name in ignored}

    missing = sorted(name for name in required_versions if name not in installed_versions)

    mismatches = sorted(
        (
            VersionMismatch(
                name=name,
                required=expected,
                installed=installed_versions[name],
            )
            for name, expected in required_versions.items()
            if expected is not None
            and name in installed_versions
            and installed_versions[name] != expected
        ),
        key=lambda mismatch: mismatch.name,
    )

    extra = sorted(
        name
        for name in installed_versions
        if name not in required_versions and name not in ignored_names
    )

    return DependencyReport(
        missing=tuple(missing),
        extra=tuple(extra),
        version_mismatch=tuple(mismatches),
    )
