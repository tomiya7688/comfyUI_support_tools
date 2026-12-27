"""Face Style Retouch の評価契約（スタイル成功と本人性・表情保持を分けたスコア計算）の純粋ロジック。

評価器（画像モデル等）が出した 0.0 から 1.0 の値を受け取り、合成スコアと hard reject 判定だけを行う。
評価値そのものは作らない。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 本人性・表情のドリフトを hard reject とする下限。値は暫定で、実画像での校正は未確認。
IDENTITY_HARD_REJECT_THRESHOLD = 0.5
EXPRESSION_HARD_REJECT_THRESHOLD = 0.5
# hard reject の理由コード。
REJECT_IDENTITY_DRIFT = "identity_drift"
REJECT_EXPRESSION_DRIFT = "expression_drift"


# {
#   責務: [_require_unit_interval: 評価値が有限の数値で 0.0 から 1.0 の範囲か検証する]
#   処理: [
#     1: boolでない数値か確認する
#     2: 有限で 0.0 から 1.0 の範囲か確認する
#   ]
#   引数: [name: エラー表示に使う項目名, value: 検証する評価値]
#   戻り値: []
#   エラー: [ValueError: 型が不正、非有限、または範囲外の場合]
# }
def _require_unit_interval(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} は 0.0 以上 1.0 以下で指定してください")


# {
#   責務: [FaceStyleScores: 評価器が出した顔スタイル編集の個別スコアを保持する]
#   フィールド: [
#     style_match: 目標スタイルへの一致度
#     identity_preservation: 本人性の保持度
#     expression_preservation: 表情の保持度
#     pose_preservation: 顔向き・視線の保持度
#     boundary_quality: 顔と周囲の境界の自然さ
#     general_quality: 全体の画質
#     non_target_change: 非対象領域の変化量（小さいほど良い）
#     artifact_penalty: 破綻の度合い（小さいほど良い）
#   ]
#   処理: [1: 各値が 0.0 から 1.0 の有限の数値か検証する]
#   補足: [非対象変化とアーティファクトは減点項目として使う]
# }
@dataclass(frozen=True)
class FaceStyleScores:
    style_match: float
    identity_preservation: float
    expression_preservation: float
    pose_preservation: float
    boundary_quality: float
    general_quality: float
    non_target_change: float
    artifact_penalty: float

    # {
    #   責務: [__post_init__: 生成直後に全スコアが 0.0 から 1.0 の範囲か検証する]
    #   処理: [1: 各フィールドを _require_unit_interval で検証する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        for name in (
            "style_match",
            "identity_preservation",
            "expression_preservation",
            "pose_preservation",
            "boundary_quality",
            "general_quality",
            "non_target_change",
            "artifact_penalty",
        ):
            _require_unit_interval(name, getattr(self, name))


# {
#   責務: [FaceStyleEvaluation: スタイル成功と保持の結果を分けて表し、hard reject の理由を保持する]
#   フィールド: [
#     style_score: スタイル一致度（スタイル成功の単独指標）
#     identity_expression_score: 本人性と表情の保持度の平均（保持の単独指標）
#     total: FaceStyleEvaluation の合成値
#     hard_rejected: hard reject されたか
#     reject_reasons: hard reject の理由コードのtuple（REJECT_ の定数）
#   ]
#   処理: [1: 生成時に値を受け取り、そのまま保持する]
#   補足: [total は他の指標を混ぜて合成するため、成功判定は style_score と保持指標で別々に行う]
# }
@dataclass(frozen=True)
class FaceStyleEvaluation:
    style_score: float
    identity_expression_score: float
    total: float
    hard_rejected: bool
    reject_reasons: tuple[str, ...]


# {
#   責務: [evaluate_face_style: 個別スコアから FaceStyleScore と hard reject 判定を計算する]
#   処理: [
#     1: style_score を style_match とする
#     2: 本人性と表情の平均を保持指標として求める
#     3: style + identity + expression + pose + boundary + general から non_target と artifact を引いて合成値を求める
#     4: 本人性・表情が下限未満なら hard reject の理由を集める
#     5: 評価結果を返す
#   ]
#   引数: [scores: 評価器が出した個別スコア]
#   戻り値: [FaceStyleEvaluation: スタイル・保持・合成・hard reject の結果]
# }
def evaluate_face_style(scores: FaceStyleScores) -> FaceStyleEvaluation:
    identity_expression = (scores.identity_preservation + scores.expression_preservation) / 2
    total = (
        scores.style_match
        + scores.identity_preservation
        + scores.expression_preservation
        + scores.pose_preservation
        + scores.boundary_quality
        + scores.general_quality
        - scores.non_target_change
        - scores.artifact_penalty
    )
    reasons: list[str] = []
    if scores.identity_preservation < IDENTITY_HARD_REJECT_THRESHOLD:
        reasons.append(REJECT_IDENTITY_DRIFT)
    if scores.expression_preservation < EXPRESSION_HARD_REJECT_THRESHOLD:
        reasons.append(REJECT_EXPRESSION_DRIFT)
    return FaceStyleEvaluation(
        style_score=scores.style_match,
        identity_expression_score=identity_expression,
        total=total,
        hard_rejected=bool(reasons),
        reject_reasons=tuple(reasons),
    )
