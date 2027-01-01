from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass


# {
# 責務: [ DiffContext: 差分由来の変更file・symbol・patch行を保持する ]
# フィールド: [ changed_files: 変更file一覧, changed_symbols: 変更symbol一覧, patch_lines: 抜粋したdiff行 ]
# }
@dataclass(frozen=True)
class DiffContext:
    changed_files: list[str]
    changed_symbols: list[str]
    patch_lines: list[str]


_SYMBOL_PATTERNS = (
    re.compile(r"^@@.*@@\s*(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(r"^[+-]\s*(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)"),
)


# {
# 責務: [ _run_git: git commandを実行し標準出力を返す ]
# 処理: [ 1: git引数を前置する, 2: subprocessでgitを実行する, 3: 標準出力を返す ]
# 引数: [ args: git subcommandと引数のlist ]
# 戻り値: [ stdout: 標準出力文字列 ]
# エラー: [ OSError: gitを起動できない, CalledProcessError: gitが非0終了した ]
# }
def _run_git(args: list[str]) -> str:
    proc = subprocess.run(["git", *args], check=True, capture_output=True, text=True)
    return proc.stdout


# {
# 責務: [ collect_diff_context: base..HEADの差分から変更情報を収集する ]
# 処理: [ 1: 変更file一覧を取得する, 2: Python差分を取得する, 3: 変更symbolとdiff抜粋を集める, 4: 上限を適用してDiffContextを返す ]
# 引数: [ base: 比較元ref, max_patch_lines: diff抜粋の最大行数 ]
# 戻り値: [ context: DiffContext ]
# エラー: [ OSError・CalledProcessError: git取得に失敗した時は空のDiffContextを返す ]
# }
def collect_diff_context(base: str = "main", max_patch_lines: int = 80) -> DiffContext:
    try:
        changed_files = [
            line.strip()
            for line in _run_git(["diff", "--name-only", f"{base}...HEAD"]).splitlines()
            if line.strip()
        ]
        diff = _run_git(["diff", "--unified=0", f"{base}...HEAD", "--", "*.py"])
    except (OSError, subprocess.CalledProcessError):
        return DiffContext([], [], [])

    symbols: list[str] = []
    patch_lines: list[str] = []
    for raw in diff.splitlines():
        if raw.startswith(("diff --git ", "index ", "--- ", "+++ ")):
            continue
        for pattern in _SYMBOL_PATTERNS:
            match = pattern.match(raw)
            if match and match.group(1) not in symbols:
                symbols.append(match.group(1))
                break
        if raw.startswith(("@@", "+", "-")) and len(patch_lines) < max_patch_lines:
            patch_lines.append(raw[:240])

    return DiffContext(changed_files[:30], symbols[:30], patch_lines)


# {
# 責務: [ to_dict: DiffContextを辞書へ変換する ]
# 処理: [ 1: dataclassを辞書へ変換する ]
# 引数: [ context: 変換元のDiffContext ]
# 戻り値: [ data: 辞書 ]
# }
def to_dict(context: DiffContext) -> dict[str, object]:
    return asdict(context)
