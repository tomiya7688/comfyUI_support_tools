from __future__ import annotations

from collections.abc import Iterable


# {
#   責務: [find_brace_error: 1ファイル分の行から波括弧の不整合を探し、最初のエラーメッセージを返す]
#   処理: [1: 行と文字を順に走査して{と}の残数を数える, 2: 残数が負になった行で閉じ過ぎとして即返す, 3: 最後に残数が0でなければ不足として返す]
#   引数: [path_text: メッセージに出すファイル名, lines: 行のiterable]
#   戻り値: [str | None: 不整合の説明。正常ならNone]
#   補足: [最初の不整合で止まる。呼び出し側の表示内容を従来と同じにするためである]
# }
def find_brace_error(path_text: str, lines: Iterable[str]) -> str | None:
    balance = 0
    for number, line in enumerate(lines, 1):
        for character in line:
            if character == "{":
                balance += 1
            elif character == "}":
                balance -= 1
                if balance < 0:
                    return f"[ERROR] Too many closing braces in {path_text} at line {number}"
    if balance != 0:
        return f"[ERROR] Unbalanced braces in {path_text}: final balance = {balance}"
    return None
