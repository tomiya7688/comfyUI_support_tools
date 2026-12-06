from __future__ import annotations


# {
#   責務: [priority_creation_flags: 7-Zip起動時の優先度指定からWindowsのcreationflagsを求める純粋関数]
#   処理: [1: 空の指定はbelow_normalとみなす, 2: 小文字化して判定する, 3: idleは0x40, normalは0, それ以外は0x4000を返す]
#   引数: [priority_mode: 優先度の指定文字列(idle, below_normal, normal)]
#   戻り値: [int: subprocess.Popenへ渡すcreationflags]
#   補足: [Windows以外では呼び出し側で使わないため、ファイル入出力を持たず単体でテストできる]
# }
def priority_creation_flags(priority_mode: str | None) -> int:
    mode = (priority_mode or "below_normal").lower()
    if mode == "idle":
        return 0x00000040
    if mode == "normal":
        return 0
    return 0x00004000
