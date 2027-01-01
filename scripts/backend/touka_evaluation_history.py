"""東華の探索実行の評価履歴を、不変の記録・追記・集計として扱う純粋ロジック。

候補の採点そのものは呼び出し側（touka_candidate_ranker など）が行い、本モジュールは
その結果の保持、重複しない追記、generator・parameter・難易度別の集計だけを担当する。
ファイル入出力・GPU・モデルには依存しない。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

# 履歴1件を辞書で保存するときの版（JSON化の互換性確認に使う）
HISTORY_SCHEMA_VERSION = "touka-evaluation-history-v1"

# 入力難易度を「易・中・難」に分ける境界値（0.0〜1.0 の範囲）
DIFFICULTY_EDGES = (1.0 / 3.0, 2.0 / 3.0)


# {
#   責務: [check_unit_interval: 値が有限の数で0.0以上1.0以下であることを確認する]
#   処理: [1: 数値型と有限性を確認する, 2: 0.0〜1.0の範囲か確認する, 3: 検査した値をfloatで返す]
#   引数: [name: 検査対象の名前（エラー文に使う）, value: 検査する値]
#   戻り値: [float: 検査済みの値]
#   エラー: [ValueError: 数値でない、有限でない、または範囲外]
# }
def check_unit_interval(name: str, value: Any) -> float:
    # bool は int の派生型なので数値として扱わない
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください: {value!r}")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} は 0.0 以上 1.0 以下にしてください: {value!r}")
    return number


# {
#   責務: [_check_immutable_value: 探索パラメータの値が変更不可な型だけで構成され、数が有限か確認する]
#   処理: [1: floatは有限か確認する, 2: None・bool・int・文字列ならそのまま通す, 3: tupleなら中身を再帰的に確認する, 4: それ以外（list・dict・setなど）は拒否する]
#   引数: [name: 検査対象の名前（エラー文に使う）, value: 検査する値]
#   戻り値: []
#   エラー: [ValueError: list・dict・set など変更可能な値を含む、またはNaN・無限大を含む]
# }
def _check_immutable_value(name: str, value: Any) -> None:
    # JSON保存できないNaN・無限大は、受理せず生成時に拒否する
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{name} は有限の数にしてください: {value!r}")
    if value is None or isinstance(value, (bool, int, float, str)):
        return
    if isinstance(value, tuple):
        for item in value:
            _check_immutable_value(name, item)
        return
    raise ValueError(f"{name} は変更できない値（数・文字列・tuple）にしてください: {value!r}")


# {
#   責務: [_restore_tuples: JSONで list になった値を、元の tuple に再帰的に戻す]
#   処理: [1: listなら各要素を再帰的に変換してtupleにする, 2: それ以外（dictを含む）はそのまま返す]
#   引数: [value: JSON復元直後の値]
#   戻り値: [Any: listをtupleに戻した値、またはそのままの値]
# }
def _restore_tuples(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_restore_tuples(item) for item in value)
    return value


# {
#   責務: [EvaluationRecord: 1回の探索実行の評価結果を不変の値として保持する]
#   フィールド: [
#     record_id: 記録の識別子（履歴内で一意）
#     input_key: 同一入力を識別するキー（探索設定の比較単位）
#     input_difficulty: 推定入力難易度（0.0〜1.0）
#     generator: 使用したgenerator名
#     backend: 使用したbackend名
#     parameters: 探索パラメータの名前と値の組の並び（名前順・変更不可）
#     candidate_count: 生成した候補数
#     iterations: refinementの反復回数
#     top1_quality: Top-1候補の品質
#     top3_good_rate: Top-3に良好な結果を含んだ割合（0.0〜1.0）
#     top5_good_rate: Top-5に良好な結果を含んだ割合（0.0〜1.0）
#     best_of_n_quality: N候補中の最良品質
#     failed: 実行が失敗したかどうか
#     runtime_seconds: 実行時間（秒）
#     vram_mb: 最大VRAM使用量（MB）
#     iteration_gains: 反復ごとの品質改善量（反復順）
#   ]
# }
@dataclass(frozen=True)
class EvaluationRecord:
    record_id: str
    input_key: str
    input_difficulty: float
    generator: str
    backend: str
    parameters: tuple[tuple[str, Any], ...]
    candidate_count: int
    iterations: int
    top1_quality: float
    top3_good_rate: float
    top5_good_rate: float
    best_of_n_quality: float
    failed: bool
    runtime_seconds: float
    vram_mb: float
    iteration_gains: tuple[float, ...] = field(default_factory=tuple)

    # {
    #   責務: [__post_init__: 生成時に値の型と範囲を検査し、parametersを名前順の組に正規化する]
    #   処理: [1: parametersがdictなら名前順の組へ変換する, 2: パラメータ名（str(k)）の重複を確認する（タプル経路も含む）, 3: パラメータ値が変更不可な型で有限な数か確認する（ネストしたtupleも含む）, 4: 文字列項目の空を確認する, 5: 数値項目の範囲と有限性を確認する, 6: iteration_gainsをfloatの組にして有限性を確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 重複したパラメータ名、空の識別子、範囲外の数値、負の件数、変更可能なパラメータ値、有限でない数]
    #   副作用: [parametersとiteration_gainsを検査・正規化した値で置き換える（frozenの初期化中のみ）]
    # }
    def __post_init__(self) -> None:
        if isinstance(self.parameters, Mapping):
            normalized = tuple(sorted((str(k), v) for k, v in self.parameters.items()))
            object.__setattr__(self, "parameters", normalized)
        # 名前の重複は、保存時に後勝ちで静かに値が変わるため、生成時に拒否する（タプル経路を含む）
        seen_names: set[str] = set()
        for key, _value in self.parameters:
            name = str(key)
            if name in seen_names:
                raise ValueError(f"parameters に重複した名前があります: {name}")
            seen_names.add(name)
        # 保存後に呼び出し側が値を変えても履歴が変わらないよう、変更可能な値は拒否する
        for key, value in self.parameters:
            _check_immutable_value(f"parameters[{key}]", value)
        for name in ("record_id", "input_key", "generator", "backend"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} は空にできません")
        if self.candidate_count < 0 or self.iterations < 0:
            raise ValueError("candidate_count と iterations は 0 以上にしてください")
        if self.runtime_seconds < 0 or self.vram_mb < 0:
            raise ValueError("runtime_seconds と vram_mb は 0 以上にしてください")
        check_unit_interval("input_difficulty", self.input_difficulty)
        check_unit_interval("top3_good_rate", self.top3_good_rate)
        check_unit_interval("top5_good_rate", self.top5_good_rate)
        for name in ("top1_quality", "best_of_n_quality", "runtime_seconds", "vram_mb"):
            if not math.isfinite(float(getattr(self, name))):
                raise ValueError(f"{name} は有限の数にしてください")
        gains = tuple(float(v) for v in self.iteration_gains)
        if not all(math.isfinite(gain) for gain in gains):
            raise ValueError("iteration_gains は有限の数にしてください")
        object.__setattr__(self, "iteration_gains", gains)

    # {
    #   責務: [parameter: 探索パラメータの値を名前で取り出す]
    #   処理: [1: 名前が一致する組を探す, 2: 値を返す, 3: 無ければ既定値を返す]
    #   引数: [name: パラメータ名, default: 無い時の既定値]
    #   戻り値: [Any: パラメータの値、または既定値]
    # }
    def parameter(self, name: str, default: Any = None) -> Any:
        for key, value in self.parameters:
            if key == name:
                return value
        return default

    # {
    #   責務: [to_dict: 記録をJSONへ保存できる辞書にする]
    #   処理: [1: 全項目を辞書へ写す, 2: parametersを辞書にする, 3: 版の印を付ける]
    #   引数: []
    #   戻り値: [dict[str, Any]: 保存用の辞書]
    # }
    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": HISTORY_SCHEMA_VERSION,
            "record_id": self.record_id,
            "input_key": self.input_key,
            "input_difficulty": self.input_difficulty,
            "generator": self.generator,
            "backend": self.backend,
            "parameters": dict(self.parameters),
            "candidate_count": self.candidate_count,
            "iterations": self.iterations,
            "top1_quality": self.top1_quality,
            "top3_good_rate": self.top3_good_rate,
            "top5_good_rate": self.top5_good_rate,
            "best_of_n_quality": self.best_of_n_quality,
            "failed": self.failed,
            "runtime_seconds": self.runtime_seconds,
            "vram_mb": self.vram_mb,
            "iteration_gains": list(self.iteration_gains),
        }

    # {
    #   責務: [from_dict: 保存済みの辞書から記録を復元する]
    #   処理: [1: 版の印を確認する, 2: JSON復元で list になった探索パラメータの値を tuple に戻す, 3: 必須項目を取り出す, 4: EvaluationRecordを生成して検査する]
    #   引数: [row: to_dictで作られた辞書（JSON往復後でもよい）]
    #   戻り値: [EvaluationRecord: 復元した記録]
    #   エラー: [ValueError: 版が違う、項目が欠けている、値が範囲外、dictなど変更可能なパラメータ値を含む]
    # }
    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> EvaluationRecord:
        if row.get("schema") != HISTORY_SCHEMA_VERSION:
            raise ValueError(f"未対応の履歴の版です: {row.get('schema')!r}")
        # JSONでは tuple が list になるため、保存時の tuple に戻してから検査する
        raw_parameters = row.get("parameters", {})
        if isinstance(raw_parameters, Mapping):
            raw_parameters = {key: _restore_tuples(value) for key, value in raw_parameters.items()}
        try:
            return cls(
                record_id=row["record_id"],
                input_key=row["input_key"],
                input_difficulty=row["input_difficulty"],
                generator=row["generator"],
                backend=row["backend"],
                parameters=raw_parameters,
                candidate_count=int(row["candidate_count"]),
                iterations=int(row["iterations"]),
                top1_quality=row["top1_quality"],
                top3_good_rate=row["top3_good_rate"],
                top5_good_rate=row["top5_good_rate"],
                best_of_n_quality=row["best_of_n_quality"],
                failed=bool(row["failed"]),
                runtime_seconds=row["runtime_seconds"],
                vram_mb=row["vram_mb"],
                iteration_gains=tuple(row.get("iteration_gains", [])),
            )
        except KeyError as exc:
            raise ValueError(f"履歴の項目が不足しています: {exc.args[0]}") from exc


# {
#   責務: [GroupStats: 同じキーに属する記録の集計値を保持する]
#   フィールド: [
#     key: 集計キー
#     count: 記録数（失敗を含む）
#     success_count: 成功した記録数
#     failure_rate: 失敗した割合（0.0〜1.0）
#     top1_quality_mean: 成功記録のTop-1品質の平均（成功が無ければNone）
#     top3_good_rate_mean: 成功記録のTop-3良好率の平均（成功が無ければNone）
#     top5_good_rate_mean: 成功記録のTop-5良好率の平均（成功が無ければNone）
#     best_of_n_quality_mean: 成功記録のBest-of-N品質の平均（成功が無ければNone）
#     runtime_seconds_mean: 成功記録の実行時間の平均（成功が無ければNone）
#   ]
# }
@dataclass(frozen=True)
class GroupStats:
    key: Hashable
    count: int
    success_count: int
    failure_rate: float
    top1_quality_mean: float | None
    top3_good_rate_mean: float | None
    top5_good_rate_mean: float | None
    best_of_n_quality_mean: float | None
    runtime_seconds_mean: float | None


# {
#   責務: [EvaluationHistory: 評価記録の不変な列を保持し、追記と集計の入口になる]
#   フィールド: [
#     records: 記録の不変な列（追記順）
#   ]
# }
@dataclass(frozen=True)
class EvaluationHistory:
    records: tuple[EvaluationRecord, ...] = field(default_factory=tuple)

    # {
    #   責務: [__len__: 履歴の記録数を返す]
    #   処理: [1: records の件数を返す]
    #   引数: []
    #   戻り値: [int: 記録数]
    # }
    def __len__(self) -> int:
        return len(self.records)

    # {
    #   責務: [append: 記録を末尾へ加えた新しい履歴を返す（元の履歴は変えない）]
    #   処理: [1: record_id の重複を確認する, 2: 末尾に加えた新しい履歴を作る]
    #   引数: [record: 追加するEvaluationRecord]
    #   戻り値: [EvaluationHistory: 追記後の新しい履歴]
    #   エラー: [ValueError: 同じrecord_idの記録が既にある]
    # }
    def append(self, record: EvaluationRecord) -> EvaluationHistory:
        if any(item.record_id == record.record_id for item in self.records):
            raise ValueError(f"record_id が重複しています: {record.record_id}")
        return EvaluationHistory(records=self.records + (record,))

    # {
    #   責務: [filter_input: 同一入力の記録だけを取り出す]
    #   処理: [1: input_key が一致する記録を残す, 2: 残した記録の履歴を返す]
    #   引数: [input_key: 対象の入力キー]
    #   戻り値: [EvaluationHistory: 同一入力の記録だけの履歴]
    # }
    def filter_input(self, input_key: str) -> EvaluationHistory:
        return EvaluationHistory(
            records=tuple(item for item in self.records if item.input_key == input_key)
        )

    # {
    #   責務: [to_dicts: 全記録を保存用の辞書の列にする]
    #   処理: [1: 各記録をto_dictで辞書にする, 2: 追記順の列として返す]
    #   引数: []
    #   戻り値: [list[dict[str, Any]]: 保存用の辞書の列]
    # }
    def to_dicts(self) -> list[dict[str, Any]]:
        return [item.to_dict() for item in self.records]

    # {
    #   責務: [from_dicts: 保存済みの辞書の列から履歴を復元する]
    #   処理: [1: 各辞書をEvaluationRecord.from_dictで復元する, 2: 追記順に積んだ履歴を返す]
    #   引数: [rows: to_dictsで作られた辞書の列]
    #   戻り値: [EvaluationHistory: 復元した履歴]
    #   エラー: [ValueError: 不正な記録、または重複したrecord_id]
    # }
    @classmethod
    def from_dicts(cls, rows: Sequence[Mapping[str, Any]]) -> EvaluationHistory:
        history = cls()
        for row in rows:
            history = history.append(EvaluationRecord.from_dict(row))
        return history


# {
#   責務: [summarize: 記録をキーごとに分け、成功記録の平均と失敗率を集計する]
#   処理: [1: 必要なら同一入力へ絞る, 2: key_fnで記録をグループ化する, 3: グループごとにGroupStatsを作る, 4: キーの文字列順に並べて返す]
#   引数: [
#     history: 集計する履歴
#     key_fn: 記録から集計キーを返す関数
#     input_key: 指定時はこの入力の記録だけを集計する（同一入力の探索設定比較）
#   ]
#   戻り値: [dict[Hashable, GroupStats]: 集計キーからGroupStatsへのdict]
# }
def summarize(
    history: EvaluationHistory,
    key_fn: Callable[[EvaluationRecord], Hashable],
    input_key: str | None = None,
) -> dict[Hashable, GroupStats]:
    source = history if input_key is None else history.filter_input(input_key)
    groups: dict[Hashable, list[EvaluationRecord]] = {}
    for record in source.records:
        groups.setdefault(key_fn(record), []).append(record)
    result: dict[Hashable, GroupStats] = {}
    for key in sorted(groups, key=str):
        items = groups[key]
        successes = [item for item in items if not item.failed]
        result[key] = GroupStats(
            key=key,
            count=len(items),
            success_count=len(successes),
            failure_rate=(len(items) - len(successes)) / len(items),
            top1_quality_mean=_mean(item.top1_quality for item in successes),
            top3_good_rate_mean=_mean(item.top3_good_rate for item in successes),
            top5_good_rate_mean=_mean(item.top5_good_rate for item in successes),
            best_of_n_quality_mean=_mean(item.best_of_n_quality for item in successes),
            runtime_seconds_mean=_mean(item.runtime_seconds for item in successes),
        )
    return result


# {
#   責務: [mean_iteration_gains: 反復番号ごとの平均改善量を、成功記録から求める]
#   処理: [1: 成功記録の反復改善量を反復番号ごとに集める, 2: 反復番号ごとに平均を求める, 3: 反復番号順の列を返す]
#   引数: [history: 集計する履歴, input_key: 指定時は同一入力の記録だけを使う]
#   戻り値: [tuple[float, ...]: 反復1から順の平均改善量（記録が無い反復は含めない）]
# }
def mean_iteration_gains(
    history: EvaluationHistory, input_key: str | None = None
) -> tuple[float, ...]:
    source = history if input_key is None else history.filter_input(input_key)
    buckets: list[list[float]] = []
    for record in source.records:
        if record.failed:
            continue
        for index, gain in enumerate(record.iteration_gains):
            if index == len(buckets):
                buckets.append([])
            buckets[index].append(gain)
    return tuple(sum(values) / len(values) for values in buckets if values)


# {
#   責務: [difficulty_band: 入力難易度を易・中・難の区分に変える]
#   処理: [1: 記録の入力難易度を取り出す, 2: DIFFICULTY_EDGESと比べて区分を決める]
#   引数: [record: 区分を求める記録]
#   戻り値: [str: "easy" "medium" "hard" のいずれか]
# }
def difficulty_band(record: EvaluationRecord) -> str:
    value = record.input_difficulty
    if value < DIFFICULTY_EDGES[0]:
        return "easy"
    if value < DIFFICULTY_EDGES[1]:
        return "medium"
    return "hard"


# {
#   責務: [_mean: 値の列の平均を求め、空ならNoneを返す]
#   処理: [1: 値を列にする, 2: 空ならNoneを返す, 3: 平均を返す]
#   引数: [values: 平均を求める数値の反復可能オブジェクト]
#   戻り値: [float | None: 平均、または空のときNone]
# }
def _mean(values: Any) -> float | None:
    items = list(values)
    if not items:
        return None
    return sum(items) / len(items)
