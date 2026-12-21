"""失敗候補の難しさ（hardness）信号と、その統合スコア。

各信号は 0 以上 1 以下の値で、未計測の信号は None とする。
統合スコアは計測済みの信号だけで重み付き平均を取り、外部I/Oは行わない。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from comfyui_support_tools.shared.hard_case._validation import require_unit_interval

# 信号ごとの重み。候補間の不一致（candidate_disagreement）は generator 間の食い違いを示すため重めにする。
SIGNAL_WEIGHTS: Mapping[str, float] = {
    "residual": 1.0,
    "low_confidence_area_ratio": 1.0,
    "candidate_disagreement": 1.5,
    "temporal_disagreement": 1.0,
    "artifact_score": 1.0,
}


# {
#   責務: [HardnessSignals: 1件の失敗記録に付く難しさ信号を保持する]
#   フィールド: [
#     residual: 再構成残差（0から1、未計測はNone）
#     low_confidence_area_ratio: 低confidence領域の割合（0から1）
#     candidate_disagreement: generator間の不一致（0から1）
#     temporal_disagreement: フレーム間の不一致（0から1）
#     artifact_score: アーティファクト推定値（0から1）
#   ]
# }
@dataclass(frozen=True)
class HardnessSignals:
    residual: float | None = None
    low_confidence_area_ratio: float | None = None
    candidate_disagreement: float | None = None
    temporal_disagreement: float | None = None
    artifact_score: float | None = None

    # {
    #   責務: [__post_init__: 計測済みの各信号が0以上1以下か検証する]
    #   処理: [
    #     1: 未計測（None）以外の各信号を取り出す
    #     2: 0以上1以下の有限数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 信号が数値でない、または範囲外の場合]
    # }
    def __post_init__(self) -> None:
        for name in SIGNAL_WEIGHTS:
            value = getattr(self, name)
            if value is not None:
                require_unit_interval(name, value)

    # {
    #   責務: [to_dict: 信号をJSONへ書ける辞書へ変換する]
    #   処理: [
    #     1: 重み表に定義された信号名を順に取り出す
    #     2: 値（未計測はNone）を辞書へ入れる
    #   ]
    #   引数: []
    #   戻り値: [data: 信号名から値への辞書]
    # }
    def to_dict(self) -> dict[str, float | None]:
        return {name: getattr(self, name) for name in SIGNAL_WEIGHTS}

    # {
    #   責務: [from_dict: 辞書から難しさ信号を復元する]
    #   処理: [
    #     1: 重み表の信号名で値を取り出す（欠けた信号はNone）
    #     2: 検証付きのコンストラクタで生成する
    #   ]
    #   引数: [data: to_dict で作られた辞書]
    #   戻り値: [signals: 復元した信号]
    #   エラー: [ValueError: 値が範囲外の場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> HardnessSignals:
        return cls(**{name: data.get(name) for name in SIGNAL_WEIGHTS})


# {
#   責務: [compute_hardness: 計測済みの信号から統合した難しさスコアを求める]
#   処理: [
#     1: 計測済み（None以外）の信号と重みを集める
#     2: 重み付き平均を計算する
#     3: 計測済みの信号が無ければ None を返す
#   ]
#   引数: [signals: 難しさ信号]
#   戻り値: [score: 0以上1以下の統合スコア。計測が無ければNone]
# }
def compute_hardness(signals: HardnessSignals) -> float | None:
    weighted_total = 0.0
    weight_sum = 0.0
    for name, weight in SIGNAL_WEIGHTS.items():
        value = getattr(signals, name)
        if value is None:
            continue
        weighted_total += weight * value
        weight_sum += weight
    if weight_sum == 0.0:
        return None
    return weighted_total / weight_sum
