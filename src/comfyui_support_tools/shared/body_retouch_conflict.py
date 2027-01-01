from __future__ import annotations

from dataclasses import dataclass

from comfyui_support_tools.shared.contracts.body_retouch_intent import (
    BodyRetouchIntent,
    BodyRetouchOperation,
)
from comfyui_support_tools.shared.contracts.body_retouch_region import (
    NormalizedRetouchRegion,
    PixelRect,
)

# 互いに逆向きの操作の組。同じ部位に同時に指定されると矛盾するため、確認が必要になる。
_OPPOSITE_OPERATIONS: dict[BodyRetouchOperation, BodyRetouchOperation] = {
    BodyRetouchOperation.INCREASE: BodyRetouchOperation.DECREASE,
    BodyRetouchOperation.DECREASE: BodyRetouchOperation.INCREASE,
    BodyRetouchOperation.LENGTHEN: BodyRetouchOperation.SHORTEN,
    BodyRetouchOperation.SHORTEN: BodyRetouchOperation.LENGTHEN,
}


# {
#   責務: [RegionBatchPlan: 複数の編集範囲を、互いに干渉しない組とそれ以外に分けた実行計画を表す]
#   フィールド: [batches: 干渉でつながる範囲の添字の組。各組は昇順で、組同士は独立している, needs_order_confirmation: 1組に2つ以上の範囲があり、操作順の確認が必要か]
# }
@dataclass(frozen=True)
class RegionBatchPlan:
    batches: tuple[tuple[int, ...], ...]
    needs_order_confirmation: bool


# {
#   責務: [rects_overlap: 2つの矩形が面積を共有するかを判定する。辺が接するだけの場合は重ならないとする]
#   処理: [1: 横方向に重なるか確認する, 2: 縦方向に重なるか確認する, 3: 両方重なる時だけ真を返す]
#   引数: [first: 1つ目の矩形（右端と下端は含まない）, second: 2つ目の矩形（右端と下端は含まない）]
#   戻り値: [bool: 面積を共有する場合は真]
# }
def rects_overlap(first: PixelRect, second: PixelRect) -> bool:
    # 横方向と縦方向の両方で、開区間が交わるかを確認する
    horizontal = first.left < second.right and second.left < first.right
    vertical = first.top < second.bottom and second.top < first.bottom
    return horizontal and vertical


# {
#   責務: [find_overlapping_region_pairs: 編集許可範囲が重なる範囲の組を、添字の昇順で列挙する]
#   処理: [1: 全ての範囲の組を添字の順に調べる, 2: 編集許可範囲が重なる組を集める, 3: 添字の組を返す]
#   引数: [regions: 正規化済みの編集範囲の列]
#   戻り値: [tuple[tuple[int, int], ...]: 重なる範囲の添字の組（小さい方が先）]
#   補足: [編集許可範囲を用いる。余白の内側で変化が起こりうるため、対象範囲だけでは干渉を見落とすおそれがある]
# }
def find_overlapping_region_pairs(
    regions: tuple[NormalizedRetouchRegion, ...],
) -> tuple[tuple[int, int], ...]:
    pairs: list[tuple[int, int]] = []
    for first_index in range(len(regions)):
        for second_index in range(first_index + 1, len(regions)):
            first = regions[first_index].edit_allowed_rect
            second = regions[second_index].edit_allowed_rect
            if rects_overlap(first, second):
                pairs.append((first_index, second_index))
    return tuple(pairs)


# {
#   責務: [plan_region_batches: 編集許可範囲の干渉でつながる範囲を組にまとめ、一括実行できるかを判定する]
#   処理: [1: 重なる組から隣接関係を作る, 2: 未訪問の範囲から連結成分を深さ優先で集める, 3: 各組を昇順にして組の列へ加える, 4: 2つ以上の範囲を含む組があれば操作順の確認を必要とする, 5: 計画を返す]
#   引数: [regions: 正規化済みの編集範囲の列]
#   戻り値: [RegionBatchPlan: 干渉でつながる組の列と、操作順の確認の要否]
#   補足: [組の順は先頭の添字の昇順で決定的に並ぶ。範囲のキャラクターIDは見ず、画像上の重なりだけで判定する（安全側）]
# }
def plan_region_batches(regions: tuple[NormalizedRetouchRegion, ...]) -> RegionBatchPlan:
    # 重なる範囲同士を隣接として記録する
    adjacency: dict[int, list[int]] = {index: [] for index in range(len(regions))}
    for first_index, second_index in find_overlapping_region_pairs(regions):
        adjacency[first_index].append(second_index)
        adjacency[second_index].append(first_index)

    # 未訪問の範囲から連結成分を集める
    visited: set[int] = set()
    batches: list[tuple[int, ...]] = []
    for start in range(len(regions)):
        if start in visited:
            continue
        visited.add(start)
        stack = [start]
        members: list[int] = []
        while stack:
            current = stack.pop()
            members.append(current)
            for neighbor in adjacency[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    stack.append(neighbor)
        batches.append(tuple(sorted(members)))

    # 2つ以上の範囲が干渉する組があれば、操作順の確認が必要
    needs_order_confirmation = any(len(batch) > 1 for batch in batches)
    return RegionBatchPlan(
        batches=tuple(batches),
        needs_order_confirmation=needs_order_confirmation,
    )


# {
#   責務: [find_opposing_intent_pairs: 同じ部位に逆向きの操作が同時に指定された組を列挙する。自動で決めず、確認の対象にする]
#   処理: [1: 全ての意図の組を添字の順に調べる, 2: 部位が同じで操作が互いに逆向きの組を集める, 3: 添字の組を返す]
#   引数: [intents: 構造化された編集意図の列]
#   戻り値: [tuple[tuple[int, int], ...]: 逆向きの組の添字（小さい方が先）]
#   補足: [修復（REPAIR）は逆向きの操作を持たないため対象外]
# }
def find_opposing_intent_pairs(
    intents: tuple[BodyRetouchIntent, ...],
) -> tuple[tuple[int, int], ...]:
    pairs: list[tuple[int, int]] = []
    for first_index in range(len(intents)):
        for second_index in range(first_index + 1, len(intents)):
            first = intents[first_index]
            second = intents[second_index]
            opposite = _OPPOSITE_OPERATIONS.get(first.operation)
            if first.target == second.target and opposite == second.operation:
                pairs.append((first_index, second_index))
    return tuple(pairs)
