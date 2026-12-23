"""モデル世代と Workflow Preset の登録・検索・部品の不足検査を行う純粋ロジック。

登録時に schema の検証を通し、Preset が未知の世代や未対応の能力を参照しないことを保証する。
ファイルの存在確認は行わず、呼び出し側が渡した利用可能なファイル名の集合と比べるだけにする。
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from .schema import (
    ModelComponent,
    ModelFamilySpec,
    WorkflowPresetError,
    WorkflowPresetSpec,
)


# {
#   責務: [
#     ComponentCheck: Preset の部品検査結果を、不足と未確認に分けて保持する
#   ]
#   フィールド: [
#     missing: 必須なのに利用可能な一覧に無い部品
#     unverified: ファイル名が未確認のため検査できなかった部品
#   ]
#   補足: [
#     実行可否の判定は呼び出し側で行う。unverified が残る場合は実機での確認が必要
#   ]
# }
@dataclass(frozen=True)
class ComponentCheck:
    missing: tuple[ModelComponent, ...]
    unverified: tuple[ModelComponent, ...]


# {
#   責務: [
#     WorkflowPresetRegistry: モデル世代と Preset の定義を登録し、検索と部品検査を提供する
#   ]
#   フィールド: [
#     _families: family から ModelFamilySpec への対応
#     _presets: preset_id から WorkflowPresetSpec への対応
#   ]
#   処理: [
#     1: モデル世代を重複なく登録する
#     2: Preset を既知の世代と能力に照らして検証しながら登録する
#     3: 世代・能力・id で Preset を検索する
#     4: Preset の必須部品を利用可能なファイル名と比べる
#   ]
# }
class WorkflowPresetRegistry:
    # {
    #   責務: [__init__: 空の登録簿を作る]
    #   処理: [
    #     1: モデル世代の空の対応表を作る
    #     2: Preset の空の対応表を作る
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def __init__(self) -> None:
        self._families: dict[str, ModelFamilySpec] = {}
        self._presets: dict[str, WorkflowPresetSpec] = {}

    # {
    #   責務: [register_family: モデル世代を重複なく登録する]
    #   処理: [
    #     1: 同じ family が既に登録されていないか確認する
    #     2: 対応表へ追加する
    #   ]
    #   引数: [
    #     spec: 登録するモデル世代
    #   ]
    #   戻り値: []
    #   副作用: [_families: 新しい世代を追加する]
    #   エラー: [WorkflowPresetError: family が重複している場合]
    # }
    def register_family(self, spec: ModelFamilySpec) -> None:
        if spec.family in self._families:
            raise WorkflowPresetError(f"モデル世代が重複しています: {spec.family}")
        self._families[spec.family] = spec

    # {
    #   責務: [register_preset: Preset を既知の世代と能力に照らして登録する]
    #   処理: [
    #     1: 対象の世代が登録済みか確認する
    #     2: Preset の能力が世代の対応能力の部分集合か確認する
    #     3: preset_id が重複していないか確認する
    #     4: 対応表へ追加する
    #   ]
    #   引数: [
    #     spec: 登録する Preset 定義
    #   ]
    #   戻り値: []
    #   副作用: [_presets: 新しい Preset を追加する]
    #   エラー: [WorkflowPresetError: 未知の世代、未対応の能力、id 重複の場合]
    # }
    def register_preset(self, spec: WorkflowPresetSpec) -> None:
        family = self._families.get(spec.family)
        if family is None:
            raise WorkflowPresetError(f"{spec.preset_id}: 未登録のモデル世代です: {spec.family}")
        unsupported = spec.capabilities - family.capabilities
        if unsupported:
            raise WorkflowPresetError(
                f"{spec.preset_id}: {spec.family} が対応しない能力です: {sorted(unsupported)}"
            )
        if spec.preset_id in self._presets:
            raise WorkflowPresetError(f"Preset id が重複しています: {spec.preset_id}")
        self._presets[spec.preset_id] = spec

    # {
    #   責務: [get_family: 登録済みのモデル世代を取得する]
    #   処理: [
    #     1: family で対応表を引く
    #     2: 無ければ未登録として報告する
    #   ]
    #   引数: [
    #     family: 取得するモデル世代の識別子
    #   ]
    #   戻り値: [
    #     spec: 登録済みのモデル世代
    #   ]
    #   エラー: [WorkflowPresetError: 未登録の family の場合]
    # }
    def get_family(self, family: str) -> ModelFamilySpec:
        spec = self._families.get(family)
        if spec is None:
            raise WorkflowPresetError(f"未登録のモデル世代です: {family}")
        return spec

    # {
    #   責務: [get_preset: 登録済みの Preset を取得する]
    #   処理: [
    #     1: preset_id で対応表を引く
    #     2: 無ければ未登録として報告する
    #   ]
    #   引数: [
    #     preset_id: 取得する Preset の識別子
    #   ]
    #   戻り値: [
    #     spec: 登録済みの Preset 定義
    #   ]
    #   エラー: [WorkflowPresetError: 未登録の preset_id の場合]
    # }
    def get_preset(self, preset_id: str) -> WorkflowPresetSpec:
        spec = self._presets.get(preset_id)
        if spec is None:
            raise WorkflowPresetError(f"未登録の Preset です: {preset_id}")
        return spec

    # {
    #   責務: [list_presets: 条件に合う Preset を id の昇順で返す]
    #   処理: [
    #     1: family が指定されていれば一致するものに絞る
    #     2: capability が指定されていれば能力を持つものに絞る
    #     3: preset_id の昇順に並べて返す
    #   ]
    #   引数: [
    #     family: 絞り込むモデル世代（None なら絞らない）
    #     capability: 絞り込む能力（None なら絞らない）
    #   ]
    #   戻り値: [
    #     presets: 条件に合う Preset 定義の tuple
    #   ]
    # }
    def list_presets(
        self, family: str | None = None, capability: str | None = None
    ) -> tuple[WorkflowPresetSpec, ...]:
        selected = [
            spec
            for spec in self._presets.values()
            if (family is None or spec.family == family)
            and (capability is None or capability in spec.capabilities)
        ]
        return tuple(sorted(selected, key=lambda spec: spec.preset_id))

    # {
    #   責務: [find_missing_components: Preset の必須部品のうち利用可能なファイル名に無いものを報告する]
    #   処理: [
    #     1: 対象の Preset を取得する
    #     2: ファイル名が未確認の部品を unverified に分ける
    #     3: 必須で、利用可能な一覧に無い部品を missing に分ける
    #   ]
    #   引数: [
    #     preset_id: 検査する Preset の識別子
    #     available_filenames: 利用可能なモデル部品のファイル名の集合
    #   ]
    #   戻り値: [
    #     check: 不足と未確認の部品を分けた検査結果
    #   ]
    #   エラー: [WorkflowPresetError: 未登録の preset_id の場合]
    # }
    def find_missing_components(
        self, preset_id: str, available_filenames: Collection[str]
    ) -> ComponentCheck:
        spec = self.get_preset(preset_id)
        available = set(available_filenames)
        missing: list[ModelComponent] = []
        unverified: list[ModelComponent] = []
        for component in spec.components:
            if component.filename is None:
                unverified.append(component)
            elif component.required and component.filename not in available:
                missing.append(component)
        return ComponentCheck(missing=tuple(missing), unverified=tuple(unverified))
