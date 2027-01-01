"""Resolve Random Image generation settings once for each image."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from typing import Any

from .generation_parameter_specs import (
    ParameterRegistry,
    ParameterSpec,
    default_parameter_registry,
    select_scalar,
    validate_options,
    validate_resolution,
)
from src.comfyui_support_tools.shared.contracts.resolved_generation_parameters import (
    ResolvedGenerationParameters,
    ResolvedParameterSet,
)
from src.comfyui_support_tools.shared.resolved_parameter_set import (
    ParameterValue,
    ResolvedParameterSet as SharedResolvedParameterSet,
)


# {
# 責務: [ GenerationParameterResolver: Registryで宣言された生成設定を型付きの確定値へ解決する ]
# フィールド: [ _random: 乱数源（random.Random互換）, _registry: 解決対象のParameterRegistry ]
# }
class GenerationParameterResolver:
    """Resolve Registry-declared generation settings into typed values."""

    # {
    #   責務: [__init__: 乱数源とパラメータRegistryを受け取り、resolverを準備する]
    #   処理: [
    #     1: 乱数源が無ければSystemRandomを使う
    #     2: Registryが無ければ共通の既定Registryを使う
    #   ]
    #   引数: [
    #     random_source: random.Random互換の乱数源（省略可）,
    #     registry: 解決対象のParameterRegistry（省略可）
    #   ]
    #   戻り値: [None: 初期化のみ行う]
    # }
    def __init__(
        self, random_source: Any | None = None, registry: ParameterRegistry | None = None
    ) -> None:
        self._random = random_source or random.SystemRandom()
        self._registry = registry or default_parameter_registry()

    # {
    #   責務: [resolve: 共通4項目を確定し、型付きの ResolvedGenerationParameters を作る]
    #   処理: [
    #     1: configurationがmappingか確認する
    #     2: Registry全体を解決して ResolvedParameterSet を得る
    #     3: 共通4項目だけを型付きの結果へ詰める
    #   ]
    #   引数: [self: resolver, configuration: GUI非依存の候補設定]
    #   戻り値: [ResolvedGenerationParameters: バックエンドへ渡す確定値]
    #   エラー: [ValueError: 設定の形式や値が不正な場合]
    # }
    def resolve(self, configuration: Mapping[str, Any]) -> ResolvedGenerationParameters:
        values = self.resolve_parameters(configuration).values
        resolution = values["resolution"]
        return ResolvedGenerationParameters(
            values["cfg"],
            values["steps"],
            resolution["width"],
            resolution["height"],
            values["sampler"],
        )

    # {
    #   責務: [resolve_set: Registry全体の確定値を種類・由来つきの ResolvedParameterSet にする]
    #   処理: [
    #     1: resolve_parameters で全specの確定値を得る
    #     2: 設定キーに値があれば由来を configuration、無ければ default にする
    #     3: resolution の width / height を [width, height] の組へ変換する
    #     4: specの value_type を種類名にして ParameterValue を作り組にまとめる
    #   ]
    #   引数: [self: resolver, configuration: GUI非依存の候補設定]
    #   戻り値: [SharedResolvedParameterSet: 名前順の値・種類・由来を持つ組（to_dictで保存可能）]
    #   エラー: [ValueError: 設定の形式や値が不正な場合、または値が保存可能な形でない場合]
    # }
    def resolve_set(self, configuration: Mapping[str, Any]) -> SharedResolvedParameterSet:
        resolved = self.resolve_parameters(configuration)
        specs_by_key = {spec.key: spec for spec in self._registry.specs()}
        items: dict[str, ParameterValue] = {}
        for key, value in resolved.values.items():
            spec = specs_by_key[key]
            if spec.value_type == "resolution":
                value = (value["width"], value["height"])
            source = "configuration" if configuration.get(key) is not None else "default"
            items[key] = ParameterValue(value=value, kind=spec.value_type, source=source)
        return SharedResolvedParameterSet(items=items)

    # {
    #   責務: [resolve_parameters: Registry内の全specを解決し、key/valueの確定値を作る]
    #   処理: [
    #     1: configurationがmappingか確認する
    #     2: Registryの登録順に各specを処理する
    #     3: backend固有specは指定backendと一致する場合だけ解決する
    #     4: 設定が無い場合は既定値を使い、既定値も無ければ省略可否で扱う
    #     5: 検証と strategy選択を行い、型に合わせて確定値にする
    #   ]
    #   引数: [
    #     self: resolver,
    #     configuration: 設定のmapping,
    #     backend: 解決対象のbackend識別子（共通のみなら None）
    #   ]
    #   戻り値: [ResolvedParameterSet: キーごとの確定値と型情報]
    #   エラー: [ValueError: 設定の形式や値が不正な場合]
    # }
    def resolve_parameters(
        self,
        configuration: Mapping[str, Any],
        backend: str | None = None,
    ) -> ResolvedParameterSet:
        if not isinstance(configuration, Mapping):
            raise ValueError("generation parameter configuration must be an object")
        values: dict[str, object] = {}
        value_types: dict[str, str] = {}
        for spec in self._registry.specs():
            if spec.backend is not None and spec.backend != backend:
                continue
            raw = configuration.get(spec.key)
            if raw is None:
                if spec.default is not None:
                    raw = {"mode": "fixed", "value": spec.default}
                elif spec.optional:
                    continue
            validate_options(spec, raw)
            value = select_scalar(spec, raw, self._random)
            values[spec.key] = self._finalize(spec, value)
            value_types[spec.key] = spec.value_type
        return ResolvedParameterSet(values, value_types)

    # {
    #   責務: [_finalize: strategyが選んだ値を型に合わせて検証し、確定値にする]
    #   処理: [
    #     1: number は有限な数値で範囲内か確認し float にする
    #     2: integer は整数で範囲内か確認する
    #     3: text は空でない文字列にして前後の空白を除く
    #     4: resolution は width / height を検証する
    #   ]
    #   引数: [spec: 対象のspec, value: strategyが選んだ未検証の値]
    #   戻り値: [object: 型に合わせて確定した値]
    #   エラー: [ValueError: 型や範囲が合わない場合]
    # }
    @staticmethod
    def _finalize(spec: ParameterSpec, value: Any) -> object:
        name = spec.name
        if spec.value_type == "number":
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"{name} must resolve to a finite number")
            if not spec.minimum <= value <= spec.maximum:
                raise ValueError(f"{name} must be between {spec.minimum} and {spec.maximum}")
            return float(value)
        if spec.value_type == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must resolve to an integer")
            if not spec.minimum <= value <= spec.maximum:
                raise ValueError(f"{name} must be between {spec.minimum} and {spec.maximum}")
            return value
        if spec.value_type == "text":
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must resolve to non-empty text")
            return value.strip()
        return validate_resolution(value)
