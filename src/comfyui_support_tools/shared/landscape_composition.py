"""風景の構図候補（地平線位置・主題の配置比率）を決定的に作り、ルールで採点する純粋ロジック。

画像生成・外部モデル・GUIは使わない。入力は候補数だけで、同じ入力からは必ず同じ結果を返す。
地平線は画面の上端を0、下端を1とした比率で表し、中央（0.5）に近いほど減点する。
主題の配置は画面内の比率 (x, y) で表し、三分割線のどれかに近いほど高く採点する。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import product

# 地平線の候補位置（画面上端を0、下端を1とした比率）。
HORIZON_RATIOS = (1 / 3, 2 / 3, 0.25, 0.75, 0.4, 0.6, 0.5)

# 主題の候補位置（画面内の (x, y) 比率）。三分割線の交点と中央を含む。
SUBJECT_POSITIONS = (
    (1 / 3, 1 / 3),
    (2 / 3, 1 / 3),
    (1 / 3, 2 / 3),
    (2 / 3, 2 / 3),
    (0.5, 0.5),
    (0.2, 0.5),
    (0.8, 0.5),
)

# 三分割線の位置（画面の比率）。
THIRD_LINES = (1 / 3, 2 / 3)

# 地平線がこの値以上に中央（0.5）から離れていれば、地平線の採点を満点にする。
HORIZON_FULL_SCORE_DISTANCE = 0.25

# 主題が三分割線からこの値以上離れていれば、主題の採点を0にする。
SUBJECT_ZERO_SCORE_DISTANCE = 1 / 6

# 総合点の重み（地平線、主題）。
SCORE_WEIGHTS = (0.5, 0.5)


# {
#   責務: [CompositionCandidate: 1つの構図候補（地平線位置・主題の配置比率）を表す]
#   フィールド: [
#     candidate_id: 候補を識別する空でない文字列
#     horizon_ratio: 地平線の位置（上端0から下端1までの比率）
#     subject_x: 主題の横位置の比率（左端0から右端1まで）
#     subject_y: 主題の縦位置の比率（上端0から下端1まで）
#   ]
#   処理: [1: 生成直後に各フィールドが空でない文字列・0から1の有限数であるか検証する]
#   エラー: [ValueError: candidate_idが空、いずれかの比率が0から1の有限数でない場合]
# }
@dataclass(frozen=True)
class CompositionCandidate:
    candidate_id: str
    horizon_ratio: float
    subject_x: float
    subject_y: float

    # {
    #   責務: [__post_init__: 構図候補の値を検証する]
    #   処理: [
    #     1: candidate_idが空でない文字列か確認する
    #     2: horizon_ratio・subject_x・subject_yがbool以外の0から1の有限数か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise ValueError("candidate_id は空でない文字列で指定してください")
        for name in ("horizon_ratio", "subject_x", "subject_y"):
            _validate_ratio(name, getattr(self, name))


# {
#   責務: [CompositionScore: 1つの構図候補の採点結果（項目別点・総合点）を表す]
#   フィールド: [
#     candidate_id: 採点した候補のID
#     horizon_score: 地平線の点（中央に近いほど0、中央から離れるほど1）
#     subject_score: 主題の点（三分割線に近いほど1、遠いほど0）
#     total_score: SCORE_WEIGHTSで重み付けした総合点（0から1）
#   ]
# }
@dataclass(frozen=True)
class CompositionScore:
    candidate_id: str
    horizon_score: float
    subject_score: float
    total_score: float


# {
#   責務: [_validate_ratio: 比率引数が0から1の有限な数値かを確認する]
#   処理: [
#     1: boolでなく数値であることを確認する
#     2: 有限な値であることを確認する
#     3: 0以上1以下の範囲であることを確認する
#   ]
#   引数: [
#     name: エラー表示に使う引数名
#     value: 検証する値
#   ]
#   戻り値: []
#   エラー: [ValueError: 値が数値でない、有限でない、または範囲外の場合]
# }
def _validate_ratio(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} は0以上1以下で指定してください")


# {
#   責務: [build_composition_candidates: 固定の候補表から、指定数の構図候補を決定的に作る]
#   処理: [
#     1: countがbool以外の1以上の整数か検証する
#     2: 地平線候補と主題候補の全組み合わせを固定順で並べる
#     3: 先頭からcount件を取り、candidate_idを連番で付ける
#   ]
#   引数: [
#     count: 作る構図候補の数（1以上、組み合わせ総数以下）
#   ]
#   戻り値: [tuple[CompositionCandidate, ...]: 固定順に並んだ構図候補。同じcountからは同じ結果を返す]
#   エラー: [ValueError: countが整数でない、1未満、または候補の総数を超える場合]
# }
def build_composition_candidates(count: int) -> tuple[CompositionCandidate, ...]:
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError("count は整数で指定してください")
    all_combinations = tuple(product(HORIZON_RATIOS, SUBJECT_POSITIONS))
    if not 1 <= count <= len(all_combinations):
        raise ValueError(f"count は1以上{len(all_combinations)}以下で指定してください")
    candidates: list[CompositionCandidate] = []
    for index, (horizon, (subject_x, subject_y)) in enumerate(all_combinations[:count]):
        candidates.append(
            CompositionCandidate(
                candidate_id=f"comp-{index:03d}",
                horizon_ratio=horizon,
                subject_x=subject_x,
                subject_y=subject_y,
            )
        )
    return tuple(candidates)


# {
#   責務: [score_composition: 1つの構図候補をルールに基づいて採点する]
#   処理: [
#     1: 地平線の中央からの距離を、満点距離で割って0から1に収めて地平線の点にする
#     2: 主題の横位置・縦位置それぞれについて最も近い三分割線との距離を求める
#     3: 2方向のうち近い方の距離を、0点距離で割って1から引き、主題の点にする
#     4: 地平線の点と主題の点をSCORE_WEIGHTSで重み付けして総合点にする
#   ]
#   引数: [
#     candidate: 採点する構図候補
#   ]
#   戻り値: [CompositionScore: 項目別の点と総合点（候補IDを含む）]
# }
def score_composition(candidate: CompositionCandidate) -> CompositionScore:
    horizon_distance = abs(candidate.horizon_ratio - 0.5)
    horizon_score = min(1.0, horizon_distance / HORIZON_FULL_SCORE_DISTANCE)

    distance_x = min(abs(candidate.subject_x - line) for line in THIRD_LINES)
    distance_y = min(abs(candidate.subject_y - line) for line in THIRD_LINES)
    nearest_distance = min(distance_x, distance_y)
    subject_score = max(0.0, 1.0 - nearest_distance / SUBJECT_ZERO_SCORE_DISTANCE)

    horizon_weight, subject_weight = SCORE_WEIGHTS
    total_score = horizon_weight * horizon_score + subject_weight * subject_score
    return CompositionScore(
        candidate_id=candidate.candidate_id,
        horizon_score=horizon_score,
        subject_score=subject_score,
        total_score=total_score,
    )


# {
#   責務: [rank_compositions: 構図候補を採点し、総合点の高い順に並べる]
#   処理: [
#     1: 各候補をscore_compositionで採点する
#     2: 総合点の降順に並べる（同点は入力順を保つ）
#   ]
#   引数: [
#     candidates: 採点して並べる構図候補の列（入力順が同点時の優先順になる）
#   ]
#   戻り値: [tuple[CompositionScore, ...]: 総合点の降順に並んだ採点結果]
# }
def rank_compositions(candidates: tuple[CompositionCandidate, ...]) -> tuple[CompositionScore, ...]:
    scores = [score_composition(candidate) for candidate in candidates]
    ordered = sorted(scores, key=lambda score: -score.total_score)
    return tuple(ordered)
