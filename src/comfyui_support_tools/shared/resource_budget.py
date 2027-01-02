from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# {
#   責務: [
#     AdmissionDecision: 次のジョブを実行・待機・拒否のどれにするかの判定結果を表す列挙
#   ]
#   フィールド: [
#     RUN: 今すぐ実行してよい（予算内に収まる）
#     WAIT: 現在の使用量が空くまで待機する（総予算には収まる）
#     REJECT: 総予算を超えるため、待機しても実行できない
#   ]
#   補足: [
#     REJECT は一時的な混雑では発生させず、ジョブ要求そのものが総予算を超える場合だけ使う
#   ]
# }
class AdmissionDecision(Enum):
    RUN = "run"
    WAIT = "wait"
    REJECT = "reject"


# {
#   責務: [
#     _require_non_negative_int: 整数引数が0以上の通常の整数であることを検証する
#   ]
#   処理: [
#     1: 値が bool ではない int であることを確認する（bool は整数として扱わない）
#     2: 0未満でないことを確認する
#     3: 条件を満たさない場合は ValueError を送出する
#   ]
#   引数: [
#     name: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: [
#     None: 検証に成功した場合（値は変更しない）
#   ]
#   エラー: [
#     ValueError: 値が整数でない、bool、または0未満の場合
#   ]
# }
def _require_non_negative_int(name: str, value: object) -> None:
    # 資源量は整数で数えるため、bool や小数は拒否する
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}は整数で指定してください")
    if value < 0:
        raise ValueError(f"{name}は0以上で指定してください")


# {
#   責務: [
#     ResourceAmount: CPU・GPU・VRAM・RAMのある時点の使用量、または1ジョブの要求量を表す不変値
#   ]
#   フィールド: [
#     cpu_slots: CPU並列枠の数（0以上の整数）
#     gpu_slots: GPU並列枠の数（0以上の整数）
#     vram_mb: VRAMの量（MB、0以上の整数）
#     ram_mb: RAMの量（MB、0以上の整数）
#   ]
#   処理: [
#     1: 生成時に各フィールドが0以上の整数であることを検証する
#     2: 生成後は値を変更できないようにする（frozen）
#     3: 加算で使用量と要求量を合算した新しい値を返す
#   ]
#   エラー: [
#     ValueError: フィールドの型が不正、または0未満の場合
#   ]
# }
@dataclass(frozen=True)
class ResourceAmount:
    cpu_slots: int = 0
    gpu_slots: int = 0
    vram_mb: int = 0
    ram_mb: int = 0

    # {
    #   責務: [
    #     __post_init__: 生成直後の資源量の全フィールドを検証する
    #   ]
    #   処理: [
    #     1: 各フィールドを0以上の整数として検証する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: 検証に成功した場合
    #   ]
    #   エラー: [
    #     ValueError: いずれかのフィールドが不正な場合
    #   ]
    # }
    def __post_init__(self) -> None:
        # 不正な量を判定に渡さないため、生成時に全フィールドを検証する
        _require_non_negative_int("cpu_slots", self.cpu_slots)
        _require_non_negative_int("gpu_slots", self.gpu_slots)
        _require_non_negative_int("vram_mb", self.vram_mb)
        _require_non_negative_int("ram_mb", self.ram_mb)

    # {
    #   責務: [
    #     __add__: 2つの資源量を各項目ごとに合算した新しい資源量を返す
    #   ]
    #   処理: [
    #     1: 同じ項目同士を足し合わせる
    #     2: 結果を新しい ResourceAmount として返す（元の値は変更しない）
    #   ]
    #   引数: [
    #     other: 加算する資源量
    #   ]
    #   戻り値: [
    #     ResourceAmount: 合算後の資源量
    #   ]
    # }
    def __add__(self, other: ResourceAmount) -> ResourceAmount:
        return ResourceAmount(
            cpu_slots=self.cpu_slots + other.cpu_slots,
            gpu_slots=self.gpu_slots + other.gpu_slots,
            vram_mb=self.vram_mb + other.vram_mb,
            ram_mb=self.ram_mb + other.ram_mb,
        )


# {
#   責務: [
#     ResourceBudget: CPU・GPU・VRAM・RAMの上限（予算）を表す不変値
#   ]
#   フィールド: [
#     cpu_slots: CPU並列枠の上限（0以上の整数）
#     gpu_slots: GPU並列枠の上限（0以上の整数、GPU段階は通常1）
#     vram_budget_mb: VRAMの上限（MB）。None は上限なし
#     ram_budget_mb: RAMの上限（MB）。None は上限なし
#   ]
#   処理: [
#     1: 生成時に各上限が0以上の整数（VRAM・RAMは None を除く）であることを検証する
#     2: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     ValueError: 上限の型が不正、または0未満の場合
#   ]
# }
@dataclass(frozen=True)
class ResourceBudget:
    cpu_slots: int
    gpu_slots: int
    vram_budget_mb: int | None = None
    ram_budget_mb: int | None = None

    # {
    #   責務: [
    #     __post_init__: 生成直後の予算の全フィールドを検証する
    #   ]
    #   処理: [
    #     1: cpu_slots と gpu_slots を0以上の整数として検証する
    #     2: vram_budget_mb と ram_budget_mb は None の場合を除き0以上の整数として検証する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: 検証に成功した場合
    #   ]
    #   エラー: [
    #     ValueError: いずれかの上限が不正な場合
    #   ]
    # }
    def __post_init__(self) -> None:
        # 不正な上限で判定を行わないため、生成時に全フィールドを検証する
        _require_non_negative_int("cpu_slots", self.cpu_slots)
        _require_non_negative_int("gpu_slots", self.gpu_slots)
        if self.vram_budget_mb is not None:
            _require_non_negative_int("vram_budget_mb", self.vram_budget_mb)
        if self.ram_budget_mb is not None:
            _require_non_negative_int("ram_budget_mb", self.ram_budget_mb)


# {
#   責務: [
#     AdmissionResult: 判定結果（実行・待機・拒否）と、超過した資源の名前を表す不変値
#   ]
#   フィールド: [
#     decision: 判定結果（AdmissionDecision）
#     exceeded_resources: 超過した資源名のタプル（"CPU" "GPU" "VRAM" "RAM" のいずれか、超過なしは空）
#   ]
#   処理: [
#     1: 生成後は値を変更できないようにする（frozen）
#   ]
#   補足: [
#     exceeded_resources は判定理由をログに出すための情報であり、判定そのものには使わない
#   ]
# }
@dataclass(frozen=True)
class AdmissionResult:
    decision: AdmissionDecision
    exceeded_resources: tuple[str, ...] = ()


# {
#   責務: [
#     _exceeded_resources: 資源ごとの上限と量を比べ、上限を超えた資源名を列挙する
#   ]
#   処理: [
#     1: CPU・GPU・VRAM・RAMの（上限, 量）の組を順に取り出す
#     2: 上限が None でなく、量が上限を超える資源名を順序を保って集める
#   ]
#   引数: [
#     budget: 上限を持つ ResourceBudget
#     amount: 比べる資源量（ResourceAmount）
#   ]
#   戻り値: [
#     tuple[str, ...]: 超過した資源名のタプル（超過なしは空のタプル）
#   ]
# }
def _exceeded_resources(budget: ResourceBudget, amount: ResourceAmount) -> tuple[str, ...]:
    pairs = (
        ("CPU", budget.cpu_slots, amount.cpu_slots),
        ("GPU", budget.gpu_slots, amount.gpu_slots),
        ("VRAM", budget.vram_budget_mb, amount.vram_mb),
        ("RAM", budget.ram_budget_mb, amount.ram_mb),
    )
    return tuple(name for name, limit, value in pairs if limit is not None and value > limit)


# {
#   責務: [
#     decide_admission: 次のジョブを資源予算に照らして実行・待機・拒否のどれにするか決める純粋関数
#   ]
#   処理: [
#     1: 引数の型を検証する（予算・使用量・要求量は各クラスのインスタンスであること）
#     2: 要求量だけで総予算を超える資源があれば、待っても実行できないため REJECT にする
#     3: 現在の使用量に要求量を足すと超える資源があれば、空くまで待つため WAIT にする
#     4: どちらでもなければ RUN にする
#     5: 超過した資源名を結果に含める（判定には影響しない）
#   ]
#   引数: [
#     budget: 資源予算（ResourceBudget、上限は global / application / run の解決後の値）
#     usage: 現在の使用量（ResourceAmount、実行中ジョブの合計）
#     demand: 次のジョブの要求量（ResourceAmount）
#   ]
#   戻り値: [
#     AdmissionResult: 判定結果と超過した資源名
#   ]
#   副作用: [
#     なし（引数を変更せず、同じ入力には常に同じ結果を返す）
#   ]
#   エラー: [
#     ValueError: 引数の型が不正な場合
#   ]
# }
def decide_admission(
    budget: ResourceBudget,
    usage: ResourceAmount,
    demand: ResourceAmount,
) -> AdmissionResult:
    if not isinstance(budget, ResourceBudget):
        raise ValueError("budgetはResourceBudgetで指定してください")
    if not isinstance(usage, ResourceAmount):
        raise ValueError("usageはResourceAmountで指定してください")
    if not isinstance(demand, ResourceAmount):
        raise ValueError("demandはResourceAmountで指定してください")

    # 要求量そのものが総予算を超えるなら、どれだけ待っても実行できない
    over_total = _exceeded_resources(budget, demand)
    if over_total:
        return AdmissionResult(AdmissionDecision.REJECT, over_total)

    # 現在の使用量に足すと超えるなら、実行中のジョブが終われば実行できるため待機する
    over_now = _exceeded_resources(budget, usage + demand)
    if over_now:
        return AdmissionResult(AdmissionDecision.WAIT, over_now)

    return AdmissionResult(AdmissionDecision.RUN)
