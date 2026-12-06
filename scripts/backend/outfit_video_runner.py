"""ffmpeg・ffprobeなど外部コマンドを実際に実行する。Tkinter非依存で、失敗は例外にする。"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence

DEFAULT_TIMEOUT_SECONDS = 600.0


# {
#   責務: [CommandError: 外部コマンドが失敗した（0以外で終了、時間切れ、起動できない）ことを表す例外]
#   フィールド: [なし: メッセージのみを持つ]
# }
class CommandError(RuntimeError):
    """外部コマンドが0以外で終了した、または時間内に終わらなかった時の例外。"""


# {
#   責務: [run_command: 外部コマンドを実行し、標準出力を返す]
#   処理: [1: 引数の列をそのまま起動する（シェルを通さない）, 2: 終了コードが0以外なら例外にする, 3: 標準出力を文字列で返す]
#   引数: [command: 実行するコマンドの引数列, timeout_seconds: 最長の実行時間（秒）]
#   戻り値: [str: 標準出力]
#   エラー: [CommandError: 0以外で終了、時間切れ、または起動できない場合]
#   補足: [ffmpegの出力先への書き出しは標準出力を使わないため、戻り値は空でもよい]
# }
def run_command(command: Sequence[str], timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> str:
    try:
        completed = subprocess.run(
            list(command),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise CommandError(f"timed out: {command[0]}") from error
    except OSError as error:
        raise CommandError(f"cannot start {command[0]}: {error}") from error
    if completed.returncode != 0:
        tail = completed.stderr.strip().splitlines()[-3:]
        raise CommandError(f"{command[0]} exited with {completed.returncode}: {' | '.join(tail)}")
    return completed.stdout
