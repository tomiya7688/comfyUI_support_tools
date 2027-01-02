from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum


# {
#   責務: [CapabilityKind: LLM backendが提供しうるCapabilityの種別を表す]
#   フィールド: [chat, completion, structured_output, streaming, model_discovery, model_load, cancellation]
# }
class CapabilityKind(str, Enum):
    CHAT = "chat"
    COMPLETION = "completion"
    STRUCTURED_OUTPUT = "structured_output"
    STREAMING = "streaming"
    MODEL_DISCOVERY = "model_discovery"
    MODEL_LOAD = "model_load"
    CANCELLATION = "cancellation"


# {
#   責務: [_normalize_names: 名前集合を空でない文字列のfrozensetへ正規化する]
#   処理: [1: 単独の文字列を反復されないよう拒否する, 2: 各要素が空でない文字列か検証する, 3: 前後空白を除いてfrozensetにまとめる]
#   引数: [names: 入力または出力形式名の反復可能オブジェクト（単独の文字列は不可）]
#   戻り値: [frozenset[str]: 正規化済みの名前集合]
#   エラー: [ValueError: 単独の文字列、文字列でない要素、または空の名前が含まれる場合]
# }
def _normalize_names(names: Iterable[str]) -> frozenset[str]:
    # 文字列は反復すると1文字ずつの集合になり誤った宣言が通るため、名前の集合としては拒否する
    if isinstance(names, str):
        raise ValueError("形式名は文字列ではなく名前の集合（list/tuple/set等）で指定してください")
    normalized: set[str] = set()
    for name in names:
        # 文字列以外や空の形式名は宣言の誤りとして拒否する
        if not isinstance(name, str) or not name.strip():
            raise ValueError("形式名は空でない文字列で指定してください")
        normalized.add(name.strip())
    return frozenset(normalized)


# {
#   責務: [_normalize_constraints: 数値制約を名前順の不変タプルへ正規化する]
#   処理: [1: 名前が空でない文字列か検証する, 2: 前後空白を除いた名前の重複を拒否する, 3: 値が0以上の整数（bool除く）か検証する, 4: 名前順に並べたタプルを返す]
#   引数: [constraints: 制約名から数値へのMapping]
#   戻り値: [tuple[tuple[str, int], ...]: 名前順の(制約名, 値)の組]
#   エラー: [ValueError: 名前が不正、strip後に同名が重複、または値が0以上の整数でない場合]
# }
def _normalize_constraints(constraints: Mapping[str, int]) -> tuple[tuple[str, int], ...]:
    items: list[tuple[str, int]] = []
    seen_names: set[str] = set()
    for name, value in constraints.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("制約名は空でない文字列で指定してください")
        stripped = name.strip()
        # "a" と " a" のように前後空白を除くと同名になる制約は、宣言の重複として拒否する
        if stripped in seen_names:
            raise ValueError(f"制約名 {stripped} が重複しています")
        seen_names.add(stripped)
        # bool は int の部分型だが、制約値としては数値ではないため拒否する
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"制約 {name} は0以上の整数で指定してください")
        items.append((stripped, value))
    return tuple(sorted(items))


# {
#   責務: [CapabilityDeclaration: backendが宣言する1つのCapabilityの種別・入力・出力・制約を保持する]
#   フィールド: [
#     kind: Capability種別
#     inputs: 受け付ける入力形式名の集合
#     outputs: 返す出力形式名の集合
#     constraints: 数値制約名と宣言値の名前順タプル（例: context_length）
#   ]
#   処理: [1: kindをCapabilityKindへ変換して検証する, 2: 入出力を不変集合へ正規化する, 3: 制約値を検証して名前順に保持する]
#   引数: [
#     kind: Capability種別（CapabilityKindまたは対応する文字列）
#     inputs: 入力形式名の反復可能オブジェクト
#     outputs: 出力形式名の反復可能オブジェクト
#     constraints: 制約名から宣言値へのMapping
#   ]
#   戻り値: []
#   エラー: [ValueError: 未知のkind、または入出力名・制約値が不正な場合]
# }
@dataclass(frozen=True)
class CapabilityDeclaration:
    kind: CapabilityKind
    inputs: frozenset[str] = field(default_factory=frozenset)
    outputs: frozenset[str] = field(default_factory=frozenset)
    constraints: tuple[tuple[str, int], ...] = field(default_factory=tuple)

    # {
    #   責務: [__post_init__: 宣言値を正規化して不変な形で保持する]
    #   処理: [1: kindを検証する, 2: 入出力を正規化する, 3: 制約を正規化する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 宣言値が不正な場合]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", CapabilityKind(self.kind))
        object.__setattr__(self, "inputs", _normalize_names(self.inputs))
        object.__setattr__(self, "outputs", _normalize_names(self.outputs))
        object.__setattr__(self, "constraints", _normalize_constraints(dict(self.constraints)))

    # {
    #   責務: [constraint_value: 指定制約の宣言値を返す]
    #   処理: [1: 制約名で宣言値を探す, 2: 見つからなければNoneを返す]
    #   引数: [name: 制約名]
    #   戻り値: [int | None: 宣言値。未宣言の場合None]
    # }
    def constraint_value(self, name: str) -> int | None:
        for key, value in self.constraints:
            if key == name:
                return value
        return None


# {
#   責務: [CapabilityRequirement: 利用側が要求するCapabilityの種別・入出力・最低制約を保持する]
#   フィールド: [
#     kind: 要求するCapability種別
#     required_inputs: 必須の入力形式名集合
#     required_outputs: 必須の出力形式名集合
#     min_constraints: 制約名と要求する最低値の名前順タプル
#   ]
#   処理: [1: kindをCapabilityKindへ変換して検証する, 2: 入出力を不変集合へ正規化する, 3: 最低制約を検証して名前順に保持する]
#   引数: [
#     kind: 要求するCapability種別
#     required_inputs: 必須入力形式名の反復可能オブジェクト
#     required_outputs: 必須出力形式名の反復可能オブジェクト
#     min_constraints: 制約名から要求最低値へのMapping
#   ]
#   戻り値: []
#   エラー: [ValueError: 未知のkind、または入出力名・制約値が不正な場合]
# }
@dataclass(frozen=True)
class CapabilityRequirement:
    kind: CapabilityKind
    required_inputs: frozenset[str] = field(default_factory=frozenset)
    required_outputs: frozenset[str] = field(default_factory=frozenset)
    min_constraints: tuple[tuple[str, int], ...] = field(default_factory=tuple)

    # {
    #   責務: [__post_init__: 要求値を正規化して不変な形で保持する]
    #   処理: [1: kindを検証する, 2: 必須入出力を正規化する, 3: 最低制約を正規化する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 要求値が不正な場合]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", CapabilityKind(self.kind))
        object.__setattr__(self, "required_inputs", _normalize_names(self.required_inputs))
        object.__setattr__(self, "required_outputs", _normalize_names(self.required_outputs))
        object.__setattr__(
            self, "min_constraints", _normalize_constraints(dict(self.min_constraints))
        )
