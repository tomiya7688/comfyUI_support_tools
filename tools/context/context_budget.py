from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# Context Optimizer の context 予算と縮約計画の純粋ロジック（Issue #43 段階1）。
# ファイル走査・外部ツール起動・I/O は行わない。入力を受けて結果を返すだけにする。
# 縮約の方針: 必須候補は必ず残す。任意候補は優先度の高い順に、予算に収まる限り残す。


# {
#   責務: [ContextItem: 初期contextへ入れる候補1件の識別子・見積もりサイズ・優先度・必須指定を保持する]
#   フィールド: [key: 一意な識別子（空でない文字列）, units: 見積もりサイズ（0以上の整数）, priority: 大きいほど優先する整数, required: 予算超過があっても必ず残すか]
# }
@dataclass(frozen=True)
class ContextItem:
    key: str
    units: int
    priority: int = 0
    required: bool = False


# {
#   責務: [ContextBudget: 初期contextの件数上限と見積もりサイズ合計の上限を保持する]
#   フィールド: [max_items: 残す候補の最大件数（1以上）, max_units: 残す候補の見積もりサイズ合計の上限（1以上）]
# }
@dataclass(frozen=True)
class ContextBudget:
    max_items: int
    max_units: int


# {
#   責務: [ReductionPlan: 縮約の結果（残す候補・落とす候補・必須候補だけの予算超過）を保持する]
#   フィールド: [keep: 残す候補のkey（入力順）, drop: 落とす候補のkey（入力順）, kept_units: 残す候補の見積もりサイズ合計, over_budget: 必須候補だけで予算を超えるか]
# }
@dataclass(frozen=True)
class ReductionPlan:
    keep: tuple[str, ...]
    drop: tuple[str, ...]
    kept_units: int
    over_budget: bool


# {
#   責務: [_is_plain_int: 真偽値を除いた整数かを判定する]
#   処理: [1: int型か確認する, 2: bool を除外する]
#   引数: [value: 判定する値]
#   戻り値: [result: 整数（bool以外）ならTrue]
# }
def _is_plain_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# {
#   責務: [validate_budget: 予算の件数上限と見積もりサイズ上限が1以上の整数か検証する]
#   処理: [1: max_items を検証する, 2: max_units を検証する]
#   引数: [budget: 検証する ContextBudget]
#   戻り値: [None: 検証が通った場合]
#   エラー: [ValueError: どちらかが1未満または整数でない]
#   副作用: [なし]
# }
def validate_budget(budget: ContextBudget) -> None:
    # 件数上限を確認する
    if not _is_plain_int(budget.max_items) or budget.max_items < 1:
        raise ValueError(f"max_items は1以上の整数で指定してください: {budget.max_items!r}")
    # 見積もりサイズ上限を確認する
    if not _is_plain_int(budget.max_units) or budget.max_units < 1:
        raise ValueError(f"max_units は1以上の整数で指定してください: {budget.max_units!r}")


# {
#   責務: [validate_items: 候補一覧の識別子・見積もりサイズ・優先度・必須指定が妥当か検証する]
#   処理: [1: key が空でない一意な文字列か確認する, 2: units が0以上の整数か確認する, 3: priority が整数か確認する, 4: required が真偽値か確認する]
#   引数: [items: 検証する候補の列]
#   戻り値: [None: 検証が通った場合]
#   エラー: [ValueError: 不正な値、または key の重複]
#   副作用: [なし]
# }
def validate_items(items: Sequence[ContextItem]) -> None:
    seen: set[str] = set()
    for item in items:
        # 識別子の形式と重複を確認する
        if not isinstance(item.key, str) or not item.key.strip():
            raise ValueError(f"key は空でない文字列で指定してください: {item.key!r}")
        if item.key in seen:
            raise ValueError(f"key が重複しています: {item.key!r}")
        seen.add(item.key)
        # 見積もりサイズと優先度を確認する
        if not _is_plain_int(item.units) or item.units < 0:
            raise ValueError(f"units は0以上の整数で指定してください: {item.key!r}")
        if not _is_plain_int(item.priority):
            raise ValueError(f"priority は整数で指定してください: {item.key!r}")
        # 必須指定を確認する
        if not isinstance(item.required, bool):
            raise ValueError(f"required は true/false で指定してください: {item.key!r}")


# {
#   責務: [plan_reduction: 候補一覧を予算に収める縮約計画（残す・落とす・超過有無）を作る]
#   処理: [1: 予算と候補を検証する, 2: 必須候補を全て残し件数と見積もりサイズを集計する, 3: 任意候補を優先度の高い順（同点は入力順）に並べる, 4: 予算に収まる任意候補を残し収まらないものは落とす, 5: 残す・落とすを入力順のkeyにまとめる, 6: 必須候補だけで予算を超えるかを判定する]
#   引数: [items: 候補の列（入力順が同点時の順序になる）, budget: 件数上限と見積もりサイズ上限]
#   戻り値: [plan: ReductionPlan（keep・drop は入力順、kept_units は残す候補の合計）]
#   エラー: [ValueError: 予算または候補の値が不正]
#   副作用: [なし（入力を変更しない）]
# }
def plan_reduction(items: Sequence[ContextItem], budget: ContextBudget) -> ReductionPlan:
    validate_budget(budget)
    validate_items(items)

    # 必須候補は必ず残す
    selected: set[int] = {index for index, item in enumerate(items) if item.required}
    count = len(selected)
    units = sum(items[index].units for index in selected)
    required_over = count > budget.max_items or units > budget.max_units

    # 任意候補を優先度の高い順に並べる（同点は入力順）
    optional = sorted(
        (index for index, item in enumerate(items) if not item.required),
        key=lambda index: (-items[index].priority, index),
    )
    # 予算に収まる任意候補を残し、収まらないものは飛ばして次の候補を試す
    for index in optional:
        item = items[index]
        if count + 1 <= budget.max_items and units + item.units <= budget.max_units:
            selected.add(index)
            count += 1
            units += item.units

    keep = tuple(item.key for index, item in enumerate(items) if index in selected)
    drop = tuple(item.key for index, item in enumerate(items) if index not in selected)
    return ReductionPlan(keep=keep, drop=drop, kept_units=units, over_budget=required_over)
