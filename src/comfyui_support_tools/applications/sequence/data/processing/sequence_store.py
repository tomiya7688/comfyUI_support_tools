"""Persist versioned sequence definitions as JSON files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy
from comfyui_support_tools.shared.contracts.sequence_contracts import (
    FailurePolicy,
    SequenceDefinition,
    SequenceStep,
)


# {
# 責務: [ SequenceStore: 系列定義をバージョン付きJSONファイルとして読み書きする ]
# フィールド: [ _directory: 系列定義JSONを置くディレクトリ ]
# 処理: [ 1: 系列名から保存先ファイル名を決める, 2: 定義をJSONへ変換して原子的に保存する, 3: 系列名からJSONを読み、系列定義へ戻す ]
# }
class SequenceStore:
    """Read and atomically write user-authored sequence definitions."""

    # {
    # 責務: [ __init__: 保存先ディレクトリを設定する ]
    # 処理: [ 1: 与えられたパスをPathにする, 2: 保存先として保持する ]
    # 引数: [ directory: 系列定義JSONを置くディレクトリ（strまたはPath） ]
    # 戻り値: []
    # }
    def __init__(self, directory: str | Path) -> None:
        self._directory = Path(directory)

    # {
    # 責務: [ save: 系列定義を同名のJSONファイルへ原子的に保存する ]
    # 処理: [ 1: 出力先のファイル名を決める, 2: JSONの本文をUTF-8にする, 3: 共通の原子的な書込みで置き換える ]
    # 引数: [ definition: 保存する系列定義 ]
    # 戻り値: [ target: 保存先のパス ]
    # 副作用: [ 保存先のファイルを作成または置き換える ]
    # エラー: [ ValueError: 名前からファイル名が作れない時 / OSError: 書込みに失敗した時 ]
    # 補足: [ 系列の編集保存は意図的に上書きする（OVERWRITE）。途中で失敗しても完成名に不完全なJSONは残さない ]
    # }
    def save(self, definition: SequenceDefinition) -> Path:
        target = self._path_for(definition.name)
        payload = json.dumps(self._to_data(definition), ensure_ascii=False, indent=2) + "\n"
        ref = atomic_write_bytes(target, payload.encode("utf-8"), policy=ConflictPolicy.OVERWRITE)
        return ref.path

    # {
    # 責務: [ load: 系列名に対応するJSONファイルを読み、系列定義を返す ]
    # 処理: [ 1: 系列名から保存先パスを決める, 2: UTF-8でJSONを読む, 3: 系列定義へ変換する ]
    # 引数: [ name: 系列名 ]
    # 戻り値: [ definition: 読み込んだ系列定義 ]
    # エラー: [ ValueError: 系列名が不正、またはJSONの形式が不正な時, OSError: ファイルを読めない時 ]
    # }
    def load(self, name: str) -> SequenceDefinition:
        with self._path_for(name).open("r", encoding="utf-8") as stream:
            data = json.load(stream)
        return self._from_data(data)

    # {
    # 責務: [ _path_for: 系列名から保存先JSONのパスを作る ]
    # 処理: [ 1: 空白と記号を_に置き換える, 2: 前後の.と_を除く, 3: 空ならValueErrorにする, 4: ディレクトリ配下の<名前>.jsonを返す ]
    # 引数: [ name: 系列名 ]
    # 戻り値: [ path: 保存先パス ]
    # エラー: [ ValueError: 系列名からファイル名が作れない時 ]
    # }
    def _path_for(self, name: str) -> Path:
        slug = re.sub(r"[^\w.-]+", "_", name.strip(), flags=re.UNICODE).strip("._")
        if not slug:
            raise ValueError("sequence name does not produce a valid filename")
        return self._directory / f"{slug}.json"

    # {
    # 責務: [ _to_data: 系列定義を保存用のdictへ変換する ]
    # 処理: [ 1: version・name・failure_policyを写す, 2: 各ステップのid・command・inputsを写す ]
    # 引数: [ definition: 変換する系列定義 ]
    # 戻り値: [ data: JSON保存用のdict ]
    # }
    @staticmethod
    def _to_data(definition: SequenceDefinition) -> dict[str, Any]:
        return {
            "version": definition.version,
            "name": definition.name,
            "failure_policy": definition.failure_policy.value,
            "steps": [
                {"id": step.id, "command": step.command, "inputs": step.inputs}
                for step in definition.steps
            ],
        }

    # {
    # 責務: [ _from_data: JSONから読んだ値を系列定義へ変換する ]
    # 処理: [ 1: 全体がobjectでstepsがlistか確認する, 2: 各ステップがobjectでinputsがobjectか確認する, 3: 既定値を補って系列定義を作る ]
    # 引数: [ data: JSONから読んだ値 ]
    # 戻り値: [ definition: 変換した系列定義 ]
    # エラー: [ ValueError: 形式が不正な時、またはfailure_policyが未知の時 ]
    # }
    @staticmethod
    def _from_data(data: Any) -> SequenceDefinition:
        if not isinstance(data, dict):
            raise ValueError("sequence definition must be a JSON object")
        steps = data.get("steps")
        if not isinstance(steps, list):
            raise ValueError("sequence steps must be a JSON array")
        parsed_steps = []
        for item in steps:
            if not isinstance(item, dict):
                raise ValueError("each sequence step must be a JSON object")
            inputs = item.get("inputs", {})
            if not isinstance(inputs, dict):
                raise ValueError("step inputs must be a JSON object")
            parsed_steps.append(
                SequenceStep(
                    id=str(item.get("id", "")),
                    command=str(item.get("command", "")),
                    inputs=inputs,
                )
            )
        return SequenceDefinition(
            name=str(data.get("name", "")),
            steps=tuple(parsed_steps),
            failure_policy=FailurePolicy(data.get("failure_policy", "stop")),
            version=int(data.get("version", 1)),
        )
