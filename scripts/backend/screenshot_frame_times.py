from __future__ import annotations

import random


# {
#   責務: [pick_frame_times: 動画長からスクリーンショットを撮る時刻を無作為に選ぶ純粋関数]
#   処理: [1: 0からdurationまでの一様乱数を frames*2 個作る, 2: その中から frames 個を無作為に選ぶ, 3: 時刻を昇順に並べて返す]
#   引数: [duration: 動画の長さ（秒）, frames: 抽出する枚数]
#   戻り値: [list[float]: 昇順に並んだ抽出時刻（秒）のlist]
#   補足: [ファイル入出力を持たず、乱数の種を固定すれば結果を再現できる]
# }
def pick_frame_times(duration: float, frames: int) -> list[float]:
    candidates = [random.uniform(0, duration) for _ in range(frames * 2)]
    return sorted(random.sample(candidates, frames))
