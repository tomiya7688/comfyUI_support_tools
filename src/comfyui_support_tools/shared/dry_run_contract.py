from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


# {
#   責務: [PlannedAction: 1件の計画済み操作（対象・操作名・破壊的かどうか）を表す不変の値]
#   フィールド: [target: 操作対象の識別子（非空）, operation: 操作名（非空）, destructive: 破壊的操作かどうか]
#   処理: [生成時にtarget・operationが空でないことを検証する]
#   エラー: [ValueError: targetまたはoperationが空白のみ・空の場合]
# }
@dataclass(frozen=True)
class PlannedAction:
    target: str
    operation: str
    destructive: bool

    # {
    #   責務: [__post_init__: 生成直後にtargetとoperationが空でないことを検証する]
    #   処理: [targetが空白のみでない文字列か確認する, operationが空白のみでない文字列か確認する]
    #   引数: []
    #   戻り値: [None]
    #   エラー: [ValueError: targetまたはoperationが空の場合]
    # }
    def __post_init__(self) -> None:
        # 対象の識別子は必須。空白のみも空として扱う
        if not isinstance(self.target, str) or not self.target.strip():
            raise ValueError("targetは空でない文字列で指定してください")
        # 操作名は必須。空白のみも空として扱う
        if not isinstance(self.operation, str) or not self.operation.strip():
            raise ValueError("operationは空でない文字列で指定してください")


# {
#   責務: [ApplyPlan: 適用前に提示する計画全体（操作一覧・破壊的操作数・一括操作フラグ）を表す不変の値]
#   フィールド: [actions: 計画済み操作の不変タプル, destructive_count: 破壊的操作の件数, bulk: 件数が一括閾値以上かどうか]
#   処理: [build_apply_planが生成し、以後は変更しない]
# }
@dataclass(frozen=True)
class ApplyPlan:
    actions: tuple[PlannedAction, ...]
    destructive_count: int
    bulk: bool


# {
#   責務: [build_apply_plan: 計画済み操作の列から、適用前に提示するApplyPlanを作る（純粋関数）]
#   処理: [閾値が正の整数か検証する, 操作列をタプルへ固定する, 破壊的操作の件数を数える, 件数が閾値以上なら一括操作として印を付ける]
#   引数: [actions: PlannedActionの反復可能オブジェクト, bulk_threshold: 一括操作とみなす件数の下限（既定50）]
#   戻り値: [ApplyPlan: 操作一覧・破壊的操作数・一括操作フラグを持つ不変の計画]
#   エラー: [ValueError: bulk_thresholdが1未満、またはactionsの要素がPlannedActionでない場合]
#   補足: [入力の反復可能オブジェクトは消費するが、外部状態は変更しない]
# }
def build_apply_plan(
    actions: Iterable[PlannedAction],
    bulk_threshold: int = 50,
) -> ApplyPlan:
    # 閾値は1以上の整数のみ許可する（0以下だと全計画が一括扱いになるため）
    if (
        not isinstance(bulk_threshold, int)
        or isinstance(bulk_threshold, bool)
        or bulk_threshold < 1
    ):
        raise ValueError("bulk_thresholdは1以上の整数で指定してください")

    # 操作列を一度だけ読み、不変のタプルへ固定する
    action_tuple = tuple(actions)
    for action in action_tuple:
        if not isinstance(action, PlannedAction):
            raise ValueError("actionsの要素はPlannedActionで指定してください")

    # 破壊的操作の件数を数える
    destructive_count = sum(1 for action in action_tuple if action.destructive)
    # 件数が閾値以上なら一括操作として扱う
    bulk = len(action_tuple) >= bulk_threshold
    return ApplyPlan(
        actions=action_tuple,
        destructive_count=destructive_count,
        bulk=bulk,
    )


# {
#   責務: [require_confirmation: 破壊的操作または一括操作を含む計画に、利用者の確認が無ければ適用を拒否する]
#   処理: [破壊的操作も一括操作も無ければ何もせず戻る, 確認が必要な計画で確認済みでなければPermissionErrorを送出する]
#   引数: [plan: build_apply_planの結果, confirmed: 利用者が適用を確認済みならTrue]
#   戻り値: [None]
#   エラー: [PermissionError: 破壊的操作を含む、または一括操作となる計画で confirmed が False の場合]
#   補足: [判定のみを行い、計画や外部状態は変更しない]
# }
def require_confirmation(plan: ApplyPlan, confirmed: bool) -> None:
    # 確認が必要な計画（破壊的操作あり、または一括操作）かどうかを判定する
    needs_confirmation = plan.destructive_count > 0 or plan.bulk
    # 確認が必要なのに確認されていなければ拒否する
    if needs_confirmation and not confirmed:
        raise PermissionError("破壊的操作または一括操作の適用には確認が必要です")
    return None
