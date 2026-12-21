"""複数LoRAの合成の干渉解析（合計重み・影響の合計・組み合わせごとの干渉の警告）。

LoRAファイルの読み込み・マージ・推論を行わず、外部から与えられた重みと影響の大きさだけから
警告を決定的に算出する純粋ロジック。同じ入力には必ず同じ結果を返す。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

# 入力の許容範囲。適用強度は絶対値 MAX_ABS_WEIGHT 以下、影響の大きさは 0 以上 1 以下とする。
MAX_ABS_WEIGHT = 2.0
MIN_INFLUENCE = 0.0
MAX_INFLUENCE = 1.0

# 既定の警告しきい値。呼び出し側が引数で上書きできる。
DEFAULT_TOTAL_WEIGHT_LIMIT = 2.0
DEFAULT_TOTAL_LOAD_LIMIT = 1.5
DEFAULT_INTERFERENCE_THRESHOLD = 0.5

# 警告コード。
WARNING_TOTAL_WEIGHT_EXCEEDED = "total_weight_exceeded"
WARNING_TOTAL_LOAD_EXCEEDED = "total_load_exceeded"
WARNING_PAIR_INTERFERENCE = "pair_interference"


# {
#   責務: [LoraEntry: 合成対象の1つのLoRAの名前・適用強度・影響の大きさを保持し、範囲を検証する]
#   フィールド: [
#     name: LoRAの識別名（空でない文字列、同じ合成内で一意）
#     weight: 適用強度（-MAX_ABS_WEIGHT以上MAX_ABS_WEIGHT以下の有限値）
#     influence: 外部から与える影響の大きさ（MIN_INFLUENCE以上MAX_INFLUENCE以下の有限値）
#   ]
#   処理: [
#     1: nameが空でない文字列か検証する
#     2: weightが有限の数値で許容範囲内か検証する
#     3: influenceが有限の数値で許容範囲内か検証する
#   ]
#   エラー: [ValueError: 型が不正、非有限、または範囲外の場合]
# }
@dataclass(frozen=True)
class LoraEntry:
    name: str
    weight: float
    influence: float

    # {
    #   責務: [__post_init__: 生成直後に入力値の型と範囲を検証する]
    #   処理: [
    #     1: nameが空でない文字列か検証する
    #     2: weightを数値・有限・範囲内で検証する
    #     3: influenceを数値・有限・範囲内で検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの入力が不正な場合]
    # }
    def __post_init__(self) -> None:
        # 名前は空でない文字列のみ許可する
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name は空でない文字列で指定してください")
        # 適用強度は bool を除く有限の数値で、絶対値が上限以下であること
        if isinstance(self.weight, bool) or not isinstance(self.weight, (int, float)):
            raise ValueError(f"{self.name}: weight は数値で指定してください")
        if not math.isfinite(self.weight):
            raise ValueError(f"{self.name}: weight は有限の数値で指定してください")
        if abs(self.weight) > MAX_ABS_WEIGHT:
            raise ValueError(
                f"{self.name}: weight の絶対値は {MAX_ABS_WEIGHT} 以下で指定してください"
            )
        # 影響の大きさは bool を除く有限の数値で、0 以上 1 以下であること
        if isinstance(self.influence, bool) or not isinstance(self.influence, (int, float)):
            raise ValueError(f"{self.name}: influence は数値で指定してください")
        if not math.isfinite(self.influence):
            raise ValueError(f"{self.name}: influence は有限の数値で指定してください")
        if not MIN_INFLUENCE <= self.influence <= MAX_INFLUENCE:
            raise ValueError(
                f"{self.name}: influence は {MIN_INFLUENCE} 以上 {MAX_INFLUENCE} 以下で指定してください"
            )


# {
#   責務: [CompositionWarning: 1件の干渉・上限超過の警告を表す]
#   フィールド: [
#     code: 警告コード（total_weight_exceeded / total_load_exceeded / pair_interference）
#     names: 警告の対象となるLoRA名の列（全体の警告は空）
#     value: 算出された値
#     limit: 比較に使ったしきい値
#   ]
#   処理: []
# }
@dataclass(frozen=True)
class CompositionWarning:
    code: str
    names: tuple[str, ...]
    value: float
    limit: float


# {
#   責務: [LoraCompositionReport: 干渉解析の結果（合計値と警告の列）を表す]
#   フィールド: [
#     total_abs_weight: 全LoRAの適用強度の絶対値の合計
#     total_load: 全LoRAの |weight| * influence の合計
#     warnings: 検出された警告（入力順に決まる決定的な順序）
#   ]
#   処理: []
#   補足: [警告が空でも、合成の品質を保証するものではなく、この判定基準で問題が無いことを示すだけ]
# }
@dataclass(frozen=True)
class LoraCompositionReport:
    total_abs_weight: float
    total_load: float
    warnings: tuple[CompositionWarning, ...] = field(default_factory=tuple)

    # {
    #   責務: [has_warnings: 警告が1件以上あるかを返す]
    #   処理: [1: warningsが空でないかを判定して返す]
    #   引数: []
    #   戻り値: [警告が1件以上あればtrue]
    # }
    @property
    def has_warnings(self) -> bool:
        return len(self.warnings) > 0


# {
#   責務: [_check_positive_limit: 警告しきい値が有限で0より大きいことを検証する]
#   処理: [
#     1: 数値・有限・0より大きいかを判定する
#     2: 条件を満たさなければ ValueError を送出する
#   ]
#   引数: [
#     label: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: []
#   エラー: [ValueError: 数値でない、非有限、または0以下の場合]
# }
def _check_positive_limit(label: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} は数値で指定してください")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} は 0 より大きい有限の数値で指定してください")


# {
#   責務: [assess_lora_composition: 複数LoRAの重みと影響から上限超過と干渉の警告を決定的に算出する]
#   処理: [
#     1: しきい値が有限で正の数であることを検証する
#     2: 各入力がLoraEntryであることと、名前が一意であることを検証する
#     3: 適用強度の絶対値の合計と、|weight| * influence の合計を入力順に算出する
#     4: 合計重みが上限を超えたら警告を追加する
#     5: 合計の影響が上限を超えたら警告を追加する
#     6: 適用強度が0でない組み合わせごとに、影響の小さい方の値が閾値以上なら干渉の警告を追加する
#     7: 合計値と警告の列を返す
#   ]
#   引数: [
#     entries: 合成するLoRAの列（空の列も可）
#     total_weight_limit: 適用強度の絶対値の合計の上限
#     total_load_limit: 影響の合計の上限
#     interference_threshold: 組み合わせの干渉とみなす重なりの下限
#   ]
#   戻り値: [report: 合計値と警告の列を持つ LoraCompositionReport]
#   エラー: [ValueError: 入力が LoraEntry でない、名前が重複する、またはしきい値が不正な場合]
# }
def assess_lora_composition(
    entries: Sequence[LoraEntry],
    *,
    total_weight_limit: float = DEFAULT_TOTAL_WEIGHT_LIMIT,
    total_load_limit: float = DEFAULT_TOTAL_LOAD_LIMIT,
    interference_threshold: float = DEFAULT_INTERFERENCE_THRESHOLD,
) -> LoraCompositionReport:
    # しきい値を先に検証し、不正な値で判定しないようにする
    _check_positive_limit("total_weight_limit", total_weight_limit)
    _check_positive_limit("total_load_limit", total_load_limit)
    _check_positive_limit("interference_threshold", interference_threshold)

    items = list(entries)
    for item in items:
        if not isinstance(item, LoraEntry):
            raise ValueError("entries は LoraEntry の列で指定してください")
    names = [item.name for item in items]
    if len(set(names)) != len(names):
        raise ValueError("同じ合成内で LoRA 名が重複しています")

    # 入力順に合計を求める（順序を固定して結果を決定的にする）
    abs_weights = [abs(float(item.weight)) for item in items]
    loads = [abs_weights[index] * float(item.influence) for index, item in enumerate(items)]
    total_abs_weight = sum(abs_weights)
    total_load = sum(loads)

    warnings: list[CompositionWarning] = []
    # 合計重みの上限超過
    if total_abs_weight > total_weight_limit:
        warnings.append(
            CompositionWarning(
                code=WARNING_TOTAL_WEIGHT_EXCEEDED,
                names=tuple(names),
                value=total_abs_weight,
                limit=total_weight_limit,
            )
        )
    # 合計影響の上限超過
    if total_load > total_load_limit:
        warnings.append(
            CompositionWarning(
                code=WARNING_TOTAL_LOAD_EXCEEDED,
                names=tuple(names),
                value=total_load,
                limit=total_load_limit,
            )
        )
    # 適用強度が0でない組み合わせのうち、重なりが閾値以上のものを干渉とみなす
    for first in range(len(items)):
        for second in range(first + 1, len(items)):
            if abs_weights[first] == 0.0 or abs_weights[second] == 0.0:
                continue
            overlap = min(loads[first], loads[second])
            if overlap >= interference_threshold:
                warnings.append(
                    CompositionWarning(
                        code=WARNING_PAIR_INTERFERENCE,
                        names=(names[first], names[second]),
                        value=overlap,
                        limit=interference_threshold,
                    )
                )

    return LoraCompositionReport(
        total_abs_weight=total_abs_weight,
        total_load=total_load,
        warnings=tuple(warnings),
    )
