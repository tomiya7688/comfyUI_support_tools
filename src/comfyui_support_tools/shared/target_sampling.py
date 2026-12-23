"""フィルタ通過フレームから目標枚数を決定的に選ぶ純粋関数を提供するモジュール。"""

from __future__ import annotations

import random
from collections.abc import Sequence


# {
#   責務: [sample_target_frames: フィルタ通過フレームから目標枚数分のフレーム番号を決定的に選ぶ]
#   処理: [候補を重複排除して昇順にする, 候補が足りる場合は等間隔に目標枚数を抽出する, 足りない場合は全候補に seed 由来の繰り返しを加えて目標枚数にする, 結果を昇順のタプルで返す]
#   引数: [candidates: フィルタを通過したフレーム番号の列, target: 必要な出力枚数, seed: 不足分を埋める乱数の種]
#   戻り値: [tuple[int, ...]: 昇順にソートされた目標枚数のフレーム番号]
#   エラー: [ValueError: candidatesが空の場合, targetが1未満の場合]
# }
def sample_target_frames(candidates: Sequence[int], target: int, seed: int) -> tuple[int, ...]:
    # 目標枚数は1以上の整数であること（bool は整数として扱わない）
    if isinstance(target, bool) or not isinstance(target, int) or target < 1:
        raise ValueError("target は1以上の整数である必要があります")
    # 候補が空だと選べないため拒否する
    if len(candidates) == 0:
        raise ValueError("candidates が空です")

    # 重複を除き昇順に整えて、入力順に依存しない結果にする
    unique_sorted = sorted(set(candidates))
    count = len(unique_sorted)

    if count >= target:
        # 候補が足りる場合は位置を等間隔に抽出する（step >= 1 のため結果は狭義単調増加）
        return tuple(unique_sorted[index * count // target] for index in range(target))

    # 候補が足りない場合は全候補を残し、不足分を seed 固定の乱数で候補から繰り返し選ぶ
    rng = random.Random(seed)
    fill = [rng.choice(unique_sorted) for _ in range(target - count)]
    return tuple(sorted([*unique_sorted, *fill]))
