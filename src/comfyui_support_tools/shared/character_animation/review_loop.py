"""評価結果から次の再生成・修正の手を決め、Best-of-N の候補を選ぶ純粋ロジック。

生成は行わず、評価（FrameEvaluation）と試行回数だけを見て次の手（action）を返す。
最終判断は視覚評価を中心にし、ここでは閾値超過の種類に応じた既定の修正を選ぶ。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .evaluation import FrameEvaluation

# 次の手の種類。accept 以外は再生成または修正を意味し、stop_failed は試行上限に達した状態。
ACTION_ACCEPT = "accept"
ACTION_RAISE_IDENTITY = "raise_identity_strength"
ACTION_FREEZE_REGION = "freeze_region"
ACTION_STOP_FAILED = "stop_failed"

DEFAULT_MAX_ATTEMPTS = 3


# {
#   責務: [RevisionDecision: 次の手（action）と、その理由を保持する]
#   フィールド: [
#     action: 次の手（ACTION_* のいずれか）
#     reason: 利用者へ見せる理由文
#   ]
# }
@dataclass(frozen=True)
class RevisionDecision:
    action: str
    reason: str


# {
#   責務: [decide_revision: 評価と試行回数から次の手を決める]
#   処理: [
#     1: hard reject が無ければ accept を返す
#     2: 試行回数が上限に達していれば stop_failed を返す
#     3: 同一性ずれがあれば同一性の強さを上げる手を選ぶ
#     4: 同一性は合格で画素ずれだけならば固定領域を強める手を選ぶ
#   ]
#   引数: [
#     evaluation: 対象フレームの FrameEvaluation
#     attempt: 今までの試行回数（1以上）
#     max_attempts: 試行の上限（1以上）
#   ]
#   戻り値: [RevisionDecision]
#   エラー: [ValueError: attempt または max_attempts が1未満の場合]
# }
def decide_revision(
    evaluation: FrameEvaluation, attempt: int, max_attempts: int = DEFAULT_MAX_ATTEMPTS
) -> RevisionDecision:
    if attempt < 1 or max_attempts < 1:
        raise ValueError("attempt と max_attempts は1以上で指定してください")
    if not evaluation.hard_reject:
        return RevisionDecision(ACTION_ACCEPT, "評価を満たしたため採用します")
    if attempt >= max_attempts:
        return RevisionDecision(
            ACTION_STOP_FAILED, "試行上限に達したため停止します: " + "; ".join(evaluation.reasons)
        )
    if evaluation.drifted_parts:
        parts = ", ".join(evaluation.drifted_parts)
        return RevisionDecision(
            ACTION_RAISE_IDENTITY,
            f"同一性ずれ（{parts}）を抑えるため同一性の強さを上げて再生成します",
        )
    return RevisionDecision(
        ACTION_FREEZE_REGION, "固定領域の画素ずれを抑えるため固定領域を強めて再生成します"
    )


# {
#   責務: [select_best_candidate: 複数候補（Best-of-N）から hard reject でない最良の候補を選ぶ]
#   処理: [
#     1: hard reject でない候補を集める
#     2: スコアが最小のものを選ぶ。同点は先に並んだ候補を優先する
#   ]
#   引数: [
#     evaluations: 候補ごとの FrameEvaluation の列（候補の並び順を保つ）
#   ]
#   戻り値: [選ばれた候補の添字。全て hard reject なら None]
# }
def select_best_candidate(evaluations: Sequence[FrameEvaluation]) -> int | None:
    best_index: int | None = None
    for index, evaluation in enumerate(evaluations):
        if evaluation.hard_reject:
            continue
        if best_index is None or evaluation.score < evaluations[best_index].score:
            best_index = index
    return best_index
