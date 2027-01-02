"""PixAI Taggerをアプリ内でローカル推論し、外部APIと同じNormalizedTagResultを返すBuilt-in backend。

ONNX Runtimeへの依存はこのモジュールの factory 関数だけに閉じ込める。GUIは本モジュールの
公開関数（open_local_tagger と PixaiLocalTagger.interrogate）だけを使い、ONNX Runtimeを直接触らない。
外部PixAI APIの経路（既存のExternal Adapter）は変更しない。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from comfyui_support_tools.shared.contracts.inspector_contracts import (
    NormalizedTagResult,
    ScoredLabel,
)
from comfyui_support_tools.shared.pixai_local_model import (
    LocalModelStatus,
    PixaiModelMetadata,
    inspect_model_dir,
    select_providers,
)
from comfyui_support_tools.shared.pixai_tag_selection import select_threshold_tags

# Built-in backendのID（NormalizedTagResult.backend に入る値）
LOCAL_BACKEND_ID = "pixai_local"

# 透過画像を合成する背景色（RGB）。白背景で推論する
_BACKGROUND_RGB = (255, 255, 255)


# {
#   責務: [TaggerBackend: 画像パスからNormalizedTagResultを返すTagger backendの公開契約]
#   フィールド: [backend_id: backendの識別子]
#   処理: [
#     1: interrogateで画像を推論し、正規化済みの結果を返す
#   ]
#   引数: []
#   戻り値: []
# }
class TaggerBackend(Protocol):
    backend_id: str

    # {
    #   責務: [interrogate: 画像1枚をタグ付けして正規化済みの結果を返す]
    #   処理: [実装側が推論と正規化を行う]
    #   引数: [image_path: 対象画像のパス]
    #   戻り値: [NormalizedTagResult: 外部APIと同じ形式のタグ結果]
    #   エラー: [実装により異なる（推論失敗・入力不正など）]
    # }
    def interrogate(self, image_path: Path) -> NormalizedTagResult: ...


# {
#   責務: [PixaiThresholds: カテゴリごとの採用閾値を保持する]
#   フィールド: [
#     general: general の採用閾値（0以上1以下）
#     character: character の採用閾値（0以上1以下）
#     copyright: copyright の採用閾値（0以上1以下）
#     rating: rating の採用閾値（0以上1以下、閾値以上のratingのうち最大スコアを採用する）
#   ]
#   処理: [
#     1: 生成直後に各閾値が0以上1以下の有限数か検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: 閾値が範囲外または有限数でない場合]
# }
@dataclass(frozen=True)
class PixaiThresholds:
    general: float = 0.35
    character: float = 0.85
    copyright: float = 0.35
    rating: float = 0.0

    # {
    #   責務: [__post_init__: 各カテゴリの閾値を検証する]
    #   処理: [
    #     1: general・character・copyright・ratingの各閾値が0以上1以下の有限数か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの閾値が不正な場合]
    # }
    def __post_init__(self) -> None:
        for value in (self.general, self.character, self.copyright, self.rating):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("閾値は0〜1の数値で指定してください")
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError("閾値は0〜1の数値で指定してください")


# {
#   責務: [normalize_probabilities: モデルの確率列をカテゴリ別に閾値適用し、外部APIと同じ形式へ変換する]
#   処理: [
#     1: ラベル数と確率数の一致を確認する
#     2: ラベルをカテゴリ別に分け、各カテゴリの全スコアを確率の降順で並べる
#     3: カテゴリごとの閾値以上のタグを採用タグとして取り出す
#     4: ratingは閾値以上の候補のうち最大スコアのラベルを採用し、候補がなければ空文字にする
#     5: captionは採用したgeneralタグをカンマ区切りにする
#     6: NormalizedTagResultとして返す
#   ]
#   引数: [
#     metadata: ラベル表を含むモデルメタデータ
#     probabilities: ラベル表と同じ順序の確率値の列（0〜1）
#     thresholds: カテゴリ別の閾値
#     model: 結果に記録するモデル版の表示名
#   ]
#   戻り値: [NormalizedTagResult: 外部PixAI APIの結果と同じ項目を持つタグ結果]
#   エラー: [ValueError: 確率数がラベル数と一致しない、または確率値・閾値が不正な場合]
# }
def normalize_probabilities(
    metadata: PixaiModelMetadata,
    probabilities: Sequence[object],
    thresholds: PixaiThresholds,
    model: str,
) -> NormalizedTagResult:
    if len(probabilities) != len(metadata.labels):
        raise ValueError("確率数がラベル数と一致しません")
    names: dict[str, list[str]] = {"general": [], "character": [], "copyright": [], "rating": []}
    scores: dict[str, list[object]] = {key: [] for key in names}
    for label, probability in zip(metadata.labels, probabilities, strict=True):
        names[label.category].append(label.name)
        scores[label.category].append(probability)

    # {
    #   責務: [_all_scores: 1カテゴリの全ラベルを確率の降順・同確率は名前の昇順で返す]
    #   処理: [閾値0でselect_threshold_tagsを呼び、全件を取り出す]
    #   引数: [category: 対象カテゴリ名]
    #   戻り値: [tuple[ScoredLabel, ...]: 全件のスコア（降順）]
    # }
    def _all_scores(category: str) -> tuple[ScoredLabel, ...]:
        return select_threshold_tags(names[category], scores[category], 0.0)

    # {
    #   責務: [_picked: 全スコアから閾値以上のラベル名だけを取り出す]
    #   処理: [スコアが閾値以上のものの名前を元の順序で返す]
    #   引数: [all_scores: 全件のスコア、limit: 採用閾値]
    #   戻り値: [tuple[str, ...]: 採用したラベル名]
    # }
    def _picked(all_scores: tuple[ScoredLabel, ...], limit: float) -> tuple[str, ...]:
        return tuple(item.name for item in all_scores if item.score >= limit)

    general_all = _all_scores("general")
    character_all = _all_scores("character")
    copyright_all = _all_scores("copyright")
    rating_all = _all_scores("rating")
    content_tags = _picked(general_all, thresholds.general)
    # ratingは閾値以上の候補に限り、降順の先頭（最大スコア）を採用する。候補がなければ空文字
    rating_candidates = _picked(rating_all, thresholds.rating)
    return NormalizedTagResult(
        content_tags=content_tags,
        character_tags=_picked(character_all, thresholds.character),
        copyright_tags=_picked(copyright_all, thresholds.copyright),
        rating=rating_candidates[0] if rating_candidates else "",
        caption=", ".join(content_tags),
        content_scores=general_all,
        character_scores=character_all,
        rating_scores=rating_all,
        backend=LOCAL_BACKEND_ID,
        model=model,
    )


# {
#   責務: [_load_rgb: 画像のEXIF向きを補正し、透過を白背景へ合成したRGB画像を返す]
#   処理: [
#     1: EXIFの向き（orientation）を変換前に適用する
#     2: 透過情報（alpha・パレット透過・色キー）があれば白背景へ合成する
#     3: RGBへ変換して返す
#   ]
#   引数: [image_path: 対象画像のパス]
#   戻り値: [Any: RGBモードのPIL画像]
#   エラー: [OSError: 画像を読み込めない場合、ImportError: Pillowが未導入の場合]
# }
def _load_rgb(image_path: Path) -> Any:
    from PIL import Image, ImageOps

    with Image.open(image_path) as source:
        # exif_transposeは向きを補正した新しい画像を返す（向き情報が無ければ同内容の複製）
        oriented = ImageOps.exif_transpose(source)
        has_transparency = oriented.mode in ("RGBA", "LA", "PA") or "transparency" in oriented.info
        if not has_transparency:
            return oriented.convert("RGB")
        # 透過を黒へ潰さないよう、白背景へ合成してからRGBにする
        rgba = oriented.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (*_BACKGROUND_RGB, 255))
        background.alpha_composite(rgba)
        return background.convert("RGB")


# {
#   責務: [preprocess_image: 画像をモデルの入力テンソル（バッチ1）へ変換する]
#   処理: [
#     1: EXIF向きを補正し、透過を白背景へ合成してRGBへ変換する
#     2: 白背景の正方形へ中央配置する
#     3: 入力サイズへ縮小し、0〜1へ正規化した後にmean・stdで標準化する
#     4: layoutがNCHWなら軸を並べ替え、先頭にバッチ軸を付ける
#   ]
#   引数: [
#     image_path: 対象画像のパス
#     metadata: 入力サイズ・配置・平均・標準偏差を含むメタデータ
#   ]
#   戻り値: [Any: float32の入力テンソル（numpy配列）]
#   エラー: [OSError: 画像を読み込めない場合、ImportError: PillowまたはNumPyが未導入の場合]
# }
def preprocess_image(image_path: Path, metadata: PixaiModelMetadata) -> Any:
    import numpy as np
    from PIL import Image

    rgb = _load_rgb(image_path)
    width, height = rgb.size
    side = max(width, height)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(rgb, ((side - width) // 2, (side - height) // 2))
    resized = canvas.resize((metadata.input_size, metadata.input_size), Image.Resampling.BICUBIC)
    array = np.asarray(resized, dtype=np.float32) / 255.0
    mean = np.asarray(metadata.mean, dtype=np.float32)
    std = np.asarray(metadata.std, dtype=np.float32)
    array = (array - mean) / std
    if metadata.layout == "NCHW":
        array = array.transpose(2, 0, 1)
    return array[np.newaxis, ...].astype(np.float32)


# {
#   責務: [PixaiLocalTagger: ONNXセッションで画像を推論し、TaggerBackendとして結果を返す]
#   フィールド: [
#     backend_id: 固定値 pixai_local
#     metadata: モデルのメタデータ
#     thresholds: カテゴリ別の閾値
#     session: 推論セッション（run・get_inputsを持つ）
#   ]
#   処理: [
#     1: 画像を前処理して入力テンソルを作る
#     2: セッションで推論し、先頭出力のバッチ0を確率列として取り出す
#     3: normalize_probabilitiesで閾値適用と形式変換を行う
#   ]
#   引数: [
#     metadata: モデルのメタデータ
#     session: 推論セッション
#     thresholds: カテゴリ別の閾値
#   ]
#   戻り値: []
#   エラー: [ValueError: 出力の形式や確率値が不正な場合]
# }
class PixaiLocalTagger:
    backend_id = LOCAL_BACKEND_ID

    # {
    #   責務: [__init__: 推論に必要な依存を保持する]
    #   処理: [メタデータ・セッション・閾値を保存する]
    #   引数: [
    #     metadata: モデルのメタデータ
    #     session: 推論セッション
    #     thresholds: カテゴリ別の閾値
    #   ]
    #   戻り値: []
    # }
    def __init__(
        self, metadata: PixaiModelMetadata, session: Any, thresholds: PixaiThresholds
    ) -> None:
        self._metadata = metadata
        self._session = session
        self._thresholds = thresholds

    # {
    #   責務: [interrogate: 画像1枚をローカル推論して外部APIと同じ形式の結果を返す]
    #   処理: [
    #     1: 画像を前処理する
    #     2: 入力名を取得して推論を実行する
    #     3: 先頭出力のバッチ0を確率列として検証し、正規化する
    #   ]
    #   引数: [image_path: 対象画像のパス]
    #   戻り値: [NormalizedTagResult: タグ結果（backendはpixai_local）]
    #   エラー: [OSError・ImportError: 画像や前処理の依存が使えない場合、ValueError: 出力が不正な場合]
    # }
    def interrogate(self, image_path: Path) -> NormalizedTagResult:
        tensor = preprocess_image(image_path, self._metadata)
        input_name = self._session.get_inputs()[0].name
        outputs = self._session.run(None, {input_name: tensor})
        row = outputs[0][0]
        probabilities = [float(value) for value in row]
        return normalize_probabilities(
            self._metadata,
            probabilities,
            self._thresholds,
            self._metadata.version,
        )


# {
#   責務: [list_available_providers: ONNX Runtimeが使えるプロバイダ名の一覧を返す]
#   処理: [
#     1: onnxruntimeを遅延importする
#     2: get_available_providersの結果を返す
#   ]
#   引数: []
#   戻り値: [list[str]: 利用可能なプロバイダ名]
#   エラー: [ImportError: onnxruntimeが未導入の場合]
# }
def list_available_providers() -> list[str]:
    try:
        import onnxruntime
    except ImportError as exc:
        raise ImportError("onnxruntimeが未導入のためPixAIローカル推論を使えません") from exc
    return list(onnxruntime.get_available_providers())


# {
#   責務: [create_onnx_session: 指定プロバイダでONNX推論セッションを作る]
#   処理: [
#     1: onnxruntimeを遅延importする
#     2: モデルパスと実行プロバイダ順でInferenceSessionを作る
#   ]
#   引数: [model_path: モデルファイルのパス、providers: 実行プロバイダ名の順序列]
#   戻り値: [Any: 推論セッション]
#   エラー: [ImportError: onnxruntimeが未導入の場合]
# }
def create_onnx_session(model_path: Path, providers: Sequence[str]) -> Any:
    try:
        import onnxruntime
    except ImportError as exc:
        raise ImportError("onnxruntimeが未導入のためPixAIローカル推論を使えません") from exc
    return onnxruntime.InferenceSession(str(model_path), providers=list(providers))


# {
#   責務: [open_local_tagger: モデル配置を判定し、推論可能な時だけローカルTaggerを生成する]
#   処理: [
#     1: inspect_model_dirでモデル配置の状態を判定する
#     2: readyでなければ状態と説明を返し、Taggerは作らない
#     3: 利用可能なプロバイダからselect_providersでGPU優先の順を決める
#     4: セッション生成関数でセッションを作り、PixaiLocalTaggerを返す
#   ]
#   引数: [
#     model_dir: モデルを置くディレクトリ
#     prefer_gpu: GPUプロバイダを優先するか（既定True、非対応環境ではCPUになる）
#     thresholds: カテゴリ別の閾値（省略時は既定値）
#     session_factory: (モデルパス, プロバイダ順) からセッションを作る関数（省略時はONNX Runtime）
#     provider_lister: 利用可能なプロバイダ名の一覧を返す関数（省略時はONNX Runtime）
#   ]
#   戻り値: [tuple[LocalModelStatus, PixaiLocalTagger | None]: 配置の状態と、readyの時だけTagger]
#   エラー: [ImportError: onnxruntimeが未導入でセッションを作れない場合]
# }
def open_local_tagger(
    model_dir: Path,
    prefer_gpu: bool = True,
    thresholds: PixaiThresholds | None = None,
    session_factory: Callable[[Path, Sequence[str]], Any] | None = None,
    provider_lister: Callable[[], Sequence[str]] | None = None,
) -> tuple[LocalModelStatus, PixaiLocalTagger | None]:
    status = inspect_model_dir(model_dir)
    if not status.is_ready() or status.metadata is None:
        return status, None
    lister = provider_lister or list_available_providers
    providers = select_providers(lister(), prefer_gpu)
    factory = session_factory or create_onnx_session
    session = factory(status.model_path, providers)
    tagger = PixaiLocalTagger(status.metadata, session, thresholds or PixaiThresholds())
    return status, tagger
