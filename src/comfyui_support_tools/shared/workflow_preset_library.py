from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# 同梱する標準プリセットのJSONファイル（リポジトリ直下の presets/workflow_presets/）
BUNDLED_PRESET_PATH = (
    Path(__file__).resolve().parents[3] / "presets" / "workflow_presets" / "standard_presets.json"
)
# プリセットJSONの最上位キー（プリセットの配列を入れる）
_PRESETS_KEY = "presets"
# 各プリセットで必須のキー
_REQUIRED_KEYS: tuple[str, ...] = ("id", "purpose", "required_nodes", "required_parameters")


# {
# 責務: [ WorkflowPresetError: プリセットの読込・検証に失敗したことを表す例外 ]
# フィールド: [ なし ]
# 補足: [ ValueErrorを継承する。呼び出し元は1つの例外型で失敗を扱える ]
# }
class WorkflowPresetError(ValueError):
    pass


# {
# 責務: [ WorkflowPreset: 用途別の標準ComfyUI workflowプリセットの定義を不変に保持する ]
# フィールド: [ id: プリセット内で一意の識別子, purpose: 用途の説明（検索キー）, required_nodes: 必要なComfyUIノード種別の一覧, required_parameters: 利用者が指定すべき必須パラメータ名の一覧 ]
# 処理: [ 1: 生成時に各フィールドの型と空文字でないことを検証する ]
# 補足: [ 実行やComfyUIへの接続は行わない。定義の保持と検証だけを担当する ]
# }
@dataclass(frozen=True)
class WorkflowPreset:
    id: str
    purpose: str
    required_nodes: tuple[str, ...]
    required_parameters: tuple[str, ...]

    # {
    # 責務: [ __post_init__: 生成直後のプリセット定義が有効かを検証する ]
    # 処理: [ 1: idと用途が空でない文字列かを確認する, 2: 必要ノードと必須パラメータが空でない文字列の並びかを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ WorkflowPresetError: 文字列でない値や空文字が含まれる場合 ]
    # }
    def __post_init__(self) -> None:
        _require_text(self.id, "id")
        _require_text(self.purpose, "purpose")
        _require_text_list(self.required_nodes, "required_nodes")
        _require_text_list(self.required_parameters, "required_parameters")


# {
# 責務: [ _require_text: 値が空でない文字列かを検証する ]
# 処理: [ 1: 文字列かを確認する, 2: 前後の空白を除いて空でないかを確認する ]
# 引数: [ value: 検証する値, field_name: エラー文に出す項目名 ]
# 戻り値: [ なし ]
# エラー: [ WorkflowPresetError: 文字列でない、または空の場合 ]
# }
def _require_text(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise WorkflowPresetError(f"{field_name}は空でない文字列で指定してください: {value!r}")


# {
# 責務: [ _require_text_list: 値が空でない文字列の並び（list/tuple）かを検証する ]
# 処理: [ 1: list/tupleかを確認する, 2: 各要素を_require_textで検証する ]
# 引数: [ value: 検証する値, field_name: エラー文に出す項目名 ]
# 戻り値: [ なし ]
# エラー: [ WorkflowPresetError: 並びでない、または要素が不正な場合 ]
# }
def _require_text_list(value: Any, field_name: str) -> None:
    if not isinstance(value, (list, tuple)):
        raise WorkflowPresetError(f"{field_name}は文字列の配列で指定してください")
    for item in value:
        _require_text(item, field_name)


# {
# 責務: [ _as_tuple: JSON配列（list）をtupleへ変換し、それ以外の値はそのまま返す ]
# 処理: [ 1: listならtupleに変換する, 2: それ以外は変更せず返す ]
# 引数: [ value: 変換する値 ]
# 戻り値: [ tuple または元の値 ]
# 補足: [ 型の検証は WorkflowPreset.__post_init__ で行うため、ここでは変換だけを行う ]
# }
def _as_tuple(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(value)
    return value


# {
# 責務: [ parse_workflow_presets: JSONから読んだ辞書を検証し、プリセットの一覧に変換する ]
# 処理: [ 1: 最上位がpresetsキーを持つ辞書かを確認する, 2: 各要素の必須キーを確認する, 3: WorkflowPresetを作って検証する, 4: idの重複を検出する ]
# 引数: [ data: json.loadで読んだ最上位の値 ]
# 戻り値: [ tuple[WorkflowPreset, ...]: 定義順のプリセット一覧 ]
# エラー: [ WorkflowPresetError: 構造・必須項目の欠落・重複idなどの不正がある場合 ]
# 補足: [ 空のpresets配列は有効とし、空のtupleを返す ]
# }
def parse_workflow_presets(data: Any) -> tuple[WorkflowPreset, ...]:
    if not isinstance(data, dict) or not isinstance(data.get(_PRESETS_KEY), list):
        raise WorkflowPresetError(
            f"最上位は「{_PRESETS_KEY}」配列を持つオブジェクトで指定してください"
        )
    presets: list[WorkflowPreset] = []
    seen_ids: set[str] = set()
    for index, entry in enumerate(data[_PRESETS_KEY]):
        if not isinstance(entry, dict):
            raise WorkflowPresetError(f"presets[{index}]はオブジェクトで指定してください")
        missing = [key for key in _REQUIRED_KEYS if key not in entry]
        if missing:
            raise WorkflowPresetError(
                f"presets[{index}]に必須項目がありません: {', '.join(missing)}"
            )
        # JSONの配列（list）はtupleへ変換し、不変のプリセット定義にする
        preset = WorkflowPreset(
            id=entry["id"],
            purpose=entry["purpose"],
            required_nodes=_as_tuple(entry["required_nodes"]),
            required_parameters=_as_tuple(entry["required_parameters"]),
        )
        if preset.id in seen_ids:
            raise WorkflowPresetError(f"プリセットidが重複しています: {preset.id}")
        seen_ids.add(preset.id)
        presets.append(preset)
    return tuple(presets)


# {
# 責務: [ load_workflow_presets: JSONファイルを読み、検証済みのプリセット一覧を返す ]
# 処理: [ 1: ファイルをUTF-8で読む, 2: JSONとして解析する, 3: parse_workflow_presetsで検証する ]
# 引数: [ path: 読み込むプリセットJSONのパス ]
# 戻り値: [ tuple[WorkflowPreset, ...]: 検証済みのプリセット一覧 ]
# エラー: [ WorkflowPresetError: JSONとして読めない、または検証に失敗した場合 ]
# 副作用: [ ファイルを読み取るだけで、書き込みは行わない ]
# }
def load_workflow_presets(path: Path) -> tuple[WorkflowPreset, ...]:
    try:
        text = Path(path).read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkflowPresetError(f"プリセットJSONを読めません: {path}: {exc}") from exc
    return parse_workflow_presets(data)


# {
# 責務: [ find_presets_by_purpose: 用途の文字列を含むプリセットを検索する ]
# 処理: [ 1: 検索語の前後空白を除く, 2: 空の検索語なら全件を返す, 3: purposeに検索語を部分一致で含むものを定義順に集める ]
# 引数: [ presets: 検索対象のプリセット一覧, purpose: 検索する用途の文字列 ]
# 戻り値: [ tuple[WorkflowPreset, ...]: 一致したプリセット（該当なしは空のtuple） ]
# 補足: [ 大文字小文字は区別しない ]
# }
def find_presets_by_purpose(
    presets: tuple[WorkflowPreset, ...], purpose: str
) -> tuple[WorkflowPreset, ...]:
    keyword = purpose.strip().casefold()
    if not keyword:
        return tuple(presets)
    return tuple(preset for preset in presets if keyword in preset.purpose.casefold())
