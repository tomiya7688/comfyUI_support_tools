from __future__ import annotations

import os
import re
import secrets
from collections.abc import Callable


# {
#   責務: [parse_loops: 生成回数の文字列を正の整数へ変換する純粋関数]
#   処理: [1: 前後の空白を除く, 2: intへ変換する, 3: 0以下なら不正として扱う]
#   引数: [text: 生成回数の入力文字列]
#   戻り値: [int: 正の生成回数]
#   エラー: [ValueError: 整数でない、または0以下の場合]
#   補足: [ファイル入出力を持たないため、テストやGUI以外からも使える]
# }
def parse_loops(text: str) -> int:
    try:
        loops = int(text.strip())
    except ValueError:
        raise ValueError("loops は正の整数で指定してください") from None
    if loops <= 0:
        raise ValueError("loops は正の整数で指定してください")
    return loops


# {
#   責務: [expand_choices: {a|b|c} 形式の選択肢を1つずつ選んで展開する純粋関数]
#   処理: [1: 最初に見つかった波括弧の中身を|で分ける, 2: choose で1つ選ぶ, 3: 置換して残りがなくなるまで繰り返す]
#   引数: [text: 展開前の文字列, choose: 選択肢のlistから1つ返す関数]
#   戻り値: [str: 選択肢を展開した文字列]
#   補足: [乱数源を引数で差し替えられるため、テストでは決まった選択を使える]
# }
def expand_choices(text: str, choose: Callable[[list[str]], str] = secrets.choice) -> str:
    pattern = re.compile(r"\{([^{}]+)\}")
    while True:
        match = pattern.search(text)
        if not match:
            break
        options = [part.strip() for part in match.group(1).split("|")]
        choice = choose(options) if options else ""
        text = text[: match.start()] + choice + text[match.end() :]
    return text


# {
#   責務: [resolve_root_dir: ワイルドカード展開の基準フォルダを決める純粋関数]
#   処理: [1: 自動反映なら入力ファイルのフォルダを返す, 2: 手動なら指定値の空白を除いて使う, 3: 指定値が空なら入力ファイルのフォルダを使う]
#   引数: [input_file: 入力ファイルのパス, auto_root_dir: 自動反映するか, root_dir: 手動指定の基準フォルダ]
#   戻り値: [str: 基準フォルダのパス]
#   補足: [フォルダ作成などのI/Oは行わない]
# }
def resolve_root_dir(input_file: str, auto_root_dir: bool, root_dir: str) -> str:
    if auto_root_dir:
        return os.path.dirname(input_file)
    return root_dir.strip() or os.path.dirname(input_file)
