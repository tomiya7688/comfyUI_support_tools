"""Fashionpedia注釈からTouka学習用サンプルを供給するデータセット。"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from random import Random

import numpy as np
import torch
from PIL import Image, ImageDraw
from torch.utils.data import Dataset
from torchvision.transforms import functional as transforms

from translucent_surface_augmenter import apply_translucent_surface


# {
# 責務: [ FashionpediaTrainingDataset: 衣類画像と分類マスクの学習サンプルを供給する ]
# フィールド: [ dataset_root: 学習データのフォルダ, image_size: 学習画像の一辺, seed: 乱数の基準値, material_files: 透過素材の画像一覧, translucent_ratio: 透過合成を行う割合, files: ファイル名から画像パスへの辞書, samples: 画像パスと注釈の組の一覧 ]
# 処理: [ 1: 注釈から画像ごとの注釈を集める, 2: 画像ファイルと対応づける, 3: サンプル一覧を作る, 4: 要求に応じて先頭から件数を制限する ]
# }
class FashionpediaTrainingDataset(Dataset):
    """通常衣類画像へ半透明素材を合成し、元の分類マスクを正解として返す。"""

    # {
    #   責務: [__init__: 学習データの場所・サイズ・素材・透過の割合を受け取り、サンプル一覧を作る]
    #   処理: [1: 値を保存する, 2: 注釈を読む, 3: 画像ファイルの一覧を作る, 4: 最大件数までのサンプルを作る]
    #   引数: [dataset_root: 学習データのフォルダ, image_size: 学習画像の一辺, max_samples: 使う件数（0なら全件）, seed: 乱数の種, material_files: 透過素材の画像一覧, translucent_ratio: 透過合成を行う割合]
    #   戻り値: []
    #   エラー: [注釈ファイルが無い・読めない時は例外を投げる]
    # }
    def __init__(self, dataset_root: Path, image_size: int = 384, max_samples: int = 0, seed: int = 20260830,
                 material_files: list[Path] | None = None, translucent_ratio: float = 1.0):
        self.dataset_root = Path(dataset_root)
        self.image_size = image_size
        self.seed = seed
        self.material_files = list(material_files or [])
        self.translucent_ratio = translucent_ratio
        data = self._read_annotations()
        self.files = self._image_files()
        self.samples = self._samples(data, max_samples)

# {
# 責務: [ _read_annotations: 学習用注釈JSONを読み込む ]
# 処理: [ 1: 注釈ファイルのパスを組み立てる, 2: UTF-8で開く, 3: JSONを辞書として返す ]
# 引数: [ ]
# 戻り値: [ data: 注釈データの辞書 ]
# エラー: [ FileNotFoundError: 注釈ファイルが無い場合 ]
# }
    def _read_annotations(self) -> dict:
        path = self.dataset_root / "annotations" / "instances_attributes_train2020.json"
        with path.open(encoding="utf-8") as source:
            return json.load(source)

# {
# 責務: [ _image_files: 学習画像をファイル名から引ける辞書にする ]
# 処理: [ 1: 学習画像フォルダを再帰的に走査する, 2: jpg・jpeg・pngの通常ファイルを選ぶ, 3: ファイル名をキーにして返す ]
# 引数: [ ]
# 戻り値: [ files: ファイル名からパスへの辞書 ]
# }
    def _image_files(self) -> dict[str, Path]:
        root = self.dataset_root / "images" / "train2020"
        return {path.name: path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}}

# {
# 責務: [ _samples: 画像パスと注釈の組からサンプル一覧を作る ]
# 処理: [ 1: 画像IDごとに分類付きの注釈を集める, 2: 画像ファイルが見つかったものだけを組にする, 3: ファイル名順に並べ、最大件数があれば先頭から切る ]
# 引数: [ data: 注釈データの辞書, max_samples: 使う件数（0なら全件） ]
# 戻り値: [ samples: (画像パス, 注釈一覧)の一覧 ]
# }
    def _samples(self, data: dict, max_samples: int) -> list[tuple[Path, list[dict]]]:
        images = {item["id"]: item for item in data.get("images", []) if isinstance(item, dict) and "id" in item}
        grouped: dict[int, list[dict]] = defaultdict(list)
        for annotation in data.get("annotations", []):
            if isinstance(annotation, dict) and isinstance(annotation.get("segmentation"), list):
                grouped[annotation.get("image_id")].append(annotation)
        samples = []
        for image_id, annotations in grouped.items():
            image = images.get(image_id)
            path = self.files.get(image.get("file_name", "")) if image else None
            if path is not None:
                samples.append((path, annotations))
        samples.sort(key=lambda item: item[0].name)
        return samples[:max_samples] if max_samples else samples

# {
# 責務: [ _mask: 注釈のポリゴンから分類ラベルのマスクを作る ]
# 処理: [ 1: 面積の大きい順に並べる, 2: ラベル番号を求め範囲外を除く, 3: 各ポリゴンをラベル値で塗る ]
# 引数: [ size: 画像の大きさ（幅, 高さ）, annotations: 画像の注釈一覧 ]
# 戻り値: [ mask: ラベル値を持つL画像 ]
# }
    def _mask(self, size: tuple[int, int], annotations: list[dict]) -> Image.Image:
        mask = Image.new("L", size, 0)
        drawer = ImageDraw.Draw(mask)
        for annotation in sorted(annotations, key=lambda item: float(item.get("area", 0.0))):
            label = int(annotation.get("category_id", -1)) + 1
            if not 1 <= label <= 46:
                continue
            for polygon in annotation.get("segmentation", []):
                if isinstance(polygon, list) and len(polygon) >= 6:
                    drawer.polygon([(polygon[index], polygon[index + 1]) for index in range(0, len(polygon) - 1, 2)], fill=label)
        return mask

# {
# 責務: [ _tensor_image: 画像を学習サイズへ変換しImageNet基準で正規化する ]
# 処理: [ 1: 正方形の学習サイズへバイリニア拡大縮小する, 2: テンソルへ変換する, 3: ImageNetの平均と標準偏差で正規化する ]
# 引数: [ image: 入力のRGB画像 ]
# 戻り値: [ tensor: 正規化済みの画像テンソル ]
# }
    def _tensor_image(self, image: Image.Image) -> torch.Tensor:
        resized = image.resize((self.image_size, self.image_size), Image.Resampling.BILINEAR)
        return transforms.normalize(transforms.to_tensor(resized), mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225))

# {
# 責務: [ _tensor_mask: マスクを学習サイズへ変換しラベルのテンソルにする ]
# 処理: [ 1: 最近傍法で学習サイズへ縮小拡大する, 2: int64の配列にしてテンソルへ変換する ]
# 引数: [ mask: 分類ラベルのマスク ]
# 戻り値: [ tensor: int64のラベルテンソル ]
# }
    def _tensor_mask(self, mask: Image.Image) -> torch.Tensor:
        resized = mask.resize((self.image_size, self.image_size), Image.Resampling.NEAREST)
        return torch.from_numpy(np.asarray(resized, dtype=np.int64))

    # {
    #   責務: [_maybe_translucent: このサンプルへ半透明素材を重ねるかを割合に従って決め、重ねる時は素材を選んで合成する]
    #   処理: [1: 割合の乱数で重ねるか決める, 2: 素材があれば1枚を選んで開く, 3: 半透明合成を適用する]
    #   引数: [image: 元の衣類画像, randomizer: このサンプル専用の乱数]
    #   戻り値: [Image.Image: 合成後の画像（重ねない時は元の画像）]
    #   副作用: [素材の画像ファイルを開いて読む]
    # }
    def _maybe_translucent(self, image: Image.Image, randomizer: Random) -> Image.Image:
        """透過合成の割合に従い、このサンプルへ半透明素材を重ねるか決める。"""
        if randomizer.random() >= self.translucent_ratio:
            return image
        material = None
        if self.material_files:
            with Image.open(self.material_files[randomizer.randrange(len(self.material_files))]) as source:
                material = source.convert("RGB")
        return apply_translucent_surface(image, randomizer, material)

# {
# 責務: [ __len__: サンプル数を返す ]
# 処理: [ 1: サンプル一覧の長さを返す ]
# 引数: [ ]
# 戻り値: [ count: サンプル数 ]
# }
    def __len__(self) -> int:
        return len(self.samples)

# {
# 責務: [ __getitem__: 指定位置の画像・マスクを1サンプルとして返す ]
# 処理: [ 1: 画像を読みRGBにする, 2: 注釈から分類マスクを作る, 3: サンプルごとの乱数で透過合成を決める, 4: 画像とマスクをテンソルへ変換する ]
# 引数: [ index: サンプルの位置 ]
# 戻り値: [ sample: pixel_valuesとlabelsのテンソル辞書 ]
# 副作用: [ 画像ファイル: 読み込みのみ行う ]
# }
    def __getitem__(self, index: int) -> dict[str, torch.Tensor]:
        path, annotations = self.samples[index]
        with Image.open(path) as source:
            image = source.convert("RGB")
        mask = self._mask(image.size, annotations)
        randomizer = Random(self.seed + index)
        augmented = self._maybe_translucent(image, randomizer)
        return {"pixel_values": self._tensor_image(augmented), "labels": self._tensor_mask(mask)}
