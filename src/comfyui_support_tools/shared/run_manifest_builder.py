"""Run Manifest の組み立てと決定的なJSON化を行う純粋関数群。

Application固有の項目を知らず、入力値の検証・RunManifest契約の生成・JSON文字列化だけを行う。
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from comfyui_support_tools.shared.contracts.run_manifest import (
    Reproducibility,
    RunManifest,
)
from comfyui_support_tools.shared.run_recorder import RUN_SCHEMA_VERSION


# {
# 責務: [ _require_text: 必須の文字列項目が空でないことを検証する ]
# 処理: [ 1: 文字列でない、または空白のみならValueErrorを送出する, 2: 問題がなければ何もしない ]
# 引数: [ name: エラーメッセージに出す項目名, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 文字列でない、または空白のみの場合 ]
# 副作用: [ なし ]
# }
def _require_text(name: str, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} は空でない文字列である必要があります")


# {
# 責務: [ _parse_iso8601: ISO-8601の時刻文字列を検証してdatetimeへ変換する ]
# 処理: [ 1: datetime.fromisoformatで解析する, 2: 解析できない場合はValueErrorを送出する ]
# 引数: [ name: エラーメッセージに出す項目名, value: ISO-8601の時刻文字列 ]
# 戻り値: [ parsed: 解析されたdatetime ]
# エラー: [ ValueError: 文字列でない、または形式が不正な場合 ]
# 副作用: [ なし ]
# }
def _parse_iso8601(name: str, value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{name} はISO-8601の文字列である必要があります")
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{name} はISO-8601形式である必要があります: {value!r}") from error


# {
# 責務: [ _validate_seeds: 乱数seedの列がすべて整数であることを検証し、タプルへ変換する ]
# 処理: [ 1: 各要素がboolでなくintであることを確認する, 2: 不正な要素があればValueErrorを送出する, 3: 検証済みの要素をタプルにする ]
# 引数: [ seeds: 使った乱数seedの列 ]
# 戻り値: [ validated: 整数のみを要素とするタプル ]
# エラー: [ ValueError: 整数でない要素（bool含む）がある場合 ]
# 副作用: [ なし ]
# }
def _validate_seeds(seeds: Sequence[int]) -> tuple[int, ...]:
    validated: list[int] = []
    for seed in seeds:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError(f"seeds は整数のみを含む必要があります: {seed!r}")
        validated.append(seed)
    return tuple(validated)


# {
# 責務: [ build_run_manifest: 入力値を検証し、1回の実行を表すRunManifestを組み立てる ]
# 処理: [ 1: run_id・application_id・statusが空でないことを確認する, 2: started_at・finished_atをISO-8601として解析する, 3: finished_atがstarted_at以降であることを確認する, 4: seedsを整数検証してタプル化する, 5: settingsを辞書の複製にする, 6: RunManifestを生成して返す ]
# 引数: [ run_id: 実行ID, application_id: Application名, application_version: そのバージョン, started_at: 開始時刻のISO-8601文字列, finished_at: 終了時刻のISO-8601文字列, status: 実行結果の状態名, reproducibility: 再現性の区分, seeds: 使った乱数seedの列, settings: 解決済みの設定（省略時は空） ]
# 戻り値: [ manifest: 検証済みのRunManifest ]
# エラー: [ ValueError: 必須項目が空、時刻形式が不正、終了が開始より前、seedが整数でない、再現性の区分が不正な場合 ]
# 副作用: [ なし ]
# 補足: [ settingsは浅い複製を保持し、呼び出し側の辞書とは共有しない ]
# }
def build_run_manifest(
    *,
    run_id: str,
    application_id: str,
    application_version: str,
    started_at: str,
    finished_at: str,
    status: str,
    reproducibility: Reproducibility,
    seeds: Sequence[int] = (),
    settings: Mapping | None = None,
) -> RunManifest:
    _require_text("run_id", run_id)
    _require_text("application_id", application_id)
    _require_text("status", status)
    if not isinstance(reproducibility, Reproducibility):
        raise ValueError("reproducibility は Reproducibility の値である必要があります")
    started = _parse_iso8601("started_at", started_at)
    finished = _parse_iso8601("finished_at", finished_at)
    try:
        finished_before_started = finished < started
    except TypeError as error:
        raise ValueError(
            "started_at と finished_at は両方に時刻帯を付けるか、両方とも付けないでください"
        ) from error
    if finished_before_started:
        raise ValueError("finished_at は started_at より前にできません")
    return RunManifest(
        run_id=run_id,
        application_id=application_id,
        application_version=application_version,
        schema_version=RUN_SCHEMA_VERSION,
        started_at=started_at,
        finished_at=finished_at,
        status=status,
        reproducibility=reproducibility,
        seeds=_validate_seeds(seeds),
        settings=dict(settings) if settings is not None else {},
    )


# {
# 責務: [ _to_jsonable: 契約の値を、標準JSONへ変換できる値へ再帰的に変換する ]
# 処理: [ 1: dataclassはdictへ変換する, 2: Enumは.valueにする, 3: tupleとlistは配列にする, 4: dictは各値を再帰変換する, 5: その他の値はそのまま返す ]
# 引数: [ value: 変換する値 ]
# 戻り値: [ converted: JSONへ変換できる値 ]
# 副作用: [ なし ]
# }
def _to_jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _to_jsonable(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (tuple, list)):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_jsonable(item) for key, item in value.items()}
    return value


# {
# 責務: [ manifest_to_json: RunManifestを、キー順の決まった決定的なJSON文字列へ変換する ]
# 処理: [ 1: dataclassの全フィールドを標準型へ変換する, 2: sort_keys付きでJSON文字列にする ]
# 引数: [ manifest: 変換するRunManifest ]
# 戻り値: [ text: 同じ入力から常に同じ内容になるJSON文字列 ]
# 副作用: [ なし ]
# 補足: [ Enumは.valueへ、tupleはlistへ変換する。非ASCII文字はそのまま出力する ]
# }
def manifest_to_json(manifest: RunManifest) -> str:
    return json.dumps(_to_jsonable(manifest), ensure_ascii=False, sort_keys=True, indent=2)
