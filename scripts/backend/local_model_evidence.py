"""Classify a catalog entry using its configured local model file when available."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from src.comfyui_support_tools.shared.model_identity import (
    ModelClassification, ModelFamily, ModelKind, classify_model,
)
from src.comfyui_support_tools.shared.safetensors_metadata import (
    SafetensorsMetadataError, read_safetensors_evidence,
)


# {
# 責務: [ _model_roots: 種類に応じてローカルモデルを探すフォルダ一覧を作る ]
# 処理: [ 1: 共有と実行時のモデルフォルダを用意する, 2: checkpointならバックエンドの候補フォルダを加える, 3: UNET・LoRA・VAEは種類に対応するフォルダ名を組み合わせる, 4: フォルダ一覧を返す ]
# 引数: [ kind: モデルの種類 ]
# 戻り値: [ roots: 探索対象フォルダの一覧 ]
# }
def _model_roots(kind: ModelKind) -> list[Path]:
    from scripts import context

    shared = [context.MODELS_DIR, context.LEGACY_MODELS_DIR]
    runtime = context.RUNTIME_DIR / "models"
    if kind is ModelKind.CHECKPOINT:
        catalog = context.create_configured_generation_backend_catalog()
        runtime_roots = [runtime / folder for folder in catalog.runtime_checkpoint_folders]
        return [context.CHECKPOINTS_DIR, *context.LEGACY_CHECKPOINTS_DIRS, *runtime_roots]
    folders = {
        ModelKind.UNET: ("diffusion_models", "unet"),
        ModelKind.LORA: ("Lora", "loras"),
        ModelKind.VAE: ("VAE", "vae"),
    }.get(kind, ())
    return [root / folder for root in [*shared, runtime] for folder in folders]


# {
# 責務: [ _matching_files: カタログ上のモデル名に対応するローカルファイルを探す ]
# 処理: [ 1: checkpointの末尾ハッシュを除く, 2: 絶対パスや..を含む名前を除外する, 3: 各フォルダで同名ファイルを探す, 4: LoRAでは拡張子なしの名前から対応ファイルを探す, 5: 重複を除いて並べて返す ]
# 引数: [ name: カタログ上のモデル名, kind: モデルの種類 ]
# 戻り値: [ files: 一致したファイルの解決済みパス一覧 ]
# 副作用: [ ファイル: 探索のためフォルダを列挙する ]
# }
def _matching_files(name: str, kind: ModelKind) -> list[Path]:
    if kind is ModelKind.CHECKPOINT:
        name = re.sub(r" \[[0-9a-fA-F]{8,64}\]$", "", name)
    relative = Path(name.replace("\\", "/"))
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        return []
    files = set()
    for root in _model_roots(kind):
        try:
            candidate = root / relative
            if candidate.is_file():
                files.add(candidate.resolve())
            # A1111 exposes LoRA stems rather than relative model filenames.
            suffixes = {".safetensors", ".ckpt", ".pt", ".pth", ".bin"}
            if kind is ModelKind.LORA and relative.suffix.casefold() not in suffixes:
                candidates = (root.rglob("*") if len(relative.parts) == 1 else candidate.parent.glob("*"))
                for item in candidates:
                    if (
                        item.is_file()
                        and item.stem.casefold() == relative.name.casefold()
                        and item.suffix.casefold() in suffixes
                    ):
                        files.add(item.resolve())
        except OSError:
            continue
    return sorted(files, key=str)


# {
# 責務: [ _file_classification: safetensorsのヘッダー情報からファイルを分類する（結果をキャッシュ） ]
# 処理: [ 1: safetensorsのメタデータと形状を読む, 2: メタデータが読めなければ警告を付けて推定する, 3: 読めた情報で分類する ]
# 引数: [ path: ファイルパス, mtime_ns: 更新時刻, size: ファイルサイズ, kind: 宣言されたモデルの種類 ]
# 戻り値: [ classification: 系統・種別と根拠を持つ分類結果 ]
# }
@lru_cache(maxsize=128)
def _file_classification(path: str, mtime_ns: int, size: int, kind: ModelKind) -> ModelClassification:
    # Cache compact results, not large headers; the stat signature detects replacements.
    try:
        metadata, shapes = read_safetensors_evidence(path)
    except SafetensorsMetadataError as exc:
        result = classify_model(path, declared_kind=kind)
        return ModelClassification(
            result.family, result.kind,
            f"{result.family_reason} Local metadata unavailable: {exc}.", result.kind_reason,
        )
    return classify_model(path, metadata=metadata, tensor_shapes=shapes, declared_kind=kind)


# {
# 責務: [ classify_local_model_choice: カタログ上の選択肢をローカルファイルの情報で分類する ]
# 処理: [ 1: 一致するローカルファイルを探す, 2: 複数一致なら系統を不明とする, 3: 1件のsafetensorsならヘッダーで分類する, 4: 読めなければ名前で推定し警告を加える ]
# 引数: [ name: カタログ上のモデル名, kind: 宣言されたモデルの種類 ]
# 戻り値: [ classification: 系統・種別と根拠を持つ分類結果 ]
# }
def classify_local_model_choice(name: str, kind: ModelKind) -> ModelClassification:
    """Use local header evidence, retaining uncertainty for duplicate filenames."""
    files = _matching_files(name, kind)
    if len(files) > 1:
        return ModelClassification(
            ModelFamily.UNKNOWN, kind,
            "Multiple distinct local files match this catalog name; model family is ambiguous.",
            f"Using declared model kind {kind.value}.",
        )
    warning = ""
    if files and files[0].suffix.casefold() == ".safetensors":
        try:
            signature = files[0].stat()
            return _file_classification(str(files[0]), signature.st_mtime_ns, signature.st_size, kind)
        except OSError as exc:
            warning = f"Local metadata unavailable: {exc}."
    result = classify_model(files[0] if files else name, declared_kind=kind)
    if not warning:
        return result
    return ModelClassification(
        result.family, result.kind, f"{result.family_reason} {warning}", result.kind_reason,
    )
