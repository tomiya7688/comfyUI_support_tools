"""SegFormer の人体パーシングで、部位ごとの矩形（x0, y0, x1, y1）を求める。モデルはユーザーが指定したローカルのフォルダから読む。"""

from __future__ import annotations

from pathlib import Path

from scripts.backend.outfit_part_regions import PARSING_PART_TO_REGION


# {
#   責務: [SegformerPartSegmenter: 人体パーシングモデルを読み込み、画像から服の部位ごとの矩形を求める]
#   フィールド: [model: 読み込んだSegFormerモデル, processor: 画像の前処理器, id2label: クラス番号から部位名への対応]
#   副作用: [生成時にローカルのモデルを読み込む。重みはリポジトリに含めない]
#   エラー: [ImportError: torch・transformers・numpy・Pillowが入っていない場合]
# }
class SegformerPartSegmenter:
    # {
    #   責務: [__init__: ローカルのモデルフォルダから前処理器とモデルを読み込む]
    #   処理: [1: 前処理器を読み込む, 2: モデルを読み込み推論モードにする, 3: クラス番号から部位名への対応を保持する]
    #   引数: [model_dir: モデルのフォルダ（config.json・重み・前処理器の設定を含む）]
    #   戻り値: []
    # }
    def __init__(self, model_dir: Path) -> None:
        import torch
        from transformers import AutoImageProcessor, SegformerForSemanticSegmentation

        self.torch = torch
        self.processor = AutoImageProcessor.from_pretrained(str(model_dir))
        self.model = SegformerForSemanticSegmentation.from_pretrained(str(model_dir))
        self.model.train(False)
        self.id2label = dict(self.model.config.id2label)

    # {
    #   責務: [segment: 1枚の画像で、服の部位ごとの矩形を返す]
    #   処理: [1: 画像を読み、モデルで部位ごとのクラスを求める, 2: 部位ごとに写っている画素の最小・最大の位置を矩形にする, 3: 服の部位（PARSING_PART_TO_REGION）だけを返す]
    #   引数: [path: 画像のパス]
    #   戻り値: [dict[str, tuple[int, int, int, int]]: 部位名から矩形への対応。写っていない部位は含まない]
    # }
    def segment(self, path: Path) -> dict[str, tuple[int, int, int, int]]:
        import numpy as np
        from PIL import Image

        with Image.open(path) as opened:
            image = opened.convert("RGB")
        with self.torch.no_grad():
            inputs = self.processor(images=image, return_tensors="pt")
            logits = self.model(**inputs).logits
            upsampled = self.torch.nn.functional.interpolate(
                logits, size=image.size[::-1], mode="bilinear", align_corners=False
            )
            classes = upsampled.argmax(dim=1)[0].cpu().numpy()

        boxes: dict[str, tuple[int, int, int, int]] = {}
        for class_id, label in self.id2label.items():
            if label not in PARSING_PART_TO_REGION:
                continue
            ys, xs = np.nonzero(classes == int(class_id))
            if xs.size == 0:
                continue
            boxes[label] = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        return boxes
