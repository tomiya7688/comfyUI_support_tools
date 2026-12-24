"""失敗記録の複数軸クラスタリングと代表例の選出（純粋ロジック）。

署名は（メディア種別・素材・失敗タグ全体）の組で、1ラベルへ潰さない。
同じ署名の記録を1クラスタにまとめ、難しさが最も高い記録を代表例にする。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.hard_case.failure_record import FailureRecord
from comfyui_support_tools.shared.hard_case.hardness import compute_hardness

# 失敗タグが空の記録を表す署名要素。
UNTAGGED = "untagged"


# {
#   責務: [FailureCluster: 同じ署名を持つ失敗記録の集まりと代表例を保持する]
#   フィールド: [
#     signature: 署名（メディア種別・素材・失敗タグの順）
#     record_ids: クラスタに属する記録IDの並び
#     representative_id: 難しさが最も高い代表記録のID
#     mean_hardness: 計測済みの難しさの平均（計測が無ければNone）
#   ]
# }
@dataclass(frozen=True)
class FailureCluster:
    signature: tuple[str, ...]
    record_ids: tuple[str, ...]
    representative_id: str
    mean_hardness: float | None


# {
#   責務: [cluster_signature: 失敗記録の複数軸の署名を求める]
#   処理: [
#     1: 失敗タグが空なら untagged を補う
#     2: メディア種別・素材・タグの順に並べる
#   ]
#   引数: [record: 失敗記録]
#   戻り値: [signature: 比較可能な署名タプル]
# }
def cluster_signature(record: FailureRecord) -> tuple[str, ...]:
    tags = record.failure_tags or (UNTAGGED,)
    return (record.media_kind, record.material, *tags)


# {
#   責務: [build_failure_clusters: 失敗記録を署名ごとにまとめ、代表例を選ぶ]
#   処理: [
#     1: 記録IDの重複を検出する
#     2: 署名ごとに記録を振り分ける
#     3: 難しさの高い順（同点はID順）で代表例を選ぶ
#     4: クラスタを件数の多い順（同数は署名順）に並べる
#   ]
#   引数: [records: 失敗記録の列]
#   戻り値: [clusters: 並べ替え済みのクラスタ列]
#   エラー: [ValueError: 記録IDが重複している場合]
# }
def build_failure_clusters(records: Sequence[FailureRecord]) -> tuple[FailureCluster, ...]:
    seen_ids: set[str] = set()
    groups: dict[tuple[str, ...], list[FailureRecord]] = {}
    for record in records:
        if record.record_id in seen_ids:
            raise ValueError(f"record_id が重複しています: {record.record_id!r}")
        seen_ids.add(record.record_id)
        groups.setdefault(cluster_signature(record), []).append(record)

    clusters: list[FailureCluster] = []
    for signature, members in groups.items():
        ranked = sorted(members, key=lambda r: (-_hardness_or_zero(r), r.record_id))
        hardness_values = [
            value for value in (compute_hardness(r.signals) for r in members) if value is not None
        ]
        mean_hardness = sum(hardness_values) / len(hardness_values) if hardness_values else None
        clusters.append(
            FailureCluster(
                signature=signature,
                record_ids=tuple(sorted(r.record_id for r in members)),
                representative_id=ranked[0].record_id,
                mean_hardness=mean_hardness,
            )
        )
    clusters.sort(key=lambda c: (-len(c.record_ids), c.signature))
    return tuple(clusters)


# {
#   責務: [_hardness_or_zero: 難しさを順位付け用の数値として取り出す]
#   処理: [
#     1: 統合スコアを求める
#     2: 未計測（None）は 0.0 として扱う
#   ]
#   引数: [record: 失敗記録]
#   戻り値: [value: 順位付け用の難しさ]
# }
def _hardness_or_zero(record: FailureRecord) -> float:
    value = compute_hardness(record.signals)
    return 0.0 if value is None else value
