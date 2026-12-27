"""再学習・再ランキング向けの hard-case サンプル選択（純粋ロジック）。

全履歴を同じ重みで使わず、難しさ・generator間の不一致・高confidenceの誤り・希少素材を優先度に加える。
クラスタごとに優先度の高い順で交互に取り、特定の失敗だけで予算が埋まらないようにする。
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from comfyui_support_tools.shared.hard_case._validation import (
    require_int_at_least,
    require_unit_interval,
)
from comfyui_support_tools.shared.hard_case.clustering import cluster_signature
from comfyui_support_tools.shared.hard_case.failure_record import FailureRecord
from comfyui_support_tools.shared.hard_case.hardness import compute_hardness

# 高confidenceの失敗とみなす下限。
CONFIDENT_FAILURE_THRESHOLD = 0.8
# 希少素材とみなす件数割合の上限。
DEFAULT_RARE_SHARE = 0.1
DISAGREEMENT_WEIGHT = 0.5
CONFIDENT_FAILURE_BONUS = 1.0
RARE_MATERIAL_BONUS = 0.5


# {
#   責務: [find_rare_materials: 件数の割合が上限以下の希少な素材を求める]
#   処理: [
#     1: 素材ごとの件数を数える
#     2: 件数の割合が max_share 以下の素材を集める
#   ]
#   引数: [records: 失敗記録の列, max_share: 希少とみなす件数割合の上限]
#   戻り値: [materials: 希少素材の集合]
#   エラー: [ValueError: max_share が範囲外の場合]
# }
def find_rare_materials(
    records: Sequence[FailureRecord], max_share: float = DEFAULT_RARE_SHARE
) -> frozenset[str]:
    require_unit_interval("max_share", max_share)
    if not records:
        return frozenset()
    counts = Counter(r.material for r in records)
    total = len(records)
    return frozenset(m for m, count in counts.items() if count / total <= max_share)


# {
#   責務: [sample_priority: 1件の失敗記録の再学習優先度を求める]
#   処理: [
#     1: 統合難しさ（未計測は0）を基礎値にする
#     2: generator間の不一致があれば重みを掛けて加える
#     3: confidence が閾値以上の失敗なら高confidenceの誤り分を加える
#     4: 希少素材なら希少素材分を加える
#   ]
#   引数: [record: 失敗記録, rare_materials: 希少素材の集合]
#   戻り値: [priority: 0以上の優先度（大きいほど優先）]
# }
def sample_priority(record: FailureRecord, rare_materials: frozenset[str]) -> float:
    hardness = compute_hardness(record.signals)
    priority = 0.0 if hardness is None else hardness
    disagreement = record.signals.candidate_disagreement
    if disagreement is not None:
        priority += DISAGREEMENT_WEIGHT * disagreement
    if record.confidence >= CONFIDENT_FAILURE_THRESHOLD:
        priority += CONFIDENT_FAILURE_BONUS
    if record.material in rare_materials:
        priority += RARE_MATERIAL_BONUS
    return priority


# {
#   責務: [select_training_samples: 予算内で多様性を保った再学習用の失敗記録を選ぶ]
#   処理: [
#     1: 予算が0以上の整数か確認する
#     2: 希少素材が未指定なら records から求める
#     3: 署名ごとに優先度の高い順（同点はID順）に並べる
#     4: クラスタの先頭同士を順に取り、各クラスタの次点へ進む（予算まで）
#   ]
#   引数: [records: 失敗記録の列, budget: 選ぶ最大件数, rare_materials: 希少素材（省略可）]
#   戻り値: [selected: 選ばれた失敗記録の列]
#   エラー: [ValueError: budget が負の場合]
# }
def select_training_samples(
    records: Sequence[FailureRecord],
    budget: int,
    rare_materials: frozenset[str] | None = None,
) -> tuple[FailureRecord, ...]:
    require_int_at_least("budget", budget, 0)
    if rare_materials is None:
        rare_materials = find_rare_materials(records)

    groups: dict[tuple[str, ...], list[FailureRecord]] = {}
    for record in records:
        groups.setdefault(cluster_signature(record), []).append(record)

    ranked_groups: list[list[FailureRecord]] = []
    for members in groups.values():
        ranked = sorted(
            members,
            key=lambda r: (-sample_priority(r, rare_materials), r.record_id),
        )
        ranked_groups.append(ranked)
    ranked_groups.sort(
        key=lambda g: (-sample_priority(g[0], rare_materials), cluster_signature(g[0]))
    )

    selected: list[FailureRecord] = []
    depth = 0
    while len(selected) < budget and any(depth < len(g) for g in ranked_groups):
        for group in ranked_groups:
            if depth < len(group) and len(selected) < budget:
                selected.append(group[depth])
        depth += 1
    return tuple(selected)
