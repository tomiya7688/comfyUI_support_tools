"""生成結果の判定列から、再生成するか・最良候補を選ぶかを決める純粋ロジック。

候補ごとの判定（decision）と再生成の残り回数だけを入力にし、生成Backendや評価器は呼ばない。
採用可能な判定は keep / warn、再生成を要求する判定は reject / retry / reroll とする。
採用可能な候補が複数ある場合は最高スコアを選び、同点は入力順で先頭の候補を選ぶ。
同じ入力からは必ず同じ結果を返す。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

# 採用対象にできる判定。
ACCEPTABLE_DECISIONS = frozenset({"keep", "warn"})

# 再生成を要求する判定。
REGENERATE_DECISIONS = frozenset({"reject", "retry", "reroll"})

# 受け付ける判定の全種類。このステージでは採用・再生成以外の判定は選択も再生成もしない。
SUPPORTED_DECISIONS = frozenset(
    {
        "keep",
        "reject",
        "retry",
        "reroll",
        "local_repair",
        "parameter_adjust",
        "switch_backend",
        "escalate_budget",
        "accept_top_k",
        "manual_review",
        "warn",
        "score_only",
        "none",
    }
)


# {
#   責務: [RegenAction: 判定列から決まる次の一手の種類を表す]
#   フィールド: [
#     SELECT: 候補を1つ採用することを示す
#     REROLL: 候補を追加生成することを示す
#     STOP: 採用も再生成もせず停止することを示す
#   ]
# }
class RegenAction(Enum):
    SELECT = "select"
    REROLL = "reroll"
    STOP = "stop"


# {
#   責務: [CandidateVerdict: 1候補分の判定結果（候補ID・判定・スコア）を表す]
#   フィールド: [
#     candidate_id: 候補を識別する空でない文字列
#     decision: 判定の種類（SUPPORTED_DECISIONS のいずれか）
#     score: 候補の評価値（有限の数値）
#   ]
#   処理: [1: 生成直後に各フィールドの型と値の範囲を検証する]
#   エラー: [ValueError: candidate_idが空、decisionが未知、scoreが有限の数値でない場合]
# }
@dataclass(frozen=True)
class CandidateVerdict:
    candidate_id: str
    decision: str
    score: float

    # {
    #   責務: [__post_init__: 候補判定の値を検証する]
    #   処理: [
    #     1: candidate_idが空でない文字列か確認する
    #     2: decisionがSUPPORTED_DECISIONSに含まれるか確認する
    #     3: scoreがbool以外の有限な数値か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise ValueError("candidate_id は空でない文字列で指定してください")
        if self.decision not in SUPPORTED_DECISIONS:
            raise ValueError(f"未対応の decision です: {self.decision!r}")
        if isinstance(self.score, bool) or not isinstance(self.score, (int, float)):
            raise ValueError("score は数値で指定してください")
        if not math.isfinite(self.score):
            raise ValueError("score は有限の数値で指定してください")


# {
#   責務: [RegenDecision: 判定列から決まった次の一手（種類・採用候補ID・理由）を表す]
#   フィールド: [
#     action: 次の一手の種類（RegenAction）
#     selected_candidate_id: SELECTの時に採用する候補ID。それ以外はNone
#     reason: 決定の理由を示す日本語の文字列
#   ]
# }
@dataclass(frozen=True)
class RegenDecision:
    action: RegenAction
    selected_candidate_id: str | None
    reason: str


# {
#   責務: [decide_regeneration: 判定列と再生成の残り回数から、採用・再生成・停止のどれかを決める]
#   処理: [
#     1: 引数の型と値の範囲を検証する
#     2: 採用可能な判定の候補があれば、最高スコアの候補を選ぶ（同点は入力順で先頭）
#     3: 採用可能な候補がなく再生成要求があり、再生成回数に残りがあればREROLLを返す
#     4: 再生成要求があるが回数上限に達していればSTOPを返す
#     5: 採用可能も再生成要求もなければSTOPを返す
#   ]
#   引数: [
#     verdicts: 候補ごとの判定列（入力順が同点時の優先順になる）
#     attempts_used: これまでに行った再生成の回数
#     max_retries: 許可する再生成の上限回数
#   ]
#   戻り値: [RegenDecision: 次の一手・採用候補ID・理由]
#   エラー: [
#     ValueError: verdictsが空、attempts_used または max_retries が0未満または整数でない場合
#   ]
#   補足: [生成・評価・Backend操作は行わない純粋関数]
# }
def decide_regeneration(
    verdicts: Sequence[CandidateVerdict],
    attempts_used: int,
    max_retries: int,
) -> RegenDecision:
    if not verdicts:
        raise ValueError("verdicts は1件以上必要です")
    for name, value in (("attempts_used", attempts_used), ("max_retries", max_retries)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} は整数で指定してください")
        if value < 0:
            raise ValueError(f"{name} は0以上で指定してください")

    # 採用可能な候補の中から最高スコアを選ぶ。同点は入力順が小さい方を選ぶ。
    acceptable = [
        (index, verdict)
        for index, verdict in enumerate(verdicts)
        if verdict.decision in ACCEPTABLE_DECISIONS
    ]
    if acceptable:
        _, best = max(acceptable, key=lambda item: (item[1].score, -item[0]))
        return RegenDecision(
            RegenAction.SELECT, best.candidate_id, "採用可能な候補のうち最高スコアを選んだ"
        )

    regenerate_requested = any(verdict.decision in REGENERATE_DECISIONS for verdict in verdicts)
    if not regenerate_requested:
        return RegenDecision(RegenAction.STOP, None, "採用可能な候補も再生成要求もないため停止した")

    if attempts_used < max_retries:
        remaining = max_retries - attempts_used
        return RegenDecision(
            RegenAction.REROLL, None, f"採用可能な候補がないため再生成する（残り{remaining}回）"
        )

    return RegenDecision(
        RegenAction.STOP, None, "再生成要求があるが再生成の上限に到達したため停止した"
    )
