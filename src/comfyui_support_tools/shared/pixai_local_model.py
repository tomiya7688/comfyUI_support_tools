"""PixAI Taggerのローカルモデル配置・メタデータ・実行プロバイダの状態を判定する純粋ロジック。

ONNX Runtimeは読み込まない。モデルファイルの存在、メタデータの妥当性、SHA-256照合、
実行プロバイダの選択結果だけを返す。推論は pixai_local_tagger.py が担当する。
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# モデル配置の既定名。モデル重みはリポジトリへ含めず、ユーザーのモデル置き場に配置する。
MODEL_FILE_NAME = "model.onnx"
METADATA_FILE_NAME = "metadata.json"

# 対応するカテゴリ。PixAI出力のうち結果形式へ写像できるものだけを扱う。
CATEGORIES = ("general", "character", "copyright", "rating")

# 実行プロバイダの名称（ONNX Runtimeの名称と一致させる）
PROVIDER_CUDA = "CUDAExecutionProvider"
PROVIDER_CPU = "CPUExecutionProvider"

# 状態の名称（GUI・呼出し元が表示分岐に使う）
STATE_READY = "ready"
STATE_MISSING_MODEL = "missing_model"
STATE_MISSING_METADATA = "missing_metadata"
STATE_INVALID_METADATA = "invalid_metadata"
STATE_CHECKSUM_MISMATCH = "checksum_mismatch"
STATE_READ_ERROR = "read_error"

MAX_LABELS = 20000
MAX_LABEL_CHARS = 256
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_LAYOUTS = ("NHWC", "NCHW")


# {
#   責務: [LocalModelStatus: ローカルモデルの配置状態と表示用の説明を保持する]
#   フィールド: [
#     state: ready / missing_model / missing_metadata / invalid_metadata / checksum_mismatch / read_error のいずれか
#     message: 利用者へ表示する日本語の説明
#     model_path: 判定したモデルファイルのパス
#     metadata: 読込済みのメタデータ（ready の時だけ設定される）
#   ]
#   処理: [
#     1: 生成時に状態名が既知かを確認する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: 状態名が未知の場合]
# }
@dataclass(frozen=True)
class LocalModelStatus:
    state: str
    message: str
    model_path: Path
    metadata: PixaiModelMetadata | None = None

    # {
    #   責務: [__post_init__: 状態名が既知の値か検証する]
    #   処理: [
    #     1: stateが既知の状態名に含まれるか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 状態名が未知の場合]
    # }
    def __post_init__(self) -> None:
        known = (
            STATE_READY,
            STATE_MISSING_MODEL,
            STATE_MISSING_METADATA,
            STATE_INVALID_METADATA,
            STATE_CHECKSUM_MISMATCH,
            STATE_READ_ERROR,
        )
        if self.state not in known:
            raise ValueError("未知のローカルモデル状態です")

    # {
    #   責務: [is_ready: モデルが推論に使える状態かを返す]
    #   処理: [stateがreadyかを比較する]
    #   引数: []
    #   戻り値: [bool: readyならTrue]
    # }
    def is_ready(self) -> bool:
        return self.state == STATE_READY


# {
#   責務: [PixaiLabel: モデルのラベル1件（名前とカテゴリ）を保持する]
#   フィールド: [
#     name: ラベル名（空でない文字列）
#     category: general / character / copyright / rating のいずれか
#   ]
#   処理: [
#     1: 生成直後にラベル名とカテゴリを検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: ラベル名が不正、またはカテゴリが未知の場合]
# }
@dataclass(frozen=True)
class PixaiLabel:
    name: str
    category: str

    # {
    #   責務: [__post_init__: ラベル名とカテゴリを検証する]
    #   処理: [
    #     1: 名前が空でなく制御文字を含まないか確認する
    #     2: カテゴリが既知か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 名前・カテゴリが不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("ラベル名が空です")
        if len(self.name) > MAX_LABEL_CHARS or any(ord(char) < 32 for char in self.name):
            raise ValueError("ラベル名が不正です")
        if self.category not in CATEGORIES:
            raise ValueError("未知のラベルカテゴリです")


# {
#   責務: [PixaiModelMetadata: モデルの版・前処理条件・ラベル表を保持する]
#   フィールド: [
#     version: モデル版の表示名
#     input_size: 入力画像の一辺のピクセル数（1以上2048以下）
#     layout: 入力テンソルの配置（NHWC または NCHW）
#     mean: チャンネルごとの平均（3要素）
#     std: チャンネルごとの標準偏差（3要素、0より大）
#     labels: ラベル表（モデルの出力順）
#     sha256: モデルファイルの期待SHA-256（未指定なら照合しない）
#   ]
#   処理: [
#     1: 生成直後に各フィールドの範囲と整合性を検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: フィールドが不正な場合]
# }
@dataclass(frozen=True)
class PixaiModelMetadata:
    version: str
    input_size: int
    layout: str
    mean: tuple[float, float, float]
    std: tuple[float, float, float]
    labels: tuple[PixaiLabel, ...]
    sha256: str = ""

    # {
    #   責務: [__post_init__: メタデータの値域とラベル表の整合性を検証する]
    #   処理: [
    #     1: 版名・入力サイズ・配置・平均・標準偏差を検証する
    #     2: ラベル数の上限と空でないことを確認する
    #     3: SHA-256が指定された場合は64桁の小文字16進数か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("モデル版が空です")
        if (
            isinstance(self.input_size, bool)
            or not isinstance(self.input_size, int)
            or not 1 <= self.input_size <= 2048
        ):
            raise ValueError("input_sizeは1〜2048の整数で指定してください")
        if self.layout not in _LAYOUTS:
            raise ValueError("layoutはNHWCまたはNCHWで指定してください")
        if len(self.mean) != 3 or len(self.std) != 3:
            raise ValueError("mean・stdは3要素で指定してください")
        if not all(math.isfinite(v) for v in (*self.mean, *self.std)) or not all(
            v > 0 for v in self.std
        ):
            raise ValueError("mean・stdは有限数、stdは正の数で指定してください")
        if not self.labels or len(self.labels) > MAX_LABELS:
            raise ValueError("ラベル数が0件または上限を超えています")
        if self.sha256 and not _SHA256_PATTERN.match(self.sha256):
            raise ValueError("sha256は64桁の小文字16進数で指定してください")


# {
#   責務: [parse_metadata: JSON相当の辞書からPixaiModelMetadataを生成する]
#   処理: [
#     1: 辞書であることと必須キーの存在を確認する
#     2: 各値を型に合わせて取り出す
#     3: ラベル表の各要素をPixaiLabelとして検証する
#     4: PixaiModelMetadataの生成時検証に委ねる
#   ]
#   引数: [payload: metadata.jsonを読み込んだ辞書]
#   戻り値: [PixaiModelMetadata: 検証済みのメタデータ]
#   エラー: [ValueError: 形式・値・必須キーが不正な場合]
# }
def parse_metadata(payload: Any) -> PixaiModelMetadata:
    if not isinstance(payload, dict):
        raise ValueError("メタデータはJSONオブジェクトで指定してください")
    required = ("version", "input_size", "layout", "mean", "std", "labels")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError("メタデータに必須項目がありません")
    raw_labels = payload["labels"]
    if not isinstance(raw_labels, list):
        raise ValueError("labelsは配列で指定してください")
    labels = []
    for entry in raw_labels:
        if not isinstance(entry, dict):
            raise ValueError("ラベルはオブジェクトで指定してください")
        labels.append(PixaiLabel(entry.get("name", ""), entry.get("category", "")))
    mean = payload["mean"]
    std = payload["std"]
    if not isinstance(mean, list) or not isinstance(std, list):
        raise ValueError("mean・stdは配列で指定してください")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (*mean, *std)):
        raise ValueError("mean・stdは数値で指定してください")
    sha256 = payload.get("sha256", "")
    if not isinstance(sha256, str):
        raise ValueError("sha256は文字列で指定してください")
    return PixaiModelMetadata(
        version=payload["version"],
        input_size=payload["input_size"],
        layout=payload["layout"],
        mean=tuple(float(value) for value in mean),
        std=tuple(float(value) for value in std),
        labels=tuple(labels),
        sha256=sha256,
    )


# {
#   責務: [sha256_of_file: ファイルのSHA-256を分割読込で計算する]
#   処理: [
#     1: ファイルを1MiB単位で読み込む
#     2: 読込内容をSHA-256へ順に与える
#     3: 16進数の小文字文字列を返す
#   ]
#   引数: [path: 対象ファイルのパス]
#   戻り値: [str: 64桁の小文字16進数のハッシュ値]
#   エラー: [OSError: ファイルを読み込めない場合]
# }
def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# {
#   責務: [inspect_model_dir: モデル置き場の配置を判定し、推論可否と理由を返す]
#   処理: [
#     1: model.onnx の存在を確認し、無ければmissing_modelを返す
#     2: metadata.json の存在を確認し、無ければmissing_metadataを返す
#     3: JSONを読み込み、メタデータとして検証する（失敗はinvalid_metadata）
#     4: sha256が指定されている場合はモデルファイルのハッシュを照合する（読込失敗はread_errorを返す）
#     5: 全て合格ならreadyを返す
#   ]
#   引数: [model_dir: モデルファイルを置くディレクトリ、verify_checksum: SHA-256照合を行うか（既定True）]
#   戻り値: [LocalModelStatus: 判定結果（状態・説明・メタデータ）]
#   エラー: [なし（判定不能な入出力エラーもinvalid_metadataなどの状態として返す）]
# }
def inspect_model_dir(model_dir: Path, verify_checksum: bool = True) -> LocalModelStatus:
    model_path = model_dir / MODEL_FILE_NAME
    metadata_path = model_dir / METADATA_FILE_NAME
    if not model_path.is_file():
        return LocalModelStatus(
            STATE_MISSING_MODEL,
            f"PixAI Taggerのモデルが見つかりません: {model_path.name} を配置してください",
            model_path,
        )
    if not metadata_path.is_file():
        return LocalModelStatus(
            STATE_MISSING_METADATA,
            f"モデルのメタデータが見つかりません: {METADATA_FILE_NAME} を配置してください",
            model_path,
        )
    try:
        payload = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata = parse_metadata(payload)
    except (OSError, ValueError) as exc:
        return LocalModelStatus(
            STATE_INVALID_METADATA,
            f"メタデータを読み込めません: {exc}",
            model_path,
        )
    if verify_checksum and metadata.sha256:
        try:
            actual = sha256_of_file(model_path)
        except OSError as exc:
            return LocalModelStatus(
                STATE_READ_ERROR,
                f"モデルを読み込めません: {exc}。ファイルの権限と配置先を確認してください",
                model_path,
            )
        if actual != metadata.sha256:
            return LocalModelStatus(
                STATE_CHECKSUM_MISMATCH,
                "モデルのSHA-256がメタデータと一致しません。モデルを配置し直してください",
                model_path,
            )
    return LocalModelStatus(
        STATE_READY, f"PixAI Tagger {metadata.version} を利用できます", model_path, metadata
    )


# {
#   責務: [select_providers: 利用可能なプロバイダからGPU優先の実行順を決める]
#   処理: [
#     1: GPUを希望し、CUDAが利用可能ならCUDAを先頭にする
#     2: CPUを必ず末尾に残し、CPU単独でも動作できるようにする
#   ]
#   引数: [available: 利用可能なプロバイダ名の列、prefer_gpu: GPUを優先するか]
#   戻り値: [tuple[str, ...]: 実行順のプロバイダ名（CPUは常に含む）]
# }
def select_providers(available: Sequence[str], prefer_gpu: bool) -> tuple[str, ...]:
    if prefer_gpu and PROVIDER_CUDA in available:
        return (PROVIDER_CUDA, PROVIDER_CPU)
    return (PROVIDER_CPU,)
