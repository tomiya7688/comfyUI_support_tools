"""東華の候補を、差し替え可能なevaluatorで採点・順位付けし、ranking品質を検証する。

固定係数の式はevaluatorとして名前と版を付けて隔離し、
複数evaluatorの重み付き平均、不一致の検出、ranking指標の計算を行う。
Tkinterやファイル入出力には依存しない。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

# 既存の候補スコア式（touka_batch.py の candidate score）をbaselineとして示す名前と版
HEURISTIC_BASELINE_NAME = "heuristic_baseline"
HEURISTIC_BASELINE_VERSION = "heuristic-baseline-v1"

# 既定の不一致しきい値。evaluatorの総合スコアの最大と最小の差がこれを超えると不確かとみなす
DEFAULT_DISAGREEMENT_THRESHOLD = 1.0


# {
#   責務: [CandidateScore: 1候補に対する1 evaluatorの評価結果を保持する]
#   フィールド: [
#     candidate_id: 候補の識別子
#     evaluator: 評価したevaluatorの名前
#     version: 評価したevaluatorの版（provenance）
#     total: 総合スコア
#     breakdown: 指標名から値へのdict（指標の内訳）
#   ]
# }
@dataclass(frozen=True)
class CandidateScore:
    candidate_id: str
    evaluator: str
    version: str
    total: float
    breakdown: dict[str, float] = field(default_factory=dict)


# {
#   責務: [RankedCandidate: 順位付けされた1候補の総合結果を保持する]
#   フィールド: [
#     candidate_id: 候補の識別子
#     total: 重み付き平均の総合スコア
#     scores: evaluatorごとの評価結果
#     disagreement: evaluator間の総合スコアの最大と最小の差
#     uncertain: 不一致がしきい値を超え、順位が不確かかどうか
#   ]
# }
@dataclass(frozen=True)
class RankedCandidate:
    candidate_id: str
    total: float
    scores: list[CandidateScore]
    disagreement: float
    uncertain: bool


# {
#   責務: [CandidateEvaluator: 候補を採点するevaluatorの契約を定める]
#   フィールド: [
#     name: evaluatorの名前
#     version: evaluatorの版
#   ]
#   処理: [1: 候補記録を受け取る, 2: CandidateScoreを返す]
# }
class CandidateEvaluator(Protocol):
    name: str
    version: str

    # {
    #   責務: [evaluate: 候補記録を1つ採点する]
    #   処理: [1: 候補記録から指標を読む, 2: 総合スコアと内訳を作る, 3: CandidateScoreを返す]
    #   引数: [candidate: 候補記録のdict]
    #   戻り値: [CandidateScore: 採点結果]
    # }
    def evaluate(self, candidate: Mapping[str, object]) -> CandidateScore: ...


# {
#   責務: [HeuristicBaselineEvaluator: 既存の固定式による候補スコアを、比較用のbaselineとして返す]
#   フィールド: [
#     name: HEURISTIC_BASELINE_NAME
#     version: HEURISTIC_BASELINE_VERSION
#   ]
#   処理: [1: 候補記録のscoreを読む, 2: 総合スコアとして返す]
# }
class HeuristicBaselineEvaluator:
    name = HEURISTIC_BASELINE_NAME
    version = HEURISTIC_BASELINE_VERSION

    # {
    #   責務: [evaluate: 既存の候補scoreをbaselineの採点結果へ変換する]
    #   処理: [1: candidate_id（無ければoutput）を読む, 2: scoreを数値として読む, 3: CandidateScoreを作る]
    #   引数: [candidate: 候補記録のdict]
    #   戻り値: [CandidateScore: baselineの採点結果]
    # }
    def evaluate(self, candidate: Mapping[str, object]) -> CandidateScore:
        # 候補IDが無い旧記録はoutputのパスで代用する
        candidate_id = str(candidate.get("candidate_id", candidate.get("output", "")))
        total = float(candidate.get("score", 0.0))
        return CandidateScore(
            candidate_id=candidate_id,
            evaluator=self.name,
            version=self.version,
            total=total,
            breakdown={"heuristic_score": total},
        )


# {
#   責務: [rank_candidates: 複数evaluatorで候補を採点し、重み付き平均で順位付けする]
#   処理: [
#     1: 各候補をすべてのevaluatorで採点する,
#     2: evaluator重みで総合スコアの重み付き平均を作る,
#     3: evaluator間の総合スコアの差から不一致を求める,
#     4: 総合スコアの降順、同点は候補IDの昇順で並べる
#   ]
#   引数: [
#     candidates: 候補記録のlist,
#     evaluators: 採点に使うevaluatorのlist,
#     weights: evaluator名から重みへのdict。省略時は全evaluatorを1.0,
#     disagreement_threshold: 不確かとみなす不一致のしきい値
#   ]
#   戻り値: [list[RankedCandidate]: 順位付けされた候補のlist]
#   エラー: [ValueError: evaluatorが空の場合、または重みの合計が0以下の場合]
# }
def rank_candidates(
    candidates: Sequence[Mapping[str, object]],
    evaluators: Sequence[CandidateEvaluator],
    weights: Mapping[str, float] | None = None,
    disagreement_threshold: float = DEFAULT_DISAGREEMENT_THRESHOLD,
) -> list[RankedCandidate]:
    if not evaluators:
        raise ValueError("evaluatorが1つも指定されていません")
    # 重みが無いevaluatorは1.0とみなす
    weight_of = {item.name: float((weights or {}).get(item.name, 1.0)) for item in evaluators}
    weight_sum = sum(weight_of.values())
    if weight_sum <= 0.0:
        raise ValueError("evaluatorの重みの合計は0より大きい必要があります")

    ranked: list[RankedCandidate] = []
    for candidate in candidates:
        scores = [item.evaluate(candidate) for item in evaluators]
        total = sum(weight_of[score.evaluator] * score.total for score in scores) / weight_sum
        totals = [score.total for score in scores]
        disagreement = max(totals) - min(totals)
        ranked.append(
            RankedCandidate(
                candidate_id=scores[0].candidate_id,
                total=total,
                scores=scores,
                disagreement=disagreement,
                uncertain=disagreement > disagreement_threshold,
            )
        )
    ranked.sort(key=lambda item: (-item.total, item.candidate_id))
    return ranked


# {
#   責務: [top1_accuracy: 1位の候補が正解集合に含まれるかを返す]
#   処理: [1: 順位の先頭を取る, 2: 正解集合に含まれるかを判定する]
#   引数: [
#     ranked_ids: 順位順の候補IDのlist,
#     best_ids: 正解とみなす候補IDの集合
#   ]
#   戻り値: [float: 含まれれば1.0、含まれなければ0.0。順位が空なら0.0]
# }
def top1_accuracy(ranked_ids: Sequence[str], best_ids: Sequence[str]) -> float:
    if not ranked_ids:
        return 0.0
    return 1.0 if ranked_ids[0] in set(best_ids) else 0.0


# {
#   責務: [top_k_inclusion: 上位K件に良好な候補が1つでも含まれるかを返す]
#   処理: [1: 上位K件を取る, 2: 良好候補の集合と交わるかを判定する]
#   引数: [
#     ranked_ids: 順位順の候補IDのlist,
#     good_ids: 良好とみなす候補IDの集合,
#     k: 上位の件数
#   ]
#   戻り値: [float: 含まれれば1.0、含まれなければ0.0]
# }
def top_k_inclusion(ranked_ids: Sequence[str], good_ids: Sequence[str], k: int) -> float:
    good = set(good_ids)
    return 1.0 if any(candidate_id in good for candidate_id in ranked_ids[:k]) else 0.0


# {
#   責務: [pairwise_ranking_accuracy: 予測スコアの大小関係が正解品質の大小関係と一致する割合を返す]
#   処理: [
#     1: 正解品質が異なる候補の全ペアを作る,
#     2: 予測スコアの大小が正解と一致すれば1、予測が同点なら0.5を加算する,
#     3: 加算値をペア数で割る
#   ]
#   引数: [
#     predicted: 候補IDから予測スコアへのdict,
#     ground_truth: 候補IDから正解品質へのdict
#   ]
#   戻り値: [float: 一致率。比較できるペアが無ければ0.0]
# }
def pairwise_ranking_accuracy(
    predicted: Mapping[str, float], ground_truth: Mapping[str, float]
) -> float:
    shared = [candidate_id for candidate_id in ground_truth if candidate_id in predicted]
    agreed = 0.0
    pairs = 0
    for index, first in enumerate(shared):
        for second in shared[index + 1 :]:
            truth_diff = ground_truth[first] - ground_truth[second]
            if truth_diff == 0:
                continue
            pairs += 1
            predicted_diff = predicted[first] - predicted[second]
            if predicted_diff == 0:
                agreed += 0.5
            elif (predicted_diff > 0) == (truth_diff > 0):
                agreed += 1.0
    return agreed / pairs if pairs else 0.0


# {
#   責務: [should_adopt_ranker: 新rankerが既存baselineより悪化していない場合だけ採用可能と判定する]
#   処理: [1: 比較する指標ごとに新rankerの値がbaseline以上か確認する, 2: 1つでも下回れば不採用とする]
#   引数: [
#     baseline_metrics: baselineの指標名から値へのdict,
#     candidate_metrics: 新rankerの指標名から値へのdict,
#     keys: 比較する指標名のlist
#   ]
#   戻り値: [bool: すべての指標で悪化していなければTrue]
#   エラー: [KeyError: 比較する指標がどちらかに無い場合]
# }
def should_adopt_ranker(
    baseline_metrics: Mapping[str, float],
    candidate_metrics: Mapping[str, float],
    keys: Sequence[str],
) -> bool:
    return all(candidate_metrics[key] >= baseline_metrics[key] for key in keys)
