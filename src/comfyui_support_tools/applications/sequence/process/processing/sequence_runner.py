"""Run registered commands in order without importing GUI or backend modules."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from comfyui_support_tools.shared.contracts.sequence_contracts import (
    FailurePolicy,
    SequenceDefinition,
    SequenceRunResult,
    SequenceStepResult,
)
from comfyui_support_tools.shared.run_recorder import RunRecorder


Command = Callable[[Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]]


class SequenceRunner:
    """Resolve explicit context references and execute commands sequentially."""

    def __init__(self, commands: Mapping[str, Command]) -> None:
        self._commands = dict(commands)

    # {
    # 責務: [ run: 登録されたコマンドを順に実行し、結果と（指定があれば）実行記録を作る ]
    # 処理: [ 1: 文脈を複製する, 2: 各ステップを解決して実行し成否を記録する, 3: 失敗方針に従って後続を飛ばす ]
    # 引数: [ definition: 実行する系列, initial_context: 初期の文脈（省略可）, recorder: 実行記録器（省略可） ]
    # 戻り値: [ result: 系列の実行結果 ]
    # 副作用: [ recorderが指定されていれば判断・失敗を追記する。終了はしない（呼び出し側が終える） ]
    # エラー: [ 個々のステップの失敗は結果の状態として返し、例外にはしない ]
    # }
    def run(
        self,
        definition: SequenceDefinition,
        initial_context: Mapping[str, Any] | None = None,
        recorder: RunRecorder | None = None,
    ) -> SequenceRunResult:
        context = dict(initial_context or {})
        results: list[SequenceStepResult] = []
        failed = False
        stopped = False

        for step in definition.steps:
            if stopped:
                results.append(SequenceStepResult(step.id, step.command, "skipped"))
                self._note(recorder, f"{step.id}:{step.command}:skipped")
                continue
            resolved_inputs: dict[str, Any] = {}
            try:
                resolved_inputs = self._resolve(step.inputs, context)
                command = self._commands[step.command]
                outputs = command(
                    MappingProxyType(resolved_inputs), MappingProxyType(dict(context))
                )
                if not isinstance(outputs, Mapping):
                    raise TypeError("command output must be a mapping")
                copied_outputs = dict(outputs)
                context[step.id] = copied_outputs
                results.append(
                    SequenceStepResult(
                        step.id, step.command, "done", resolved_inputs, copied_outputs
                    )
                )
                self._note(recorder, f"{step.id}:{step.command}:done")
            except Exception as error:  # Step failures become structured run results.
                failed = True
                message = f"{type(error).__name__}: {error}"
                results.append(
                    SequenceStepResult(
                        step.id,
                        step.command,
                        "error",
                        inputs=resolved_inputs,
                        error=message,
                    )
                )
                self._note(recorder, f"{step.id}:{step.command}:error", message)
                stopped = definition.failure_policy is FailurePolicy.STOP

        state = "error" if failed else "done"
        return SequenceRunResult(
            definition.name,
            state,
            tuple(results),
            MappingProxyType(context),
        )

    # {
    # 責務: [ _note: 1ステップの結果を実行記録へ残す ]
    # 処理: [ 1: 記録器がなければ何もしない, 2: 判断として結果を追記する, 3: 失敗内容があれば失敗としても追記する ]
    # 引数: [ recorder: 実行記録器（省略可）, decision: 「ステップ:コマンド:状態」の文字列, error: 失敗の内容（省略可） ]
    # 戻り値: []
    # 副作用: [ 実行記録に判断と失敗を追記する ]
    # }
    @staticmethod
    def _note(recorder: RunRecorder | None, decision: str, error: str = "") -> None:
        if recorder is None:
            return
        recorder.add_decision(decision)
        if error:
            recorder.add_error(error)

    @classmethod
    def _resolve(cls, value: Any, context: Mapping[str, Any]) -> Any:
        if isinstance(value, dict):
            if set(value) == {"$ref"}:
                return cls._lookup(str(value["$ref"]), context)
            return {key: cls._resolve(item, context) for key, item in value.items()}
        if isinstance(value, list):
            return [cls._resolve(item, context) for item in value]
        return value

    @staticmethod
    def _lookup(reference: str, context: Mapping[str, Any]) -> Any:
        parts = reference.split(".")
        if len(parts) < 2 or parts[0] != "context":
            raise ValueError(f"invalid context reference: {reference}")
        value: Any = context
        for part in parts[1:]:
            if not isinstance(value, Mapping) or part not in value:
                raise KeyError(f"context reference not found: {reference}")
            value = value[part]
        return value
