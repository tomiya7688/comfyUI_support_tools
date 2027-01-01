"""Serializable contracts for GUI-independent, ordered command sequences."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


# {
# 責務: [ FailurePolicy: 手順が失敗した後の扱いを表す列挙 ]
# フィールド: [ STOP: 失敗時に以降の手順を実行しない, CONTINUE: 失敗しても以降の手順を続行する ]
# }
class FailurePolicy(str, Enum):
    STOP = "stop"
    CONTINUE = "continue"


# {
# 責務: [ SequenceStep: 名前付きコマンド1件と、JSON互換の入力bindingを保持する ]
# フィールド: [ id: 手順id, command: コマンド名, inputs: JSON互換の入力 ]
# }
@dataclass(frozen=True)
class SequenceStep:
    """One named command invocation and its JSON-compatible input bindings."""

    id: str
    command: str
    inputs: Mapping[str, Any] = field(default_factory=dict)


# {
# 責務: [ SequenceDefinition: 失敗時の扱いを明示した順序付き手順列の定義を保持し検証する ]
# フィールド: [ name: 定義名, steps: 手順列, failure_policy: 失敗時の扱い, version: 定義版（現在は1のみ） ]
# }
@dataclass(frozen=True)
class SequenceDefinition:
    """An ordered sequence with explicit behavior after a command fails."""

    name: str
    steps: tuple[SequenceStep, ...]
    failure_policy: FailurePolicy = FailurePolicy.STOP
    version: int = 1

    # {
    # 責務: [ __post_init__: 手順定義の整合性を生成直後に検証する ]
    # 処理: [ 1: 定義名が空白でないか確認する, 2: versionが1か確認する, 3: failure_policyをFailurePolicyへ変換する, 4: 手順idが空でなく重複しないか確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None: 不正な場合はValueErrorを送出する ]
    # }
    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("sequence name must not be empty")
        if self.version != 1:
            raise ValueError(f"unsupported sequence version: {self.version}")
        if not isinstance(self.failure_policy, FailurePolicy):
            object.__setattr__(self, "failure_policy", FailurePolicy(self.failure_policy))
        ids = [step.id for step in self.steps]
        if any(not value.strip() for value in ids):
            raise ValueError("step id must not be empty")
        if len(ids) != len(set(ids)):
            raise ValueError("step ids must be unique")
        if any(not step.command.strip() for step in self.steps):
            raise ValueError("step command must not be empty")

    # {
    # 責務: [ __post_init__: 手順定義の整合性を生成直後に検証する ]
    # 処理: [ 1: 定義名が空白でないか確認する, 2: versionが1か確認する, 3: failure_policyをFailurePolicyへ変換する, 4: 手順idが空でなく重複しないか確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None: 不正な場合はValueErrorを送出する ]
    # 注記: [ 同名の定義が上にあり、Python上はこちらが有効になる（処理内容は同一） ]
    # }
    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("sequence name must not be empty")
        if self.version != 1:
            raise ValueError(f"unsupported sequence version: {self.version}")
        if not isinstance(self.failure_policy, FailurePolicy):
            object.__setattr__(self, "failure_policy", FailurePolicy(self.failure_policy))
        ids = [step.id for step in self.steps]
        if any(not value.strip() for value in ids):
            raise ValueError("step id must not be empty")
        if len(ids) != len(set(ids)):
            raise ValueError("step ids must be unique")
        if any(not step.command.strip() for step in self.steps):
            raise ValueError("step command must not be empty")


# {
# 責務: [ SequenceStepResult: 手順1件の実行結果を保持する ]
# フィールド: [ step_id: 手順id, command: コマンド名, state: 実行状態, inputs: 入力, outputs: 出力, error: エラー文 ]
# }
@dataclass(frozen=True)
class SequenceStepResult:
    step_id: str
    command: str
    state: str
    inputs: Mapping[str, Any] = field(default_factory=dict)
    outputs: Mapping[str, Any] = field(default_factory=dict)
    error: str = ""


# {
# 責務: [ SequenceRunResult: 手順列全体の実行結果を保持する ]
# フィールド: [ sequence_name: 定義名, state: 全体の実行状態, steps: 手順ごとの結果, context: 実行文脈 ]
# }
@dataclass(frozen=True)
class SequenceRunResult:
    sequence_name: str
    state: str
    steps: tuple[SequenceStepResult, ...]
    context: Mapping[str, Any] = field(default_factory=dict)
