from __future__ import annotations


# {
#   責務: [remove_duplicate_lines: 改行を含む行の列から重複行を取り除く純粋関数]
#   処理: [1: 出現順に走査する, 2: 初出の行だけを残す, 3: 改行の有無も行の一部として比較する]
#   引数: [lines: 改行を含んだままの行のlist]
#   戻り値: [list[str]: 初出順の一意な行のlist]
#   補足: [ファイル入出力を持たないため、テストやGUI以外からも使える]
# }
def remove_duplicate_lines(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for line in lines:
        if line not in seen:
            seen.add(line)
            unique.append(line)
    return unique
