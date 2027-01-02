"""擬似データ拡張（少数枚向け）の利用可否と、生成候補の採用判定を行う純粋関数を提供するモジュール。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# 擬似データ拡張を既定で推奨する戦略（少数枚のみ）
EXPANSION_STRATEGIES: tuple[str, ...] = ("one_shot", "low_shot")


# {
#   責務: [
#     SyntheticCandidate: 生成された擬似画像1枚の評価スコアを保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     identity_score: 本人・キャラクターの一貫性（0から1）, attribute_score: 対象の属性の保持（0から1）,
#     artifact_score: 破綻の少なさ（0から1、高いほど良い）, composition_novelty: 構図の新しさ（0から1）
#   ]
# }
@dataclass(frozen=True)
class SyntheticCandidate:
    identity_score: float
    attribute_score: float
    artifact_score: float
    composition_novelty: float


# {
#   責務: [
#     ExpansionDecision: 生成候補の採用・不採用の結果を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [ accepted: 採用した候補の位置の列, rejected: 不採用の候補の位置の列 ]
# }
@dataclass(frozen=True)
class ExpansionDecision:
    accepted: tuple[int, ...]
    rejected: tuple[int, ...]


# {
#   責務: [
#     is_expansion_enabled: 戦略と利用者の選択から擬似データ拡張を使うかを決める
#   ]
#   処理: [ 1: 利用者が有効にした場合だけ対象とする, 2: 対象の戦略が少数枚向けなら有効にする ]
#   引数: [ strategy: 戦略名, user_opt_in: 利用者が擬似データ拡張を選んだか ]
#   戻り値: [ bool: 使うなら True ]
#   副作用: [ なし ]
#   補足: [ 生成そのものは行わない。生成と評価の実行は実環境（ComfyUI等）で別途行う ]
# }
def is_expansion_enabled(strategy: str, user_opt_in: bool) -> bool:
    return bool(user_opt_in) and strategy in EXPANSION_STRATEGIES


# {
#   責務: [
#     judge_synthetic_candidates: 生成候補を閾値で採用・不採用に分け、無条件の採用を防ぐ
#   ]
#   処理: [
#     1: 閾値が0から1の範囲か確認する, 2: 各候補の4つの評価が閾値以上かを調べる,
#     3: 全て満たした候補の位置を採用、それ以外を不採用として返す
#   ]
#   引数: [
#     candidates: 評価済みの候補の列, min_identity: 本人一貫性の下限, min_attribute: 属性保持の下限,
#     min_artifact: 破綻の少なさの下限, min_novelty: 構図の新しさの下限
#   ]
#   戻り値: [ ExpansionDecision: 採用と不採用の位置 ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 閾値が0から1の範囲外の場合 ]
# }
def judge_synthetic_candidates(
    candidates: Sequence[SyntheticCandidate],
    min_identity: float = 0.8,
    min_attribute: float = 0.7,
    min_artifact: float = 0.8,
    min_novelty: float = 0.2,
) -> ExpansionDecision:
    thresholds = (min_identity, min_attribute, min_artifact, min_novelty)
    if not all(0.0 <= value <= 1.0 for value in thresholds):
        raise ValueError("閾値は 0 から 1 の範囲で指定してください")
    accepted: list[int] = []
    rejected: list[int] = []
    for index, candidate in enumerate(candidates):
        passed = (
            candidate.identity_score >= min_identity
            and candidate.attribute_score >= min_attribute
            and candidate.artifact_score >= min_artifact
            and candidate.composition_novelty >= min_novelty
        )
        (accepted if passed else rejected).append(index)
    return ExpansionDecision(accepted=tuple(accepted), rejected=tuple(rejected))
