"""Shared Run Manifest serialization: privacy filtering and atomic JSON writing.

Application固有の項目を知らず、RunManifest契約をJSONへ変換して出力先へ書くだけを行う。
"""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes, validate_json
from comfyui_support_tools.shared.contracts.artifact_contracts import (
    ArtifactRef,
    ConflictPolicy,
)
from comfyui_support_tools.shared.contracts.run_manifest import (
    PrivacyLevel,
    Reproducibility,
    RunManifest,
)
from comfyui_support_tools.shared.run_recorder import RUN_SCHEMA_VERSION

SUMMARY_MAX_CHARS = 80
_OMITTED = "<omitted>"


# {
# 責務: [ apply_privacy: 1つの値を、指定された保存粒度へ変換する ]
# 処理: [ 1: FULLならそのまま返す, 2: HASHならJSON表現のSHA-256を返す, 3: SUMMARYなら先頭だけを返す, 4: NONEなら省略記号を返す ]
# 引数: [ value: 元の値, level: 保存粒度 ]
# 戻り値: [ filtered: 保存用の値 ]
# 副作用: [ なし ]
# 補足: [ 値はJSONへ変換できるものを想定し、変換できない値は文字列にしてから扱う ]
# }
def apply_privacy(value: Any, level: PrivacyLevel) -> Any:
    if level is PrivacyLevel.FULL:
        return value
    if level is PrivacyLevel.NONE:
        return _OMITTED
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    if level is PrivacyLevel.HASH:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
    return text[:SUMMARY_MAX_CHARS]


# {
# 責務: [ manifest_to_dict: RunManifestを、保存粒度を適用したJSON化可能な辞書へ変換する ]
# 処理: [ 1: 契約をdictへ変換する, 2: 再現性の区分を文字列にする, 3: settingsとoverridesへ保存粒度を適用する ]
# 引数: [ manifest: 記録する実行情報, privacy: settingsとoverridesに適用する保存粒度 ]
# 戻り値: [ data: JSONへ変換できる辞書 ]
# 副作用: [ なし ]
# 補足: [ 入力参照・出力参照はpathやIDだけなので保存粒度の対象外にする ]
# }
def manifest_to_dict(manifest: RunManifest, privacy: PrivacyLevel = PrivacyLevel.FULL) -> dict:
    data = asdict(manifest)
    data["reproducibility"] = manifest.reproducibility.value
    data["settings"] = {
        key: apply_privacy(value, privacy) for key, value in manifest.settings.items()
    }
    data["overrides"] = {
        key: apply_privacy(value, privacy) for key, value in manifest.overrides.items()
    }
    return data


# {
# 責務: [ write_manifest: RunManifestをJSONとして衝突方針に従って出力先へ公開する ]
# 処理: [ 1: 辞書へ変換する, 2: UTF-8のJSON文字列にする, 3: 検証付きで衝突方針に従って原子的に書く ]
# 引数: [ target: 希望する出力先, manifest: 記録する実行情報, policy: 衝突時の方針, privacy: 保存粒度 ]
# 戻り値: [ ref: 公開した成果物の参照、SKIP時はNone ]
# 副作用: [ 出力先にファイルを作成する ]
# エラー: [ FileExistsError: FAILで同名が存在する時 / OSError: 書込みや公開に失敗した時 ]
# 補足: [ 途中で止まっても完成名に不完全なJSONを残さない ]
# }
def write_manifest(
    target: Path,
    manifest: RunManifest,
    policy: ConflictPolicy = ConflictPolicy.FAIL,
    privacy: PrivacyLevel = PrivacyLevel.FULL,
) -> ArtifactRef | None:
    data = manifest_to_dict(manifest, privacy)
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    return atomic_write_bytes(target, payload, policy=policy, validate=validate_json)


# 読み戻し時に必ず存在していなければならない項目名。
REQUIRED_KEYS = (
    "run_id",
    "application_id",
    "application_version",
    "schema_version",
    "started_at",
    "finished_at",
    "status",
    "reproducibility",
)


# {
# 責務: [ validate_manifest_dict: 読み戻したRunManifest辞書の必須項目と記録形式の版を確かめる ]
# 処理: [ 1: 必須項目がすべてあるか確かめる, 2: 記録形式の版が対応する値か確かめる, 3: 再現性区分が既知の値か確かめる ]
# 引数: [ data: JSONから読み戻した辞書 ]
# 戻り値: [ data: 検証済みの辞書（そのまま返す） ]
# 副作用: [ なし ]
# エラー: [ ValueError: 必須項目の欠落、未対応の版、未知の再現性区分がある時 ]
# 補足: [ 中身の意味までは見ず、契約との整合だけを確かめる ]
# }
def validate_manifest_dict(data: dict) -> dict:
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"必須項目がありません: {', '.join(missing)}")
    if data["schema_version"] != RUN_SCHEMA_VERSION:
        raise ValueError(f"未対応の記録形式の版です: {data['schema_version']}")
    known = {member.value for member in Reproducibility}
    if data["reproducibility"] not in known:
        raise ValueError(f"未知の再現性区分です: {data['reproducibility']}")
    return data
