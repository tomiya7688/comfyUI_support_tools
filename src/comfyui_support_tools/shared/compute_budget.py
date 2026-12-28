"""生成系の探索予算（ComputeBudget）と使用量を表し、行動ごとに予算超過を判定する純粋ロジック。

モード別の既定予算（fast / standard / quality / overnight）を提供し、
候補生成・再生成・局所repair・backend切替・経過時間・費用が上限に達したかを判定する。
生成・評価・Backend操作は行わない。同じ入力からは必ず同じ結果を返す。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 受け付ける予算モード。低コストな順に並べる。
BUDGET_MODES = ("fast", "standard", "quality", "overnight")

# 次の上位モード。overnight の次は存在しない。
NEXT_BUDGET_MODE = {"fast": "standard", "standard": "quality", "quality": "overnight"}

# 生成を伴う行動が消費する上限の種類。候補数は全ての生成行動で別に消費する。
ACTION_COUNTERS = {
    "reroll": "retries",
    "parameter_adjust": "retries",
    "local_repair": "repairs",
    "switch_backend": "backend_switches",
}

# モード別の既定上限（candidates, retries, repairs, backend_switches）。
_MODE_PRESETS = {
    "fast": (1, 0, 0, 0),
    "standard": (4, 1, 1, 0),
    "quality": (8, 2, 3, 1),
    "overnight": (32, 8, 12, 3),
}


# {
#   責務: [_require_non_negative_int: 整数で0以上の値であることを検証する]
#   処理: [
#     1: boolを除く整数か確認する
#     2: 0以上か確認する
#   ]
#   引数: [
#     name: エラーメッセージに出す値の名前
#     value: 検証する値
#   ]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または負の場合]
# }
def _require_non_negative_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if value < 0:
        raise ValueError(f"{name} は0以上で指定してください")


# {
#   責務: [_require_non_negative_finite: 有限で0以上の数値であることを検証する]
#   処理: [
#     1: boolを除く数値か確認する
#     2: 有限かつ0以上か確認する
#   ]
#   引数: [
#     name: エラーメッセージに出す値の名前
#     value: 検証する値
#   ]
#   戻り値: []
#   エラー: [ValueError: 数値でない、非有限、または負の場合]
# }
def _require_non_negative_finite(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} は0以上の有限な数値で指定してください")


# {
#   責務: [ComputeBudget: 1回の探索で許す上限（候補数・再生成・repair・backend切替・任意の時間と費用）を表す]
#   フィールド: [
#     mode: 予算モード名（BUDGET_MODES のいずれか）
#     max_candidates: 生成してよい候補数の上限
#     max_retries: 再生成（reroll / parameter_adjust）の上限
#     max_repairs: 局所repairの上限
#     max_backend_switches: backend切替の上限
#     max_wall_time_seconds: 経過時間の上限（None は無制限）
#     max_cost: 費用の上限（None は無制限）
#   ]
#   処理: [1: 生成直後に mode と各上限の型・範囲を検証する]
#   エラー: [ValueError: mode が未知、上限が整数でない・負、時間・費用が不正な場合]
# }
@dataclass(frozen=True)
class ComputeBudget:
    mode: str
    max_candidates: int
    max_retries: int
    max_repairs: int
    max_backend_switches: int
    max_wall_time_seconds: float | None = None
    max_cost: float | None = None

    # {
    #   責務: [__post_init__: 予算の値が仕様の範囲内か検証する]
    #   処理: [
    #     1: modeがBUDGET_MODESに含まれるか確認する
    #     2: 件数の上限が0以上の整数か確認する
    #     3: 時間・費用の上限が指定されていれば0以上の有限な数値か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.mode not in BUDGET_MODES:
            raise ValueError(f"未対応の予算モードです: {self.mode!r}")
        for name in ("max_candidates", "max_retries", "max_repairs", "max_backend_switches"):
            _require_non_negative_int(name, getattr(self, name))
        for name in ("max_wall_time_seconds", "max_cost"):
            value = getattr(self, name)
            if value is not None:
                _require_non_negative_finite(name, value)


# {
#   責務: [BudgetUsage: ここまでに消費した候補数・再生成・repair・backend切替・時間・費用を表す]
#   フィールド: [
#     candidates_used: 生成済みの候補数
#     retries_used: 使った再生成の回数
#     repairs_used: 使った局所repairの回数
#     backend_switches_used: 使ったbackend切替の回数
#     elapsed_seconds: 経過時間（秒）
#     cost: 使った費用
#   ]
#   処理: [1: 生成直後に各使用量が0以上であることを検証する]
#   エラー: [ValueError: 件数が整数でない・負、時間・費用が不正な場合]
# }
@dataclass(frozen=True)
class BudgetUsage:
    candidates_used: int = 0
    retries_used: int = 0
    repairs_used: int = 0
    backend_switches_used: int = 0
    elapsed_seconds: float = 0.0
    cost: float = 0.0

    # {
    #   責務: [__post_init__: 使用量の値が0以上か検証する]
    #   処理: [
    #     1: 件数が0以上の整数か確認する
    #     2: 時間・費用が0以上の有限な数値か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        for name in ("candidates_used", "retries_used", "repairs_used", "backend_switches_used"):
            _require_non_negative_int(name, getattr(self, name))
        _require_non_negative_finite("elapsed_seconds", self.elapsed_seconds)
        _require_non_negative_finite("cost", self.cost)


# {
#   責務: [budget_for_mode: モード名から既定の探索予算を作る]
#   処理: [
#     1: modeがBUDGET_MODESに含まれるか確認する
#     2: モード別の既定上限（候補・再生成・repair・backend切替）を読む
#     3: 時間と費用は無制限（None）として ComputeBudget を作る
#   ]
#   引数: [
#     mode: 予算モード名（fast / standard / quality / overnight）
#   ]
#   戻り値: [ComputeBudget: モードの既定予算]
#   エラー: [ValueError: mode が未知の場合]
# }
def budget_for_mode(mode: str) -> ComputeBudget:
    if mode not in _MODE_PRESETS:
        raise ValueError(f"未対応の予算モードです: {mode!r}")
    candidates, retries, repairs, switches = _MODE_PRESETS[mode]
    return ComputeBudget(
        mode=mode,
        max_candidates=candidates,
        max_retries=retries,
        max_repairs=repairs,
        max_backend_switches=switches,
    )


# {
#   責務: [exhausted_limit: 予算の上限に達した項目名を返す。達していなければNone]
#   処理: [
#     1: 経過時間と費用が上限を超えていないか確認する
#     2: 行動が生成を伴う場合、候補数と行動専用の上限を確認する
#     3: 最初に達した項目名を返す。どれも達していなければNoneを返す
#   ]
#   引数: [
#     budget: 探索予算（ComputeBudget）
#     usage: ここまでの使用量（BudgetUsage）
#     action: 次に行う行動の名前。生成を伴わない行動や未指定はNone
#   ]
#   戻り値: [str | None: wall_time / cost / candidates / retries / repairs / backend_switches のいずれか、または None]
#   エラー: [ValueError: 引数の型が想定と異なる場合]
# }
def exhausted_limit(
    budget: ComputeBudget,
    usage: BudgetUsage,
    action: str | None = None,
) -> str | None:
    if not isinstance(budget, ComputeBudget) or not isinstance(usage, BudgetUsage):
        raise ValueError("budget と usage は ComputeBudget と BudgetUsage で指定してください")
    if (
        budget.max_wall_time_seconds is not None
        and usage.elapsed_seconds >= budget.max_wall_time_seconds
    ):
        return "wall_time"
    if budget.max_cost is not None and usage.cost >= budget.max_cost:
        return "cost"
    if action is None or action not in ACTION_COUNTERS:
        return None
    if usage.candidates_used >= budget.max_candidates:
        return "candidates"
    counter = ACTION_COUNTERS[action]
    if counter == "retries" and usage.retries_used >= budget.max_retries:
        return "retries"
    if counter == "repairs" and usage.repairs_used >= budget.max_repairs:
        return "repairs"
    if counter == "backend_switches" and usage.backend_switches_used >= budget.max_backend_switches:
        return "backend_switches"
    return None
