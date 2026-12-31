"""Post Process Pipeline の処理登録簿・プリセット保存読込・選択を扱う純粋モデル。

standard 処理と user-defined 処理を同じ登録簿で混在させ、検証済みの段階列を Preset として
JSON 文字列に保存・復元する。生成ごと・機能ごとのプリセット選択も純粋な規則で解決する。
ファイルI/O、GUI、実行は行わない（実行は post_process_pipeline_run が担当する）。
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from comfyui_support_tools.shared.post_process_pipeline_model import (
    PipelineStage,
    PipelineValidationError,
    validate_pipeline,
)

# 処理の出自として許可する値（組み込みの standard と利用者定義の user）
PROCESSOR_ORIGINS: tuple[str, ...] = ("standard", "user")
# 保存形式のバージョン。読込時に一致しない形式は拒否する
PRESET_FORMAT_VERSION = 1


# {
#   責務: [ProcessorEntry: 登録簿の1件（処理名と出自）を不変の値として表す]
#   フィールド: [
#     name: 処理名（空でない文字列）,
#     origin: 出自（standard / user）
#   ]
#   処理: [生成時に name と origin の内容を検証する]
#   補足: [同じ名前の standard と user の併存は build_registry で拒否する]
# }
@dataclass(frozen=True)
class ProcessorEntry:
    name: str
    origin: str

    # {
    #   責務: [__post_init__: 処理名と出自が許可された値か確認する]
    #   処理: [1: 名前が空でない文字列か確認する, 2: 出自が許可済みか確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [PipelineValidationError: 名前の型・空、または未対応の出自]
    # }
    def __post_init__(self) -> None:
        # 文字列でない名前や空の名前は処理を特定できないため拒否する
        if not isinstance(self.name, str) or not self.name.strip():
            raise PipelineValidationError("処理名は空でない文字列である必要があります")
        # standard と user 以外の出自は実行元を区別できないため拒否する
        if self.origin not in PROCESSOR_ORIGINS:
            raise PipelineValidationError(f"未対応の処理の出自です: {self.origin!r}")


# {
#   責務: [build_registry: 処理登録簿を名前から登録内容への対応として作る]
#   処理: [1: 登録内容を1件ずつ確認する, 2: 同じ処理名が standard と user に併存しないか確認する, 3: 名前から登録内容への辞書を作る]
#   引数: [entries: 登録する処理の列（standard と user の混在可）]
#   戻り値: [registry: 処理名から ProcessorEntry への辞書]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 同じ処理名の重複、または不正な登録内容]
# }
def build_registry(entries: Iterable[ProcessorEntry]) -> dict[str, ProcessorEntry]:
    registry: dict[str, ProcessorEntry] = {}
    for entry in entries:
        if not isinstance(entry, ProcessorEntry):
            raise PipelineValidationError("登録簿には ProcessorEntry のみ登録できます")
        # 同じ名前の処理が2つあると、どちらを実行するか決められないため拒否する
        if entry.name in registry:
            raise PipelineValidationError(f"処理名が重複しています: {entry.name!r}")
        registry[entry.name] = entry
    return registry


# {
#   責務: [Preset: 検証済みの段階列に名前を付けた保存単位を不変の値として表す]
#   フィールド: [
#     name: プリセット名（空でない文字列）,
#     stages: 検証済みの段階列（実行順）
#   ]
#   処理: [生成時に名前の内容を検証する。段階列の検証は make_preset が行う]
#   補足: [登録簿の出自は保存せず、読込時の登録簿から決める]
# }
@dataclass(frozen=True)
class Preset:
    name: str
    stages: tuple[PipelineStage, ...]

    # {
    #   責務: [__post_init__: プリセット名が空でない文字列か確認する]
    #   処理: [1: 名前が文字列で空でないか確認する, 2: 段階列を tuple に揃える]
    #   引数: []
    #   戻り値: []
    #   エラー: [PipelineValidationError: 名前の型・空]
    # }
    def __post_init__(self) -> None:
        # 名前が無いプリセットは選択画面と保存先で区別できないため拒否する
        if not isinstance(self.name, str) or not self.name.strip():
            raise PipelineValidationError("プリセット名は空でない文字列である必要があります")
        object.__setattr__(self, "stages", tuple(self.stages))


# {
#   責務: [make_preset: 段階列を登録簿で検証し、名前付きのプリセットを作る]
#   処理: [1: 登録簿の処理名を既知の名前として段階列を検証する, 2: 検証済みの段階列でプリセットを作る]
#   引数: [
#     name: プリセット名,
#     stages: 段階列（standard と user の混在可）,
#     registry: build_registry で作った処理登録簿
#   ]
#   戻り値: [preset: 検証済みのプリセット]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 未知の処理名、参照の不正、循環、または名前の不正]
# }
def make_preset(
    name: str,
    stages: Iterable[PipelineStage],
    registry: Mapping[str, ProcessorEntry],
) -> Preset:
    ordered = validate_pipeline(stages, registry.keys())
    return Preset(name=name, stages=ordered)


# {
#   責務: [preset_to_json: プリセットを保存用のJSON文字列に変換する]
#   処理: [1: 名前・段階名・条件・参照先を保存形式の辞書にする, 2: バージョン付きのJSON文字列にする]
#   引数: [preset: 保存するプリセット]
#   戻り値: [text: 保存用のJSON文字列（キー順は固定）]
#   副作用: [なし]
#   補足: [出自は保存しない。読込時に登録簿から決める]
# }
def preset_to_json(preset: Preset) -> str:
    payload = {
        "version": PRESET_FORMAT_VERSION,
        "name": preset.name,
        "stages": [
            {
                "name": stage.name,
                "condition": stage.condition,
                "depends_on": list(stage.depends_on),
            }
            for stage in preset.stages
        ],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)


# {
#   責務: [preset_from_json: 保存用のJSON文字列からプリセットを復元し、登録簿で検証する]
#   処理: [
#     1: JSONとして読めるか確認する,
#     2: バージョンと必須キーの型を確認する,
#     3: 段階列を登録簿で検証してプリセットを作る
#   ]
#   引数: [text: 保存用のJSON文字列, registry: build_registry で作った処理登録簿]
#   戻り値: [preset: 検証済みのプリセット]
#   副作用: [なし]
#   エラー: [PipelineValidationError: JSON不正、バージョン違い（真偽値の版も含む）、キーの型違い、または段階列の検証失敗]
# }
def preset_from_json(text: str, registry: Mapping[str, ProcessorEntry]) -> Preset:
    try:
        payload = json.loads(text)
    except (TypeError, json.JSONDecodeError) as error:
        raise PipelineValidationError(f"プリセットのJSONが読めません: {error}") from error
    if not isinstance(payload, dict):
        raise PipelineValidationError("プリセットはJSONオブジェクトである必要があります")
    # Python では True == 1 のため、JSON の true が版1として通らないよう bool を先に拒否する
    version = payload.get("version")
    if isinstance(version, bool) or version != PRESET_FORMAT_VERSION:
        raise PipelineValidationError(
            f"未対応のプリセット形式のバージョンです: {payload.get('version')!r}"
        )
    name = payload.get("name")
    raw_stages = payload.get("stages")
    if not isinstance(raw_stages, list):
        raise PipelineValidationError("プリセットの stages は配列である必要があります")
    stages = [_stage_from_mapping(item) for item in raw_stages]
    return make_preset(name, stages, registry)


# {
#   責務: [_stage_from_mapping: 保存形式の1段階を PipelineStage にする]
#   処理: [1: 段階が辞書か確認する, 2: name・condition・depends_on の型を確認する, 3: PipelineStage を作る]
#   引数: [item: 保存形式の1段階]
#   戻り値: [stage: 生成した PipelineStage]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 段階の形式・型が不正な場合]
# }
def _stage_from_mapping(item: object) -> PipelineStage:
    if not isinstance(item, dict):
        raise PipelineValidationError("段階はJSONオブジェクトである必要があります")
    depends_on = item.get("depends_on", [])
    # 参照先は段階名の配列で保存されるため、配列以外は拒否する
    if not isinstance(depends_on, list):
        raise PipelineValidationError("段階の depends_on は配列である必要があります")
    return PipelineStage(
        name=item.get("name"),
        condition=item.get("condition"),
        depends_on=tuple(depends_on),
    )


# {
#   責務: [resolve_preset: 生成・機能・既定の指定から使うプリセットを1つ決める]
#   処理: [
#     1: 生成ごとの指定（generation:<id>）があればそれを使う,
#     2: 無ければ機能ごとの指定（function:<name>）を使う,
#     3: どちらも無ければ既定のプリセット名を使う,
#     4: 選んだ名前のプリセットを返す
#   ]
#   引数: [
#     bindings: 指定キーからプリセット名への対応,
#     presets: プリセット名からプリセットへの対応,
#     generation_id: 生成の識別子（無ければ None）,
#     function_name: 機能名（無ければ None）,
#     default_name: 既定のプリセット名
#   ]
#   戻り値: [preset: 選ばれたプリセット]
#   副作用: [なし]
#   エラー: [PipelineValidationError: 選んだ名前のプリセットが存在しない場合]
#   補足: [優先順位は 生成 > 機能 > 既定。キーは接頭辞付きで区別する]
# }
def resolve_preset(
    bindings: Mapping[str, str],
    presets: Mapping[str, Preset],
    generation_id: str | None,
    function_name: str | None,
    default_name: str,
) -> Preset:
    candidates: list[str] = []
    if generation_id is not None:
        candidates.append(f"generation:{generation_id}")
    if function_name is not None:
        candidates.append(f"function:{function_name}")
    chosen = default_name
    for key in candidates:
        if key in bindings:
            chosen = bindings[key]
            break
    # 存在しない名前は実行できないため、黙って既定に戻さず拒否する
    if chosen not in presets:
        raise PipelineValidationError(f"選択されたプリセットが存在しません: {chosen!r}")
    return presets[chosen]


__all__ = [
    "PRESET_FORMAT_VERSION",
    "PROCESSOR_ORIGINS",
    "Preset",
    "ProcessorEntry",
    "build_registry",
    "make_preset",
    "preset_from_json",
    "preset_to_json",
    "resolve_preset",
]
