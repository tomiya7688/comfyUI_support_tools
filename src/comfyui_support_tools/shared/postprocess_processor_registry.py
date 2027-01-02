"""Post Process の処理器（Processor）を Registry で登録し、同じAPIで段階列を実行する純粋ロジック。

判定系（verdict を返し、ペイロードを変えない）と変換系（新しいペイロードを返す）を同じ Processor 型で扱う。
標準Processorもユーザー定義Processorも Registry 経由で登録・取得し、Core は特定の標準Processorを直接参照しない。
画像ピクセルの読み書き、ファイルI/O、外部ライブラリ呼び出しは行わない。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

from comfyui_support_tools.shared.postprocess_geometry import Size

# 判定系の種別。verdict（合否）を返し、ペイロードは変更しない
JUDGE = "judge"
# 変換系の種別。新しいペイロードを返し、verdict は返さない
TRANSFORM = "transform"
PROCESSOR_KINDS: tuple[str, ...] = (JUDGE, TRANSFORM)
# 設定値として許可する型名
SETTING_TYPES: tuple[str, ...] = ("int", "float", "str", "str_list")


# {
# 責務: [ ProcessorError: Processor の登録・設定・実行で契約に合わない入力を呼び出し元へ伝える ]
# フィールド: [ なし ]
# 補足: [ ValueError を継承し、メッセージに失敗理由を含める ]
# }
class ProcessorError(ValueError):
    pass


# {
# 責務: [ UnknownProcessorError: Registry に無い処理名を指定されたことを伝える ]
# フィールド: [ なし ]
# 補足: [ 標準Processorへのフォールバックは行わず、未登録は必ずこのエラーにする ]
# }
class UnknownProcessorError(ProcessorError):
    pass


# {
# 責務: [ UnavailableProcessorError: 登録済みだが健全性確認で利用不可とされた Processor の実行を拒否する ]
# フィールド: [ なし ]
# 補足: [ 依存ライブラリ不足などの理由文を含める ]
# }
class UnavailableProcessorError(ProcessorError):
    pass


# {
# 責務: [ ProcessPayload: 段階間で受け渡す画像の寸法・タグ・特徴量・メタデータを不変の値として表す ]
# フィールド: [
# size: 画像の寸法（Size）,
# tags: 付与済みタグの集合（文字列）,
# features: 上流で求めた数値特徴量（例: face_count, quality_score）,
# metadata: 付与するメタデータ（文字列の対応）
# ]
# 処理: [ 1: size の型を確認する, 2: tags を frozenset に揃える, 3: features と metadata を読み取り専用に包む ]
# 補足: [ ピクセルデータは保持しない。寸法と判定材料だけを運ぶ ]
# }
@dataclass(frozen=True)
class ProcessPayload:
    size: Size
    tags: frozenset[str] = frozenset()
    features: Mapping[str, object] = field(default_factory=dict)
    metadata: Mapping[str, str] = field(default_factory=dict)

    # {
    # 責務: [ __post_init__: 生成直後にペイロードの型と内容を確認し、不変に揃える ]
    # 処理: [
    # 1: size が Size か確認する,
    # 2: tags の要素が空でない文字列か確認し、frozenset に揃える,
    # 3: features を読み取り専用の辞書に包む,
    # 4: metadata の鍵と値が文字列か確認し、読み取り専用の辞書に包む
    # ]
    # 引数: []
    # 戻り値: []
    # エラー: [ ProcessorError: 型または内容が契約に合わない場合 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.size, Size):
            raise ProcessorError("size は Size で指定してください")
        if isinstance(self.tags, str) or not all(
            isinstance(tag, str) and tag.strip() for tag in self.tags
        ):
            raise ProcessorError("tags は空でない文字列の集合で指定してください")
        object.__setattr__(self, "tags", frozenset(self.tags))
        object.__setattr__(self, "features", MappingProxyType(dict(self.features)))
        metadata = dict(self.metadata)
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in metadata.items()):
            raise ProcessorError("metadata の鍵と値は文字列で指定してください")
        object.__setattr__(self, "metadata", MappingProxyType(metadata))


# {
# 責務: [ StepOutcome: Processor の1回の実行結果（ペイロード・判定結果・理由）を不変の値として表す ]
# フィールド: [
# payload: 実行後のペイロード,
# verdict: 判定結果（判定系は True / False、変換系は None）,
# detail: 結果の理由（表示用の文字列）
# ]
# 補足: [ 種別ごとの整合（判定系はペイロード不変、変換系は verdict なし）は run_pipeline が確認する ]
# }
@dataclass(frozen=True)
class StepOutcome:
    payload: ProcessPayload
    verdict: bool | None = None
    detail: str = ""


# {
# 責務: [ ProcessorStatus: Processor の健全性・種別・能力を一覧表示用に不変の値として表す ]
# フィールド: [
# name: 処理名,
# kind: 種別（judge / transform）,
# capability: 能力の名前の集合,
# healthy: 利用可能かどうか,
# reason: 利用不可の理由（利用可能なら空文字）
# ]
# 処理: [ なし（Registry.statuses が生成する） ]
# 補足: [ 健全性確認の結果を含むだけで、実行は行わない ]
# }
@dataclass(frozen=True)
class ProcessorStatus:
    name: str
    kind: str
    capability: frozenset[str]
    healthy: bool
    reason: str


# {
# 責務: [ Processor: 判定系・変換系を同じAPIで表す処理器の宣言（標準とユーザー定義で同じ型） ]
# フィールド: [
# name: 処理名（空でない文字列、Registry で一意）,
# kind: 種別（judge / transform）,
# settings_schema: 設定名から型名への対応（SETTING_TYPES のいずれか）,
# apply: (payload, 検証済み設定) から StepOutcome を返す関数,
# capability: 能力の名前の集合,
# health_check: 利用可否を返す関数（None は利用可能、文字列は利用不可の理由）
# ]
# 処理: [ 1: 名前と種別を確認する, 2: 設定スキーマの型名を確認する, 3: 関数と能力を不変に揃える ]
# 補足: [ 外部依存を持つ Processor は health_check で依存不足を報告する ]
# }
@dataclass(frozen=True)
class Processor:
    name: str
    kind: str
    settings_schema: Mapping[str, str]
    apply: Callable[[ProcessPayload, Mapping[str, object]], StepOutcome]
    capability: frozenset[str] = frozenset()
    health_check: Callable[[], str | None] = field(default=lambda: None)

    # {
    # 責務: [ __post_init__: Processor の宣言が Registry に登録できる形か確認する ]
    # 処理: [
    # 1: name が空でない文字列か確認する,
    # 2: kind が判定系か変換系か確認する,
    # 3: settings_schema の型名が SETTING_TYPES にあるか確認する,
    # 4: apply と health_check が呼び出し可能か確認する,
    # 5: capability を frozenset に揃え、settings_schema を読み取り専用に包む
    # ]
    # 引数: []
    # 戻り値: []
    # エラー: [ ProcessorError: 名前・種別・スキーマ・関数のいずれかが契約に合わない場合 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ProcessorError("Processor の名前は空でない文字列で指定してください")
        if self.kind not in PROCESSOR_KINDS:
            raise ProcessorError(f"未対応の種別です: {self.kind!r}")
        schema = dict(self.settings_schema)
        for key, type_name in schema.items():
            if not isinstance(key, str) or not key:
                raise ProcessorError(f"設定名は空でない文字列で指定してください: {key!r}")
            if type_name not in SETTING_TYPES:
                raise ProcessorError(f"未対応の設定型です: {key!r} -> {type_name!r}")
        if not callable(self.apply) or not callable(self.health_check):
            raise ProcessorError("apply と health_check は呼び出し可能である必要があります")
        object.__setattr__(self, "settings_schema", MappingProxyType(schema))
        object.__setattr__(self, "capability", frozenset(self.capability))


# {
# 責務: [ ProcessorRegistry: Processor を名前で登録・取得・削除し、標準とユーザー定義を同じ窓口で扱う ]
# フィールド: [ _processors: 処理名から Processor への対応（登録順を保つ） ]
# 処理: [ 登録、取得、削除、一覧、健全性の報告を行う ]
# 補足: [ 標準Processorを特別扱いしない。未登録の名前は必ずエラーにする ]
# }
class ProcessorRegistry:
    # {
    # 責務: [ __init__: 空の Registry を作る ]
    # 処理: [ 1: 処理名から Processor への空の辞書を作る ]
    # 引数: []
    # 戻り値: []
    # }
    def __init__(self) -> None:
        self._processors: dict[str, Processor] = {}

    # {
    # 責務: [ register: Processor を名前で登録する ]
    # 処理: [ 1: Processor 型か確認する, 2: 同じ名前が無いか確認する, 3: 登録する ]
    # 引数: [ processor: 登録する Processor ]
    # 戻り値: []
    # 副作用: [ 内部の辞書に追加する ]
    # エラー: [ ProcessorError: Processor 型でない、または同名が登録済みの場合 ]
    # }
    def register(self, processor: Processor) -> None:
        if not isinstance(processor, Processor):
            raise ProcessorError("Processor 型で登録してください")
        if processor.name in self._processors:
            raise ProcessorError(f"処理名が重複しています: {processor.name!r}")
        self._processors[processor.name] = processor

    # {
    # 責務: [ unregister: 登録済みの Processor を削除する ]
    # 処理: [ 1: 名前が登録されているか確認する, 2: 辞書から取り除く ]
    # 引数: [ name: 削除する処理名 ]
    # 戻り値: []
    # 副作用: [ 内部の辞書から削除する ]
    # エラー: [ UnknownProcessorError: 未登録の名前の場合 ]
    # }
    def unregister(self, name: str) -> None:
        if name not in self._processors:
            raise UnknownProcessorError(f"未登録の処理名です: {name!r}")
        del self._processors[name]

    # {
    # 責務: [ get: 名前から登録済みの Processor を取得する ]
    # 処理: [ 1: 名前が登録されているか確認する, 2: Processor を返す ]
    # 引数: [ name: 取得する処理名 ]
    # 戻り値: [ processor: 登録済みの Processor ]
    # エラー: [ UnknownProcessorError: 未登録の名前の場合 ]
    # }
    def get(self, name: str) -> Processor:
        if name not in self._processors:
            raise UnknownProcessorError(f"未登録の処理名です: {name!r}")
        return self._processors[name]

    # {
    # 責務: [ names: 登録済みの処理名を登録順に返す ]
    # 処理: [ 1: 辞書の鍵を tuple にして返す ]
    # 引数: []
    # 戻り値: [ names: 登録済みの処理名の tuple ]
    # }
    def names(self) -> tuple[str, ...]:
        return tuple(self._processors)

    # {
    # 責務: [ statuses: 登録済みの各 Processor の健全性と能力を一覧で返す ]
    # 処理: [ 1: 各 Processor の health_check を呼ぶ, 2: 結果を ProcessorStatus にまとめる ]
    # 引数: []
    # 戻り値: [ statuses: ProcessorStatus の tuple（登録順） ]
    # 副作用: [ health_check を呼ぶ（外部への接続は行わない前提） ]
    # }
    def statuses(self) -> tuple[ProcessorStatus, ...]:
        result: list[ProcessorStatus] = []
        for processor in self._processors.values():
            reason = processor.health_check()
            result.append(
                ProcessorStatus(
                    name=processor.name,
                    kind=processor.kind,
                    capability=processor.capability,
                    healthy=reason is None,
                    reason="" if reason is None else reason,
                )
            )
        return tuple(result)


# {
# 責務: [ StepSpec: 段階列の1段（処理名・設定・失敗時に止めるか）を不変の値として表す ]
# フィールド: [
# name: 処理名,
# settings: 設定値の辞書（validate_settings で検証する）,
# stop_on_fail: 判定系が False を返した時に段階列を止めるか
# ]
# 処理: [ なし ]
# 補足: [ 処理の実体は持たず、Registry の処理名で解決する ]
# }
@dataclass(frozen=True)
class StepSpec:
    name: str
    settings: Mapping[str, object] = field(default_factory=dict)
    stop_on_fail: bool = False


# {
# 責務: [ StepRecord: 1段の実行記録（処理名・判定結果・理由）を不変の値として表す ]
# フィールド: [ name: 処理名, verdict: 判定結果（変換系は None）, detail: 理由 ]
# 処理: [ なし ]
# }
@dataclass(frozen=True)
class StepRecord:
    name: str
    verdict: bool | None
    detail: str


# {
# 責務: [ PipelineRun: 段階列の実行結果（最終ペイロード・各段の記録・停止した段）を不変の値として表す ]
# フィールド: [
# payload: 最終ペイロード,
# records: 実行した段の記録の tuple,
# stopped_at: stop_on_fail で止まった処理名（止まらなければ None）
# ]
# 処理: [ なし ]
# }
@dataclass(frozen=True)
class PipelineRun:
    payload: ProcessPayload
    records: tuple[StepRecord, ...]
    stopped_at: str | None


# {
# 責務: [ validate_settings: 設定値を設定スキーマの名前と型に照らして検証し、整えた辞書を返す ]
# 処理: [
# 1: 設定が Mapping か確認する,
# 2: スキーマにない未知の設定名を拒否する,
# 3: スキーマにある設定名が欠けていないか確認する,
# 4: 各値を型名に照らして確認し、必要な変換（float・tuple）を行う
# ]
# 引数: [ schema: 設定名から型名への対応, settings: 検証する設定値 ]
# 戻り値: [ values: 検証済みの設定値の辞書 ]
# エラー: [ ProcessorError: 未知・欠落の設定名、または型が合わない場合 ]
# }
def validate_settings(
    schema: Mapping[str, str], settings: Mapping[str, object]
) -> dict[str, object]:
    if not isinstance(settings, Mapping):
        raise ProcessorError("設定は辞書で指定してください")
    unknown = sorted(set(settings) - set(schema))
    if unknown:
        raise ProcessorError(f"未知の設定名です: {unknown}")
    missing = sorted(set(schema) - set(settings))
    if missing:
        raise ProcessorError(f"設定が不足しています: {missing}")
    return {key: _check_setting(key, schema[key], settings[key]) for key in schema}


# {
# 責務: [ _check_setting: 1つの設定値を型名に照らして確認し、整えた値を返す ]
# 処理: [
# 1: int は bool を除く整数か確認する,
# 2: float は bool を除く有限な数値か確認し、float に揃える,
# 3: str は空でない文字列か確認する,
# 4: str_list は空でない文字列の列か確認し、tuple に揃える
# ]
# 引数: [ key: エラー表示に使う設定名, type_name: 期待する型名, value: 検査する値 ]
# 戻り値: [ value: 検証済みの値 ]
# エラー: [ ProcessorError: 型が合わない場合 ]
# }
def _check_setting(key: str, type_name: str, value: object) -> object:
    if type_name == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ProcessorError(f"{key} は整数で指定してください")
        return value
    if type_name == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ProcessorError(f"{key} は数値で指定してください")
        if not math.isfinite(float(value)):
            raise ProcessorError(f"{key} は有限な数値で指定してください")
        return float(value)
    if type_name == "str":
        if not isinstance(value, str) or not value.strip():
            raise ProcessorError(f"{key} は空でない文字列で指定してください")
        return value
    # str_list: 文字列の列。文字列1つを列として受け取ると1文字ずつに割れるため拒否する
    if isinstance(value, str) or not isinstance(value, (list, tuple)):
        raise ProcessorError(f"{key} は文字列の列で指定してください")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ProcessorError(f"{key} の要素は空でない文字列にしてください")
    return tuple(value)


# {
# 責務: [ run_pipeline: 段階列を Registry 経由で順に実行し、判定系と変換系を同じ手順で扱う ]
# 処理: [
# 1: 段ごとに処理名で Processor を取得する（未登録はエラー）,
# 2: 健全性を確認し、利用不可なら実行を拒否する,
# 3: 設定を検証する,
# 4: Processor の apply を呼び、種別どおりの結果か確認する,
# 5: 判定系が False で stop_on_fail なら、その段で止める,
# 6: 変換結果を次の段へ渡す
# ]
# 引数: [ payload: 入力ペイロード, steps: 実行する段階列（StepSpec の列）, registry: 処理器の Registry ]
# 戻り値: [ run: 最終ペイロード、各段の記録、停止した段 ]
# エラー: [ ProcessorError: 未登録・利用不可・設定不正・種別と結果の不整合の場合 ]
# 補足: [ 標準Processorを直接参照しない。標準を外しても Registry にある処理だけで成立する ]
# }
def run_pipeline(
    payload: ProcessPayload,
    steps: Sequence[StepSpec],
    registry: ProcessorRegistry,
) -> PipelineRun:
    current = payload
    records: list[StepRecord] = []
    for step in steps:
        if not isinstance(step, StepSpec):
            raise ProcessorError("段階は StepSpec で指定してください")
        processor = registry.get(step.name)
        reason = processor.health_check()
        if reason is not None:
            raise UnavailableProcessorError(f"処理 {step.name!r} は利用できません: {reason}")
        values = validate_settings(processor.settings_schema, step.settings)
        outcome = processor.apply(current, values)
        _check_outcome(processor, current, outcome)
        records.append(StepRecord(name=step.name, verdict=outcome.verdict, detail=outcome.detail))
        current = outcome.payload
        if processor.kind == JUDGE and outcome.verdict is False and step.stop_on_fail:
            return PipelineRun(payload=current, records=tuple(records), stopped_at=step.name)
    return PipelineRun(payload=current, records=tuple(records), stopped_at=None)


# {
# 責務: [ _check_outcome: Processor の結果が種別の約束（判定はペイロード不変、変換は verdict なし）を守っているか確認する ]
# 処理: [
# 1: 結果が StepOutcome か確認する,
# 2: 判定系は verdict が bool で、ペイロードが変わっていないか確認する,
# 3: 変換系は verdict が None か確認する
# ]
# 引数: [ processor: 実行した Processor, before: 実行前のペイロード, outcome: 実行結果 ]
# 戻り値: []
# エラー: [ ProcessorError: 種別と結果が合わない場合 ]
# }
def _check_outcome(processor: Processor, before: ProcessPayload, outcome: StepOutcome) -> None:
    if not isinstance(outcome, StepOutcome) or not isinstance(outcome.payload, ProcessPayload):
        raise ProcessorError(f"処理 {processor.name!r} の結果が StepOutcome ではありません")
    if processor.kind == JUDGE:
        if not isinstance(outcome.verdict, bool):
            raise ProcessorError(f"判定系 {processor.name!r} は bool の verdict を返してください")
        if outcome.payload != before:
            raise ProcessorError(f"判定系 {processor.name!r} はペイロードを変更できません")
        return
    if outcome.verdict is not None:
        raise ProcessorError(f"変換系 {processor.name!r} は verdict を返せません")


__all__ = [
    "JUDGE",
    "PROCESSOR_KINDS",
    "PipelineRun",
    "ProcessPayload",
    "Processor",
    "ProcessorError",
    "ProcessorRegistry",
    "ProcessorStatus",
    "SETTING_TYPES",
    "StepOutcome",
    "StepRecord",
    "StepSpec",
    "TRANSFORM",
    "UnavailableProcessorError",
    "UnknownProcessorError",
    "run_pipeline",
    "validate_settings",
]
