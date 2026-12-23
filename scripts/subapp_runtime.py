from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .context import APP_DIR


# {
#   責務: [アプリ名から実行file上書き用の環境変数名を作る]
#   処理: [1: 英数字以外を_へ置換する, 2: 大文字化する, 3: KADOKA_TOOLS_<名前>_EXEの形にする]
#   引数: [app_name: アプリ名]
#   戻り値: [str: 環境変数名]
# }
def _env_key(app_name: str) -> str:
    normalized = "".join(ch if ch.isalnum() else "_" for ch in app_name).upper()
    return f"KADOKA_TOOLS_{normalized}_EXE"


# {
#   責務: [同梱された兄弟実行fileのpathを、Python・venv・PATHを使わずに解決する]
#   処理: [1: 環境変数が設定されていればそのpathを返す, 2: .exe名を補う, 3: APP_DIR直下とapps/<名前>/の順に存在するものを返す, 4: 無ければAPP_DIR直下の候補を返す]
#   引数: [app_name: アプリ名]
#   戻り値: [Path: 実行fileのpath（存在するとは限らない）]
# }
def packaged_executable(app_name: str) -> Path:
    """Resolve a packaged sibling executable without using Python/venv/PATH."""
    configured = os.environ.get(_env_key(app_name), "").strip()
    if configured:
        return Path(configured).expanduser().resolve()

    filename = app_name if app_name.lower().endswith(".exe") else f"{app_name}.exe"
    candidates = (
        APP_DIR / filename,
        APP_DIR / "apps" / Path(filename).stem / filename,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


# {
#   責務: [同梱実行fileを直接起動する]
#   処理: [1: 実行fileの存在を確認する, 2: 引数を文字列へ変換する, 3: Popenで起動する（Windowsは分離用flagを付ける）]
#   引数: [executable: 実行fileのpath, args: 追加の引数, cwd: 作業フォルダ（省略時は実行fileのフォルダ）, env: 環境変数]
#   戻り値: [subprocess.Popen: 起動した子process]
#   エラー: [FileNotFoundError: 実行fileが無い場合]
#   補足: [Pythonのinterpreterへのfallbackは行わない]
#   副作用: [子processを起動する]
# }
def launch_packaged_executable(
    executable: Path,
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.Popen:
    """Launch a packaged executable directly. No Python interpreter fallback is allowed."""
    if not executable.is_file():
        raise FileNotFoundError(f"packaged executable not found: {executable}")
    return subprocess.Popen(
        [str(executable), *map(str, args)],
        cwd=str(cwd or executable.parent),
        env=env,
        creationflags=0x00000200 if os.name == "nt" else 0,
    )
