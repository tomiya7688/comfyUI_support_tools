from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy


# {
#   責務: [validate_output_paths: 出力ファイルの指定が保存に使えるか検証する]
#   処理: [1: 出力ファイル名の有無を確認する, 2: 入力ファイルが指定されている場合は同一パスを拒否する]
#   引数: [input_file: 入力ファイルの文字列（空でもよい）, output_file: 出力ファイルの文字列]
#   戻り値: [list[str]: 問題の一覧（空なら保存可能）]
#   補足: [読み込み元と保存先が同じだと元ファイルを置き換えてしまうため拒否する]
# }
def validate_output_paths(input_file: str, output_file: str) -> list[str]:
    errors: list[str] = []
    if not output_file.strip():
        errors.append("出力ファイルを指定してください")
        return errors
    target = Path(output_file.strip()).expanduser()
    if not target.name:
        errors.append("出力ファイル名を指定してください")
        return errors
    if input_file.strip():
        source = Path(input_file.strip()).expanduser()
        if source.resolve() == target.resolve():
            errors.append("入力ファイルと出力ファイルが同じです")
    return errors


# {
#   責務: [save_prompt_text: プロンプト本文を原子的に保存する]
#   処理: [1: 末尾改行を1つにそろえる, 2: UTF-8へ変換する, 3: 既存ファイルを置き換える形で書き込む, 4: 保存先を返す]
#   引数: [path: 保存先のパス, text: 保存する本文]
#   戻り値: [Path: 実際に保存したパス]
#   副作用: [保存先のファイルを作成または置き換える]
#   エラー: [OSError: 書き込みに失敗した場合]
#   補足: [途中で失敗しても不完全な内容が残らないようにする]
# }
def save_prompt_text(path: Path, text: str) -> Path:
    payload = (text.rstrip("\n") + "\n").encode("utf-8")
    ref = atomic_write_bytes(path, payload, policy=ConflictPolicy.OVERWRITE)
    return ref.path
