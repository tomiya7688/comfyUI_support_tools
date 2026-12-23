"""Build the Kadoka Tools one-dir distribution with PyInstaller."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_BUILD_TOOL_DIR = str(Path(__file__).resolve().parent)
if _BUILD_TOOL_DIR not in sys.path:
    sys.path.insert(0, _BUILD_TOOL_DIR)
from license_inventory import collect_license_inventory

APP_NAME = "KadokaTools"
EXCLUDED_MODULES = ("torch", "torchvision", "torchaudio")
MINIMUM_PYTHON = (3, 11, 18)
MAXIMUM_PYTHON_EXCLUSIVE = (3, 13)


# {
#   責務: [_require_supported_python: 配布ビルドで使うCPythonの対応範囲を検証する]
#   処理: [1: 実装名を確認する, 2: 最低版と上限版を検証する]
#   引数: [version: 検証対象のPython版, implementation: Python実装名]
#   戻り値: []
# }
def _require_supported_python(
    version: tuple[int, ...] = sys.version_info,
    implementation: str = sys.implementation.name,
) -> None:
    """Reject unsupported or non-CPython build interpreters before packaging."""
    if (
        implementation != "cpython"
        or version[:3] < MINIMUM_PYTHON
        or version[:2] >= MAXIMUM_PYTHON_EXCLUSIVE
    ):
        minimum = ".".join(map(str, MINIMUM_PYTHON))
        maximum = MAXIMUM_PYTHON_EXCLUSIVE[1] - 1
        raise RuntimeError(f"The one-dir build requires CPython {minimum} through 3.{maximum}.")


# {
# 責務: [ executable_path: one-dir build出力の実行fileのpathを返す ]
# 処理: [ 1: Windowsなら.exe拡張子を付ける, 2: 出力directoryの配下の実行file pathを返す ]
# 引数: [ output: 出力directory ]
# 戻り値: [ path: 実行file path ]
# }
def executable_path(output: Path) -> Path:
    suffix = ".exe" if os.name == "nt" else ""
    return output / APP_NAME / f"{APP_NAME}{suffix}"


# {
# 責務: [ _build_environment: PyInstaller実行用の環境変数を作る ]
# 処理: [ 1: 現在の環境変数を複製する, 2: PYTHONHOMEとPYTHONPATHを除く, 3: user site を無効にする, 4: Windowsでは許可するPATHだけに絞る ]
# 引数: []
# 戻り値: [ environment: 環境変数の辞書 ]
# }
def _build_environment() -> dict[str, str]:
    environment = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH"):
        environment.pop(key, None)
    environment["PYTHONNOUSERSITE"] = "1"
    if os.name == "nt":
        system_root = Path(
            environment.get("SystemRoot") or environment.get("WINDIR") or r"C:\Windows"
        )
        allowed_paths = (
            Path(sys.prefix) / "Scripts",
            Path(sys.base_prefix),
            system_root / "System32",
            system_root,
        )
        environment["PATH"] = os.pathsep.join(str(path) for path in allowed_paths)
    return environment


# {
# 責務: [ build: PyInstallerでone-dir配布物を作り、必要なfileを同梱する ]
# 処理: [ 1: 対応Python versionを確認する, 2: 作業directoryと出力directoryを作る, 3: PyInstallerのcommandを組み立てて実行する, 4: 学習用lora_trainer.pyと必須のlicense fileを配布先へコピーする, 5: license inventoryを集める, 6: 実行fileのpathを返す ]
# 引数: [ root: repository root, output: 出力directory ]
# 戻り値: [ executable: 生成された実行file path ]
# エラー: [ FileNotFoundError: 実行file・license file・trainerが無い, CalledProcessError: PyInstallerが失敗した ]
# 副作用: [ PyInstallerのsubprocessを起動する, build/とoutput配下を作成・上書きする, license fileとtrainerをコピーする ]
# }
def build(root: Path, output: Path) -> Path:
    _require_supported_python()
    work_dir = root / "build" / "pyinstaller"
    work_dir.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--contents-directory",
        ".",
        "--name",
        APP_NAME,
        "--distpath",
        str(output),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(work_dir),
        "--paths",
        str(root / "src"),
    ]
    for module_name in EXCLUDED_MODULES:
        command.extend(("--exclude-module", module_name))
    command.append(str(root / "tabbed_tools_gui.py"))

    subprocess.run(command, cwd=root, env=_build_environment(), check=True)

    distribution_dir = output / APP_NAME
    (distribution_dir / "user_data" / "input" / "config" / "common").mkdir(
        parents=True,
        exist_ok=True,
    )
    executable = executable_path(output)
    if not executable.is_file():
        raise FileNotFoundError(f"PyInstaller output executable was not created: {executable}")
    for filename in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        source = root / filename
        if not source.is_file():
            raise FileNotFoundError(f"Required license notice was not found: {source}")
        shutil.copy2(source, distribution_dir / filename)
    # モデル学習の学習本体は別の Python（専用環境）で実行するため、実行ファイルとは別にファイルとして配る
    trainer_source = root / "tools" / "model_training" / "lora_trainer.py"
    if not trainer_source.is_file():
        raise FileNotFoundError(f"Model training trainer was not found: {trainer_source}")
    trainer_target = distribution_dir / "tools" / "model_training" / "lora_trainer.py"
    trainer_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(trainer_source, trainer_target)
    collect_license_inventory(root, distribution_dir, work_dir / APP_NAME / "COLLECT-00.toc")
    return executable


# {
# 責務: [ run_smoke_test: 生成した実行fileを通常UIとshell UIの両方で起動確認する ]
# 処理: [ 1: 実行fileのpathを解決する, 2: PYTHONHOME・PYTHONPATHを除いた環境を作る, 3: 一時directoryをcwdにして各flagで起動する ]
# 引数: [ executable: 実行file path ]
# 戻り値: []
# エラー: [ CalledProcessError: いずれかの起動が失敗した, TimeoutExpired: 60秒以内に終わらなかった ]
# 副作用: [ 実行fileを一時directoryで起動する, 一時directoryを作成・削除する ]
# }
def run_smoke_test(executable: Path) -> None:
    # Do not accidentally import from the checkout or a user's Python setup.
    executable = executable.resolve()
    environment = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH"):
        environment.pop(key, None)
    environment["PYTHONNOUSERSITE"] = "1"
    if os.name == "nt":
        system_root = Path(os.environ["SystemRoot"])
        environment["PATH"] = os.pathsep.join((str(system_root / "System32"), str(system_root)))
    with tempfile.TemporaryDirectory(prefix="Kadoka smoke 日本語 ") as cwd:
        for flags in (("--smoke-test",), ("--new-ui", "--smoke-test"), ("--shell-smoke-test",)):
            subprocess.run(
                [str(executable), *flags],
                cwd=cwd,
                env=environment,
                check=True,
                timeout=60,
            )


# {
# 責務: [ main: one-dir buildのCLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: 出力先を決めてbuildする, 3: 指定時はsmoke testを行う, 4: 結果のdirectoryを表示する ]
# 引数: [ --root: repository root（既定はこのfileの上位2階層）, --output: 出力directory（既定はroot/dist）, --smoke-test: 生成後に起動確認も行う ]
# 戻り値: []
# 副作用: [ buildの副作用を持つ, 標準出力へ結果を表示する ]
# }
def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Kadoka Tools one-dir distribution")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Test both frozen UIs, including real Tk creation for the workspace.",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    output = (args.output or root / "dist").resolve()
    executable = build(root, output)
    if args.smoke_test:
        run_smoke_test(executable)
    print(f"one-dir build ready: {executable.parent}")


if __name__ == "__main__":
    main()
