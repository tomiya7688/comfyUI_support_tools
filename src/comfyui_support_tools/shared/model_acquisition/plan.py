"""取得計画（取得元・版・保存先・一時ファイル名）と取得状態の判定を行う純粋ロジック。

取得は一時ファイル経由で行い、SHA-256 が一致したものだけ最終の保存先へ配置する前提の計画を作る。
ネットワーク通信と実ダウンロードは行わない。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from .registry import USAGE_PROHIBITED, ModelEntry, validate_model_entry

# 取得状態。未取得・取得済み・更新あり（登録簿のSHA-256が変わった）の三つ。
STATE_NOT_ACQUIRED = "not_acquired"
STATE_ACQUIRED = "acquired"
STATE_UPDATE_AVAILABLE = "update_available"
INSTALL_STATES = frozenset({STATE_NOT_ACQUIRED, STATE_ACQUIRED, STATE_UPDATE_AVAILABLE})

# 一時ファイルの接尾辞。最終配置前の書き込み先を区別する。
TEMP_SUFFIX = ".part"
MODELS_ROOT_NAME = "models"


# {
#   責務: [AcquisitionPlan: 1モデル分の取得計画（取得元・版・保存先・一時ファイル名）を保持する]
#   フィールド: [
#     feature: 利用する機能の識別子
#     model_id: モデルの識別子
#     source_url: 取得元URL
#     revision: 版固定
#     expected_sha256: 期待するSHA-256
#     relative_path: models 配下の最終保存先（例: models/checkpoints/a.safetensors）
#     temp_relative_path: 一時ファイルの保存先（最終保存先と同じ場所に .part を付ける）
#     auth_env: 認証トークンを読む環境変数名。不要なら空文字
#   ]
#   処理: [
#     1: 各項目を保持する
#   ]
#   補足: [
#     保存先は作業ルートからの相対パスで、絶対パスやファイル操作は含まない。
#   ]
# }
@dataclass(frozen=True)
class AcquisitionPlan:
    feature: str
    model_id: str
    source_url: str
    revision: str
    expected_sha256: str
    relative_path: PurePosixPath
    temp_relative_path: PurePosixPath
    auth_env: str


# {
#   責務: [build_acquisition_plan: 登録簿1件から取得計画を決定的に作る]
#   処理: [
#     1: 取得定義を検証する（不正なら ValueError）
#     2: 利用が禁止されたモデルは計画を作らず ValueError にする
#     3: 最終保存先を models/<スロット>/<ファイル名> として求める
#     4: 一時ファイルを最終保存先に .part を付けた名前として求める
#     5: 取得元・版・期待値・認証環境変数名を計画にまとめる
#   ]
#   引数: [entry: 登録簿の取得定義]
#   戻り値: [plan: 取得計画]
#   エラー: [ValueError: 取得定義が不正、またはライセンスが利用を禁じている場合]
#   副作用: []
# }
def build_acquisition_plan(entry: ModelEntry) -> AcquisitionPlan:
    # 取得定義の形式を先に検証する
    validate_model_entry(entry)

    # ライセンスが利用を禁じるモデルは、取得計画も作らない
    if entry.license_usage == USAGE_PROHIBITED:
        raise ValueError(f"ライセンスが利用を禁じているため取得しません: {entry.model_id}")

    # 最終保存先と一時ファイルの位置を決める
    final_path = PurePosixPath(MODELS_ROOT_NAME, entry.slot, entry.file_name)
    temp_path = final_path.with_name(entry.file_name + TEMP_SUFFIX)
    return AcquisitionPlan(
        feature=entry.feature,
        model_id=entry.model_id,
        source_url=entry.source_url,
        revision=entry.revision,
        expected_sha256=entry.sha256,
        relative_path=final_path,
        temp_relative_path=temp_path,
        auth_env=entry.auth_env,
    )


# {
#   責務: [classify_install_state: 配置済みファイルのSHA-256と登録簿の値から取得状態を判定する]
#   処理: [
#     1: 配置済みのSHA-256が無ければ未取得とする
#     2: 登録簿のSHA-256と一致すれば取得済みとする
#     3: 一致しなければ登録簿の版が更新されたとして更新ありとする
#   ]
#   引数: [
#     installed_sha256: 配置済みファイルのSHA-256。未配置なら None
#     expected_sha256: 登録簿の期待するSHA-256
#   ]
#   戻り値: [state: 未取得（not_acquired）・取得済み（acquired）・更新あり（update_available）のいずれか]
# }
def classify_install_state(installed_sha256: str | None, expected_sha256: str) -> str:
    # 配置されていなければ未取得
    if installed_sha256 is None:
        return STATE_NOT_ACQUIRED
    # 期待するハッシュと同じなら取得済み、違えば登録簿の版が新しい
    if installed_sha256.lower() == expected_sha256.lower():
        return STATE_ACQUIRED
    return STATE_UPDATE_AVAILABLE
