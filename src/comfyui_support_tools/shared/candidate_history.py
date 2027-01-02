"""生成候補の系譜（親子関係・backend・seed・パラメータ・評価・結果）を保存する純粋ロジック。

候補は追加のみ可能で、既存の記録は書き換えない（結果の更新は新しい履歴を返す）。
親候補は必ず既に登録済みのものに限り、系譜は親を辿って根から求める。
保存形式は JSON に変換できる dict とし、from_dict で同じ検証を通して復元する。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

# 候補の結果として使える値。pending は未決定を表す。
CANDIDATE_OUTCOMES = frozenset({"pending", "selected", "rejected"})


# {
#   責務: [CandidateRecord: 1候補の系譜・生成条件・評価・結果を表す]
#   フィールド: [
#     candidate_id: 候補を識別する空でない文字列
#     parent_id: 親候補のID。根の候補はNone
#     backend: 生成に使ったBackendの名前
#     seed: 生成に使ったseed。不明はNone
#     params: 生成パラメータの写し（dict）
#     score: 評価値（有限の数値）。未評価はNone
#     action: この候補を作った行動（repair / reroll など）。根の候補はNone
#     outcome: 結果（pending / selected / rejected）
#     reason: 結果の理由を示す文字列
#   ]
#   処理: [1: 生成直後に各フィールドの型と値の範囲を検証し、params を写しとして保持する]
#   エラー: [ValueError: candidate_id・backend・outcomeが不正、seed・scoreの型や値が不正な場合]
# }
@dataclass(frozen=True)
class CandidateRecord:
    candidate_id: str
    parent_id: str | None
    backend: str
    seed: int | None = None
    params: Mapping[str, Any] = field(default_factory=dict)
    score: float | None = None
    action: str | None = None
    outcome: str = "pending"
    reason: str = ""

    # {
    #   責務: [__post_init__: 候補記録の値を検証し、パラメータを写しに置き換える]
    #   処理: [
    #     1: candidate_id・backendが空でない文字列か確認する
    #     2: seedがNoneまたは整数か、scoreがNoneまたは有限な数値か確認する
    #     3: outcomeがCANDIDATE_OUTCOMESに含まれるか確認する
    #     4: paramsをdictの写しとして保持する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not _is_non_empty_str(self.candidate_id):
            raise ValueError("candidate_id は空でない文字列で指定してください")
        if self.parent_id is not None and not _is_non_empty_str(self.parent_id):
            raise ValueError("parent_id は空でない文字列かNoneで指定してください")
        if not _is_non_empty_str(self.backend):
            raise ValueError("backend は空でない文字列で指定してください")
        if self.seed is not None and (
            isinstance(self.seed, bool) or not isinstance(self.seed, int)
        ):
            raise ValueError("seed は整数かNoneで指定してください")
        if self.score is not None and (
            isinstance(self.score, bool)
            or not isinstance(self.score, (int, float))
            or not math.isfinite(self.score)
        ):
            raise ValueError("score は有限の数値かNoneで指定してください")
        if self.outcome not in CANDIDATE_OUTCOMES:
            raise ValueError(f"未対応の outcome です: {self.outcome!r}")
        if not isinstance(self.params, Mapping):
            raise ValueError("params は dict で指定してください")
        object.__setattr__(self, "params", dict(self.params))


# {
#   責務: [CandidateHistory: 候補記録を登録順に保持し、系譜の参照と保存用の変換を行う]
#   フィールド: [
#     records: 登録済みの候補記録（登録順のtuple）
#   ]
#   処理: [1: 生成直後に records が CandidateRecord のtupleであることを確認する]
#   エラー: [ValueError: records に CandidateRecord 以外が含まれる場合]
# }
@dataclass(frozen=True)
class CandidateHistory:
    records: tuple[CandidateRecord, ...] = ()

    # {
    #   責務: [__post_init__: 履歴の記録がCandidateRecordだけか確認する]
    #   処理: [
    #     1: records を tuple に変換する
    #     2: 各要素がCandidateRecordか確認する
    #     3: candidate_idの重複と未登録の親がないか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 不正な要素、重複ID、未登録の親がある場合]
    # }
    def __post_init__(self) -> None:
        records = tuple(self.records)
        object.__setattr__(self, "records", records)
        seen: set[str] = set()
        for record in records:
            if not isinstance(record, CandidateRecord):
                raise ValueError("records は CandidateRecord のみで構成してください")
            if record.candidate_id in seen:
                raise ValueError(f"candidate_id が重複しています: {record.candidate_id!r}")
            if record.parent_id is not None and record.parent_id not in seen:
                raise ValueError(f"親候補が未登録です: {record.parent_id!r}")
            seen.add(record.candidate_id)

    # {
    #   責務: [get: 候補IDから候補記録を探す]
    #   処理: [
    #     1: records を先頭から走査し、candidate_idが一致する記録を探す
    #     2: 見つかればその記録を返し、なければNoneを返す
    #   ]
    #   引数: [
    #     candidate_id: 探す候補ID
    #   ]
    #   戻り値: [CandidateRecord | None: 見つかった候補記録。無ければNone]
    # }
    def get(self, candidate_id: str) -> CandidateRecord | None:
        for record in self.records:
            if record.candidate_id == candidate_id:
                return record
        return None

    # {
    #   責務: [append: 候補記録を末尾に追加した新しい履歴を返す（元の履歴は変えない）]
    #   処理: [
    #     1: 新しい record を CandidateRecord として検証する
    #     2: candidate_idが未登録か、parent_idが登録済みかを確認する
    #     3: 既存の記録に新しい記録を足したCandidateHistoryを作る
    #   ]
    #   引数: [
    #     record: 追加する候補記録（CandidateRecord）
    #   ]
    #   戻り値: [CandidateHistory: 追加後の新しい履歴]
    #   エラー: [ValueError: 重複ID、未登録の親、または不正な記録の場合]
    # }
    def append(self, record: CandidateRecord) -> CandidateHistory:
        return CandidateHistory(records=(*self.records, record))

    # {
    #   責務: [mark: 候補の結果と理由を更新した新しい履歴を返す（selected / rejected の記録用）]
    #   処理: [
    #     1: 対象の候補が登録済みか確認する
    #     2: outcomeがCANDIDATE_OUTCOMESに含まれるか確認する
    #     3: 対象の記録だけ outcome と reason を差し替えた新しい履歴を作る
    #   ]
    #   引数: [
    #     candidate_id: 結果を書く候補ID
    #     outcome: 新しい結果（pending / selected / rejected）
    #     reason: 結果の理由を示す文字列
    #   ]
    #   戻り値: [CandidateHistory: 結果を更新した新しい履歴]
    #   エラー: [KeyError: 候補IDが未登録の場合]
    #   エラー: [ValueError: outcomeが不正な場合]
    # }
    def mark(self, candidate_id: str, outcome: str, reason: str) -> CandidateHistory:
        if self.get(candidate_id) is None:
            raise KeyError(candidate_id)
        if outcome not in CANDIDATE_OUTCOMES:
            raise ValueError(f"未対応の outcome です: {outcome!r}")
        updated = tuple(
            _replace_outcome(record, outcome, reason)
            if record.candidate_id == candidate_id
            else record
            for record in self.records
        )
        return CandidateHistory(records=updated)

    # {
    #   責務: [lineage: 指定候補の系譜を根から対象まで候補IDの列で返す]
    #   処理: [
    #     1: 対象の候補が登録済みか確認する
    #     2: 親IDを順にたどって根まで集める
    #     3: 根から対象の順に並べて返す
    #   ]
    #   引数: [
    #     candidate_id: 系譜を求める候補ID
    #   ]
    #   戻り値: [tuple[str, ...]: 根から対象までの候補IDの列]
    #   エラー: [KeyError: 候補IDが未登録の場合]
    # }
    def lineage(self, candidate_id: str) -> tuple[str, ...]:
        chain: list[str] = []
        current = self.get(candidate_id)
        if current is None:
            raise KeyError(candidate_id)
        while current is not None:
            chain.append(current.candidate_id)
            current = self.get(current.parent_id) if current.parent_id is not None else None
        return tuple(reversed(chain))

    # {
    #   責務: [to_dict: 履歴をJSONに変換できるdictへ変換する]
    #   処理: [
    #     1: 各候補記録を登録順にdictへ変換する
    #     2: paramsは写しとして入れる
    #   ]
    #   引数: []
    #   戻り値: [dict: {"records": [候補記録のdict, ...]} 形式の保存用データ]
    # }
    def to_dict(self) -> dict[str, Any]:
        return {"records": [_record_to_dict(record) for record in self.records]}

    # {
    #   責務: [from_dict: 保存用dictから履歴を復元し、通常の登録と同じ検証を行う]
    #   処理: [
    #     1: "records" が list であることを確認する
    #     2: 各要素を CandidateRecord にして登録順に append する
    #   ]
    #   引数: [
    #     data: to_dict で作った保存用dict
    #   ]
    #   戻り値: [CandidateHistory: 復元した履歴]
    #   エラー: [ValueError: 形式が不正、または記録の検証に失敗した場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CandidateHistory:
        if not isinstance(data, Mapping) or not isinstance(data.get("records"), list):
            raise ValueError("records を含む dict で指定してください")
        history = cls()
        for item in data["records"]:
            if not isinstance(item, Mapping):
                raise ValueError("各候補記録は dict で指定してください")
            try:
                record = CandidateRecord(**dict(item))
            except TypeError as error:
                raise ValueError(f"候補記録の項目が不正です: {error}") from error
            history = history.append(record)
        return history


# {
#   責務: [_is_non_empty_str: 空でない文字列か判定する]
#   処理: [1: 文字列であり、空白以外の文字を含むか確認する]
#   引数: [
#     value: 判定する値
#   ]
#   戻り値: [bool: 空でない文字列なら True]
# }
def _is_non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


# {
#   責務: [_replace_outcome: 候補記録の結果と理由だけを差し替えた記録を作る]
#   処理: [1: dataclasses.replace 相当の差し替えで新しい CandidateRecord を作る]
#   引数: [
#     record: 元の候補記録
#     outcome: 新しい結果
#     reason: 新しい理由
#   ]
#   戻り値: [CandidateRecord: 結果と理由を差し替えた記録]
# }
def _replace_outcome(record: CandidateRecord, outcome: str, reason: str) -> CandidateRecord:
    return CandidateRecord(
        candidate_id=record.candidate_id,
        parent_id=record.parent_id,
        backend=record.backend,
        seed=record.seed,
        params=record.params,
        score=record.score,
        action=record.action,
        outcome=outcome,
        reason=reason,
    )


# {
#   責務: [_record_to_dict: 候補記録を保存用のdictへ変換する]
#   処理: [1: 各フィールドを写しとしてdictに詰める]
#   引数: [
#     record: 変換する候補記録
#   ]
#   戻り値: [dict: 保存用の候補記録]
# }
def _record_to_dict(record: CandidateRecord) -> dict[str, Any]:
    return {
        "candidate_id": record.candidate_id,
        "parent_id": record.parent_id,
        "backend": record.backend,
        "seed": record.seed,
        "params": dict(record.params),
        "score": record.score,
        "action": record.action,
        "outcome": record.outcome,
        "reason": record.reason,
    }
