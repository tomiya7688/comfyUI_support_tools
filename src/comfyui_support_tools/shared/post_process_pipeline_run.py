"""Post Process Pipeline の条件評価と段階実行を行う純粋モデル。

検証済みの段階列を順番に実行し、条件（always・スコア・タグ・参照段階の実行結果）で段階を選び、
reject または失敗で停止する。各段階の結果と停止理由を報告として返す。
実際の処理は呼び出し元が渡す executor が行い、このモジュールはファイルI/O・GUI・外部実行を行わない。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from comfyui_support_tools.shared.post_process_pipeline_model import (
    ALWAYS_CONDITION,
    PipelineStage,
    PipelineValidationError,
)
from comfyui_support_tools.shared.post_process_pipeline_preset import ProcessorEntry

# 段階の結果として許可する値（実行した・条件で飛ばした・reject・失敗・停止により未到達）
OUTCOME_RAN = "ran"
OUTCOME_SKIPPED = "skipped"
OUTCOME_REJECTED = "rejected"
OUTCOME_FAILED = "failed"
OUTCOME_NOT_RUN = "not_run"
# 報告全体の状態（全段階を終えた・途中で停止した）
STATUS_COMPLETED = "completed"
STATUS_STOPPED = "stopped"
# スコア条件の比較演算子（長い形式を先に並べ、接頭辞の取り違えを防ぐ）
_SCORE_OPERATORS: tuple[str, ...] = (">=", "<=", ">", "<")


# {
#   責務: [StageResult: 1段階の実行結果（次段へ渡す出力・スコア・タグ・reject）を不変の値として表す]
#   フィールド: [
#     output: 次段へ渡す出力,
#     score: 更新するスコア（無ければ None）,
#     tags: 追加するタグの列,
#     rejected: reject したかどうか,
#     reason: reject または失敗の理由
#   ]
#   処理: [生成時にタグを tuple に揃える]
#   補足: [reject された段階の output は次段へ渡さず、停止理由として使う]
# }
@dataclass(frozen=True)
class StageResult:
    output: object
    score: float | None = None
    tags: tuple[str, ...] = ()
    rejected: bool = False
    reason: str = ""

    # {
    #   責務: [__post_init__: タグを tuple に揃え、文字列の単独指定を拒否する]
    #   処理: [1: タグが単独の文字列でないか確認する, 2: タグを tuple に揃える]
    #   引数: []
    #   戻り値: []
    #   エラー: [PipelineValidationError: タグを文字列で単独指定した場合]
    # }
    def __post_init__(self) -> None:
        # 文字列を tuple() に渡すと1文字ずつに分かれるため、単独指定は拒否する
        if isinstance(self.tags, str):
            raise PipelineValidationError("タグは文字列の列で指定してください")
        object.__setattr__(self, "tags", tuple(self.tags))


# {
#   責務: [StageRecord: 段階1件の実行記録（出自・結果・理由）を不変の値として表す]
#   フィールド: [
#     name: 段階名,
#     origin: 処理の出自（standard / user）,
#     outcome: 結果（ran / skipped / rejected / failed / not_run）,
#     detail: 理由や補足（無ければ空文字）
#   ]
#   処理: [保持のみ行う]
#   補足: [停止後の段階は not_run として記録する]
# }
@dataclass(frozen=True)
class StageRecord:
    name: str
    origin: str
    outcome: str
    detail: str = ""


# {
#   責務: [PipelineRunReport: 段階列の実行結果と停止理由を不変の値として表す]
#   フィールド: [
#     status: 全段階完了（completed）か途中停止（stopped）か,
#     stopped_by: 停止させた段階名（完了時は None）,
#     stop_reason: 停止理由（完了時は空文字）,
#     records: 段階ごとの実行記録（実行順）,
#     output: 最後に実行した段階の出力（停止時は停止直前の出力）
#   ]
#   処理: [保持のみ行う]
#   補足: [実行結果と停止理由を画面や保存先で確認するための値]
# }
@dataclass(frozen=True)
class PipelineRunReport:
    status: str
    stopped_by: str | None
    stop_reason: str
    records: tuple[StageRecord, ...]
    output: object


# {
#   責務: [RunState: 条件評価に使う実行時の状態（スコア・タグ・段階の結果）を保持する]
#   フィールド: [
#     score: 現在のスコア（未設定は None）,
#     tags: 現在のタグ集合,
#     outcomes: 実行済み段階名から結果への対応
#   ]
#   処理: [段階の結果を受けて状態を更新する]
#   補足: [実行の流れの中だけで使う可変の状態]
# }
@dataclass
class RunState:
    score: float | None = None
    tags: set[str] = field(default_factory=set)
    outcomes: dict[str, str] = field(default_factory=dict)


# {
#   責務: [parse_condition: 条件文字列を検証し、評価に使う種別と値の組にする]
#   処理: [
#     1: always を常時実行として返す,
#     2: score の比較式（>=, <=, >, <）を数値として解釈する,
#     3: tag:NAME（有）と tag:!NAME（無）を解釈する,
#     4: ran:STAGE（参照段階が実行済み）を解釈する,
#     5: どれにも当てはまらなければ拒否する
#   ]
#   引数: [condition: 条件文字列]
#   戻り値: [parsed: (種別, 値1, 値2) の tuple。値2 は比較式の数値、それ以外は None]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 未知の形式、数値が不正、または名前が空の場合]
# }
def parse_condition(condition: str) -> tuple[str, object, object]:
    if condition == ALWAYS_CONDITION:
        return ("always", None, None)
    for operator in _SCORE_OPERATORS:
        prefix = "score" + operator
        if condition.startswith(prefix):
            text = condition[len(prefix) :]
            try:
                value = float(text)
            except ValueError as error:
                raise PipelineValidationError(
                    f"スコア条件の数値が不正です: {condition!r}"
                ) from error
            # nan や inf は比較が意味を持たないため拒否する
            if not math.isfinite(value):
                raise PipelineValidationError(
                    f"スコア条件の数値が有限ではありません: {condition!r}"
                )
            return ("score", operator, value)
    if condition.startswith("tag:"):
        body = condition[len("tag:") :]
        negate = body.startswith("!")
        tag = body[1:] if negate else body
        # 空のタグ名は対象を特定できないため拒否する
        if not tag.strip():
            raise PipelineValidationError(f"タグ条件のタグ名が空です: {condition!r}")
        return ("tag_absent" if negate else "tag_present", tag, None)
    if condition.startswith("ran:"):
        stage = condition[len("ran:") :]
        if not stage.strip():
            raise PipelineValidationError(f"参照段階名が空です: {condition!r}")
        return ("ran", stage, None)
    raise PipelineValidationError(f"未知の条件形式です: {condition!r}")


# {
#   責務: [validate_stage_conditions: 全段階の条件が解釈でき、参照が depends_on に含まれるか確認する]
#   処理: [1: 各段階の条件を parse_condition で解釈する, 2: ran の参照先が depends_on に含まれるか確認する]
#   引数: [stages: 検証済みの段階列]
#   戻り値: [なし]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 条件が解釈できない、または参照が depends_on に無い場合]
#   補足: [実行前に呼び、途中の段階で条件エラーにならないようにする]
# }
def validate_stage_conditions(stages: Iterable[PipelineStage]) -> None:
    for stage in stages:
        kind, value, _ = parse_condition(stage.condition)
        # 実行結果を参照する条件は、依存関係として宣言された段階だけを対象にする
        if kind == "ran" and value not in stage.depends_on:
            raise PipelineValidationError(
                f"段階 {stage.name!r} の条件が参照する {value!r} は depends_on に含まれていません"
            )


# {
#   責務: [evaluate_condition: 条件を現在の実行状態で評価し、段階を実行するかを返す]
#   処理: [
#     1: 条件を parse_condition で解釈する,
#     2: 種別ごとにスコア・タグ・参照段階の結果と比べる,
#     3: 比較結果を真偽値で返す
#   ]
#   引数: [condition: 条件文字列, state: 現在の実行状態]
#   戻り値: [should_run: 実行するなら True]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 条件が解釈できない場合]
#   補足: [スコア未設定のスコア条件は満たさないものとして False を返す]
# }
def evaluate_condition(condition: str, state: RunState) -> bool:
    kind, value, number = parse_condition(condition)
    if kind == "always":
        return True
    if kind == "score":
        # まだスコアが無い段階では比較できないため、条件は満たさないとする
        if state.score is None:
            return False
        return _compare(state.score, value, number)
    if kind == "tag_present":
        return value in state.tags
    if kind == "tag_absent":
        return value not in state.tags
    # ran の参照は、参照段階が実行済み（ran）の時だけ満たす
    return state.outcomes.get(value) == OUTCOME_RAN


# {
#   責務: [_compare: スコアと閾値を演算子で比べる]
#   処理: [演算子ごとに大小比較の結果を返す]
#   引数: [score: 現在のスコア, operator: 比較演算子, threshold: 閾値]
#   戻り値: [result: 比較結果]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 未知の演算子の場合]
# }
def _compare(score: float, operator: str, threshold: float) -> bool:
    if operator == ">=":
        return score >= threshold
    if operator == "<=":
        return score <= threshold
    if operator == ">":
        return score > threshold
    if operator == "<":
        return score < threshold
    raise PipelineValidationError(f"未知の比較演算子です: {operator!r}")


# {
#   責務: [run_pipeline: 検証済みの段階列を順に実行し、条件・reject・失敗に従って停止するか決める]
#   処理: [
#     1: 段階の条件を検証する,
#     2: 段階を順に、条件が真なら executor を呼んで実行する,
#     3: 条件が偽なら skipped、reject なら rejected で停止する,
#     4: executor が例外を投げたら failed で停止する,
#     5: 成功した段階の出力を次段の入力にし、スコアとタグを状態に反映する,
#     6: 停止後の段階を not_run として記録し、報告を返す
#   ]
#   引数: [
#     stages: 検証済みの段階列（実行順）,
#     registry: 処理名から ProcessorEntry への辞書（出自の記録に使う）,
#     executor: (段階名, 入力) を受けて StageResult を返す呼出し可能オブジェクト,
#     payload: 最初の段階へ渡す入力,
#     initial_score: 開始時のスコア（無ければ None）,
#     initial_tags: 開始時のタグの列
#   ]
#   戻り値: [report: 段階ごとの記録と停止理由を含む PipelineRunReport]
#   副作用: [executor を呼び出す（その副作用は executor に依存する）]
#   エラー: [PipelineValidationError: 段階の条件が解釈できない、または登録簿に無い処理名の場合]
#   補足: [停止理由は段階名と理由を含む文字列にする]
# }
def run_pipeline(
    stages: Iterable[PipelineStage],
    registry: Mapping[str, ProcessorEntry],
    executor: Callable[[str, object], StageResult],
    payload: object,
    initial_score: float | None = None,
    initial_tags: Iterable[str] = (),
) -> PipelineRunReport:
    ordered = tuple(stages)
    validate_stage_conditions(ordered)
    for stage in ordered:
        # 登録簿に無い処理は出自を記録できず、実行元も確定しないため拒否する
        if stage.name not in registry:
            raise PipelineValidationError(f"登録簿に無い処理です: {stage.name!r}")

    state = RunState(score=initial_score, tags=set(initial_tags))
    records: list[StageRecord] = []
    current = payload
    for index, stage in enumerate(ordered):
        origin = registry[stage.name].origin
        if not evaluate_condition(stage.condition, state):
            state.outcomes[stage.name] = OUTCOME_SKIPPED
            records.append(
                StageRecord(stage.name, origin, OUTCOME_SKIPPED, "条件を満たさず飛ばしました")
            )
            continue
        try:
            result = executor(stage.name, current)
        except Exception as error:  # 段階の失敗は停止理由として報告し、呼び出し元へは投げない
            reason = f"処理中に例外が発生しました: {error}"
            state.outcomes[stage.name] = OUTCOME_FAILED
            records.append(StageRecord(stage.name, origin, OUTCOME_FAILED, reason))
            return _stopped(stage.name, reason, records, ordered[index + 1 :], registry, current)
        if not isinstance(result, StageResult):
            reason = "executor は StageResult を返す必要があります"
            state.outcomes[stage.name] = OUTCOME_FAILED
            records.append(StageRecord(stage.name, origin, OUTCOME_FAILED, reason))
            return _stopped(stage.name, reason, records, ordered[index + 1 :], registry, current)
        if result.rejected:
            state.outcomes[stage.name] = OUTCOME_REJECTED
            reason = result.reason or "reject されました"
            records.append(StageRecord(stage.name, origin, OUTCOME_REJECTED, reason))
            return _stopped(stage.name, reason, records, ordered[index + 1 :], registry, current)
        state.outcomes[stage.name] = OUTCOME_RAN
        records.append(StageRecord(stage.name, origin, OUTCOME_RAN, result.reason))
        current = result.output
        if result.score is not None:
            state.score = result.score
        state.tags.update(result.tags)

    return PipelineRunReport(
        status=STATUS_COMPLETED,
        stopped_by=None,
        stop_reason="",
        records=tuple(records),
        output=current,
    )


# {
#   責務: [_stopped: 途中停止の報告を作り、残りの段階を not_run として記録する]
#   処理: [1: 残りの段階を登録簿の出自付きで not_run にする, 2: 停止の報告を作る]
#   引数: [
#     stopped_by: 停止させた段階名,
#     reason: 停止理由,
#     records: ここまでの記録,
#     remaining: 停止後の段階列,
#     registry: 処理登録簿,
#     output: 停止直前の出力
#   ]
#   戻り値: [report: 途中停止の PipelineRunReport]
#   副作用: [なし]
#   補足: [records は引数の列を追記せず、新しい tuple として返す]
# }
def _stopped(
    stopped_by: str,
    reason: str,
    records: list[StageRecord],
    remaining: Iterable[PipelineStage],
    registry: Mapping[str, ProcessorEntry],
    output: object,
) -> PipelineRunReport:
    not_run = [
        StageRecord(stage.name, registry[stage.name].origin, OUTCOME_NOT_RUN, "停止により未実行")
        for stage in remaining
    ]
    return PipelineRunReport(
        status=STATUS_STOPPED,
        stopped_by=stopped_by,
        stop_reason=f"段階 {stopped_by!r} で停止: {reason}",
        records=tuple([*records, *not_run]),
        output=output,
    )


__all__ = [
    "OUTCOME_FAILED",
    "OUTCOME_NOT_RUN",
    "OUTCOME_RAN",
    "OUTCOME_REJECTED",
    "OUTCOME_SKIPPED",
    "PipelineRunReport",
    "STATUS_COMPLETED",
    "STATUS_STOPPED",
    "StageRecord",
    "StageResult",
    "evaluate_condition",
    "parse_condition",
    "run_pipeline",
    "validate_stage_conditions",
]
