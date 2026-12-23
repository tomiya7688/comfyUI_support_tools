"""生成後処理パイプラインの実行計画（処理器のON/OFF・段階順・依存関係の検証）。

処理器定義の列から、有効な処理器だけを段階順（同段階は定義順）に並べた計画を作る純粋ロジック。
実画像の処理や処理器の実行は行わず、生成本体・UI・既存の後処理呼び出しにも依存しない。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .processor_types import (
    STAGE_DETECTION,
    STAGE_INSPECTION,
    STAGE_ORDER,
    STAGE_OUTPUT,
    STAGE_TRANSFORM,
    ProcessorSpec,
)

# 既定の処理器名。特定の機能（Random Image など）に固定しない共通名を使う。
PROCESSOR_FAILURE_INSPECTOR = "failure_inspector"
PROCESSOR_NSFW_DETECTOR = "nsfw_detector"
PROCESSOR_MOSAIC = "mosaic"
PROCESSOR_FORMAT_SAVE = "format_save"


# {
#   責務: [PipelinePlan: 実行する処理器の順序と、OFFで除外した処理器名を表す]
#   フィールド: [
#     steps: 実行順に並べた有効な処理器定義（ProcessorSpec）
#     disabled: OFFのため計画から除いた処理器名（定義順）
#   ]
#   処理: [
#     1: 実行順の処理器名を返す
#     2: 計画をログ・metadata用の辞書へ変換する
#   ]
#   補足: [PipelinePlan は build_plan で作る。直接組み立てた場合は段階順や依存の検証を行わない]
# }
@dataclass(frozen=True)
class PipelinePlan:
    steps: tuple[ProcessorSpec, ...] = field(default_factory=tuple)
    disabled: tuple[str, ...] = field(default_factory=tuple)

    # {
    #   責務: [step_names: 実行順の処理器名を返す]
    #   処理: [1: stepsから名前を順に取り出す]
    #   引数: []
    #   戻り値: [names: 実行順の処理器名のtuple]
    # }
    @property
    def step_names(self) -> tuple[str, ...]:
        return tuple(step.name for step in self.steps)

    # {
    #   責務: [to_metadata: 実行計画をログ・metadata用の辞書へ変換する]
    #   処理: [1: 各処理器の名前・段階・依存先を詰める, 2: OFFの処理器名を詰める]
    #   引数: []
    #   戻り値: [metadata: JSONへ直列化できる辞書]
    # }
    def to_metadata(self) -> dict[str, Any]:
        return {
            "steps": [
                {"name": step.name, "stage": step.stage, "requires": list(step.requires)}
                for step in self.steps
            ],
            "disabled": list(self.disabled),
        }


# {
#   責務: [build_plan: 処理器定義の列から、検証済みの実行計画を作る]
#   処理: [
#     1: 各要素がProcessorSpecか確認し、処理器名の重複を検出する
#     2: enabledな処理器を段階順（同段階は定義順）に並べる
#     3: OFFの処理器名を記録する
#     4: 有効な処理器の依存先が登録済みかつ有効で、先に実行されることを確認する
#   ]
#   引数: [specs: 処理器定義の列（定義順）]
#   戻り値: [plan: 実行順と除外された処理器名を持つPipelinePlan]
#   エラー: [ValueError: 型が不正、名前が重複、または依存関係が成立しない場合]
# }
def build_plan(specs: Iterable[ProcessorSpec]) -> PipelinePlan:
    spec_list = list(specs)
    seen_names: set[str] = set()
    for spec in spec_list:
        if not isinstance(spec, ProcessorSpec):
            raise ValueError("処理器定義は ProcessorSpec で指定してください")
        if spec.name in seen_names:
            raise ValueError(f"処理器名が重複しています: {spec.name!r}")
        seen_names.add(spec.name)

    enabled = [spec for spec in spec_list if spec.enabled]
    disabled = tuple(spec.name for spec in spec_list if not spec.enabled)
    # sortedは安定ソートなので、同じ段階の処理器は定義順を保つ
    ordered = tuple(sorted(enabled, key=lambda spec: STAGE_ORDER.index(spec.stage)))

    _validate_dependencies(ordered, seen_names)
    return PipelinePlan(steps=ordered, disabled=disabled)


# {
#   責務: [_validate_dependencies: 有効な処理器の依存先が実行順で先に有効になっているか検証する]
#   処理: [
#     1: 依存先が登録済みか確認する
#     2: 依存先が有効（計画に含まれる）か確認する
#     3: 依存先が依存元より前に実行されるか確認する
#   ]
#   引数: [
#     steps: 段階順に並んだ有効な処理器定義
#     registered_names: 有効・無効を含む全処理器名
#   ]
#   戻り値: []
#   エラー: [ValueError: 依存先が未登録・無効・後段の場合]
# }
def _validate_dependencies(steps: tuple[ProcessorSpec, ...], registered_names: set[str]) -> None:
    position = {step.name: index for index, step in enumerate(steps)}
    for step in steps:
        for required_name in step.requires:
            if required_name not in registered_names:
                raise ValueError(f"{step.name} の依存先が登録されていません: {required_name}")
            if required_name not in position:
                raise ValueError(f"{step.name} の依存先が無効になっています: {required_name}")
            if position[required_name] >= position[step.name]:
                raise ValueError(f"{step.name} の依存先が後段にあります: {required_name}")


# {
#   責務: [build_default_specs: 共通の既定処理器定義（破綻隔離・NSFW検出・モザイク・保存）を組み立てる]
#   処理: [
#     1: 処理器ごとのON/OFFを反映した定義を作る
#     2: モザイクがNSFW検出に依存する関係を設定する
#     3: 定義の列を既定の並び（段階順に近い定義順）で返す
#   ]
#   引数: [
#     inspection_enabled: 破綻画像の検査と隔離を行うか
#     nsfw_detection_enabled: NSFW領域の検出を行うか
#     mosaic_enabled: 検出領域へモザイクを適用するか
#     format_save_enabled: 形式変換と保存を行うか
#   ]
#   戻り値: [specs: 既定の処理器定義のlist]
#   エラー: [ValueError: 引数がboolでない場合]
# }
def build_default_specs(
    *,
    inspection_enabled: bool = True,
    nsfw_detection_enabled: bool = True,
    mosaic_enabled: bool = True,
    format_save_enabled: bool = True,
) -> list[ProcessorSpec]:
    return [
        ProcessorSpec(
            name=PROCESSOR_FAILURE_INSPECTOR,
            stage=STAGE_INSPECTION,
            enabled=inspection_enabled,
        ),
        ProcessorSpec(
            name=PROCESSOR_NSFW_DETECTOR,
            stage=STAGE_DETECTION,
            enabled=nsfw_detection_enabled,
        ),
        ProcessorSpec(
            name=PROCESSOR_MOSAIC,
            stage=STAGE_TRANSFORM,
            enabled=mosaic_enabled,
            requires=(PROCESSOR_NSFW_DETECTOR,),
        ),
        ProcessorSpec(
            name=PROCESSOR_FORMAT_SAVE,
            stage=STAGE_OUTPUT,
            enabled=format_save_enabled,
        ),
    ]
