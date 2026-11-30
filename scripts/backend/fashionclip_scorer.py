"""FashionCLIP で実写画像の服と色のゼロショット確率を求める。torch と transformers は使う時に読み込む。"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from scripts.backend.outfit_photo_classifier import (
    COLOR_LABELS,
    GARMENT_LABEL_TAGS,
    photo_tag_line,
)

DEFAULT_MODEL = "patrickjohncyh/fashion-clip"


# {
#   責務: [FashionClipScorer: FashionCLIPを読み込み、画像ごとに服と色の確率を求める]
#   フィールド: [model: 読み込んだCLIPモデル, processor: 画像と文章の前処理器, torch: 読み込んだtorchモジュール]
#   副作用: [初回の生成時にモデルを読み込む（数百MBの取得が起きる場合がある）]
#   エラー: [ImportError: torchまたはtransformersが入っていない場合]
# }
class FashionClipScorer:
    # {
    #   責務: [__init__: モデルと前処理器を読み込み、推論の準備をする]
    #   処理: [1: torchとtransformersを読み込む, 2: モデルと前処理器を読み込み、推論モードにする]
    #   引数: [model_name: Hugging Face のモデル名またはローカルのフォルダ]
    #   戻り値: []
    # }
    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.torch = torch
        self.model = CLIPModel.from_pretrained(model_name)
        # 推論モード（重みの更新と学習の挙動を止める）にする
        self.model.train(False)
        self.processor = CLIPProcessor.from_pretrained(model_name)

    # {
    #   責務: [_label_probs: 1つの画像について、ラベル群の確率（合計1）を求める]
    #   処理: [1: 文章を「a photo of a ...」の形にする, 2: 画像と文章の類似度をsoftmaxで確率にする]
    #   引数: [image: PILの画像, labels: ラベルの並び, template: 文章の形（{}へラベルを入れる）]
    #   戻り値: [dict[str, float]: ラベルから確率への対応]
    # }
    def _label_probs(self, image, labels: tuple[str, ...], template: str) -> dict[str, float]:
        texts = [template.format(label) for label in labels]
        with self.torch.no_grad():
            inputs = self.processor(text=texts, images=image, return_tensors="pt", padding=True)
            logits = self.model(**inputs).logits_per_image
            probs = logits.softmax(dim=-1)[0].tolist()
        return dict(zip(labels, probs, strict=True))

    # {
    #   責務: [score: 1枚の画像について、服の確率と色の確率を返す]
    #   処理: [1: 画像を開く, 2: 服のラベルを判定する, 3: 色のラベルを判定する]
    #   引数: [path: 画像のパス]
    #   戻り値: [tuple[dict[str, float], dict[str, float]]: （服のラベルの確率, 色のラベルの確率）]
    #   補足: [服と色はそれぞれ別のsoftmaxで比べる。服のラベルは outfit_photo_classifier の対応表の鍵]
    # }
    def score(self, path: Path) -> tuple[Mapping[str, float], Mapping[str, float]]:
        from PIL import Image

        with Image.open(path) as opened:
            image = opened.convert("RGB")
        garment_probs = self._label_probs(image, tuple(GARMENT_LABEL_TAGS), "a photo of a {}")
        color_probs = self._label_probs(image, COLOR_LABELS, "a photo of a {} piece of clothing")
        return garment_probs, color_probs

    # {
    #   責務: [region_tag_line: 画像の指定した矩形だけを判定し、タグ行を返す]
    #   処理: [1: 画像を開いて矩形で切り抜く, 2: 切り抜きの服と色の確率を求める, 3: 閾値以上のタグ行にする]
    #   引数: [path: 画像のパス, box: 切り抜く矩形（x0, y0, x1, y1）, threshold: 採用する最低確率]
    #   戻り値: [str: タグ行。服が無ければ空文字]
    # }
    def region_tag_line(
        self, path: Path, box: tuple[int, int, int, int], threshold: float = 0.3
    ) -> str:
        from PIL import Image

        with Image.open(path) as opened:
            crop = opened.convert("RGB").crop(box)
        garment_probs = self._label_probs(crop, tuple(GARMENT_LABEL_TAGS), "a photo of a {}")
        color_probs = self._label_probs(crop, COLOR_LABELS, "a photo of a {} piece of clothing")
        return photo_tag_line(garment_probs, color_probs, threshold)
