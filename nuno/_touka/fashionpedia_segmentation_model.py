"""Touka用Fashionpediaセグメンテーションモデルの生成と保存。"""

from __future__ import annotations

import json
import os
from pathlib import Path


CLASS_COUNT = 47
MODEL_NAME = "fashionpedia_deeplabv3_mobilenetv3"


# {
# 責務: [ project_root: リポジトリのルートフォルダを返す ]
# 処理: [ 1: このファイルの場所から上へ2階層たどる ]
# 引数: [ ]
# 戻り値: [ path: プロジェクトのルートパス ]
# }
def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


# {
# 責務: [ default_model_dir: 既定のFashionpediaモデル保存先を返す ]
# 処理: [ 1: ルートからuser_data/input/models/touka/モデル名のパスを組み立てる ]
# 引数: [ ]
# 戻り値: [ path: 既定のモデル保存先 ]
# }
def default_model_dir() -> Path:
    return project_root() / "user_data" / "input" / "models" / "touka" / MODEL_NAME


# {
# 責務: [ configure_torch_cache: PyTorchの重みキャッシュ先を作成し環境変数へ設定する ]
# 処理: [ 1: キャッシュフォルダを作る, 2: TORCH_HOMEが未設定なら既定値として設定する, 3: キャッシュパスを返す ]
# 引数: [ ]
# 戻り値: [ cache: キャッシュフォルダのパス ]
# 副作用: [ 環境変数TORCH_HOME: 未設定の場合だけキャッシュ先を設定する, キャッシュフォルダ: 存在しなければ作成する ]
# }
def configure_torch_cache() -> Path:
    cache = project_root() / "user_data" / "input" / "models" / "touka" / "torch_cache"
    cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TORCH_HOME", str(cache))
    return cache


# {
# 責務: [ create_model: 47クラスのDeepLabV3 MobileNetV3モデルを作る ]
# 処理: [ 1: キャッシュ先を設定する, 2: 必要なtorchとtorchvisionの部品を読み込む, 3: backboneの事前学習重みを指定に応じて選ぶ, 4: 分類器の最終層を47クラスへ置き換える, 5: 補助分類器があれば同じく置き換える ]
# 引数: [ pretrained: backboneに事前学習重みを使うか ]
# 戻り値: [ model: 分類数47のモデル ]
# 副作用: [ キャッシュフォルダ: 事前学習重みを取得・保存することがある ]
# }
def create_model(pretrained: bool = True):
    configure_torch_cache()
    from torch import nn
    from torchvision.models import MobileNet_V3_Large_Weights
    from torchvision.models.segmentation import deeplabv3_mobilenet_v3_large

    backbone_weights = MobileNet_V3_Large_Weights.DEFAULT if pretrained else None
    model = deeplabv3_mobilenet_v3_large(weights=None, weights_backbone=backbone_weights)
    model.classifier[-1] = nn.Conv2d(model.classifier[-1].in_channels, CLASS_COUNT, kernel_size=1)
    if model.aux_classifier is not None:
        model.aux_classifier[-1] = nn.Conv2d(model.aux_classifier[-1].in_channels, CLASS_COUNT, kernel_size=1)
    return model


# {
# 責務: [ save_model: 学習済みモデルをmetadata付きで1ファイルに原子的に保存し、metadata.jsonを参照用に書き出す ]
# 処理: [ 1: 保存先を作る, 2: 重みとmetadataをmodel.pt.tmpへ書いてmodel.ptへ置き換える, 3: metadata.jsonを参照用に書く ]
# 引数: [ model: 保存するモデル, directory: 保存先フォルダ, metadata: 学習条件などの辞書 ]
# 戻り値: [ path: 保存したmodel.ptのパス ]
# 副作用: [ directory: model.pt と metadata.json を書き換える ]
# 補足: [ 1: metadataはmodel.ptの中にも入れ、重みと同じ1ファイルで原子的に置き換える。metadata.jsonは参照用の写しで、中断時は古いことがあるため正は model.pt 内の metadata とする ]
# }
def save_model(model, directory: Path, metadata: dict) -> Path:
    import torch

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "model.pt"
    meta_path = directory / "metadata.json"
    tmp_model = directory / "model.pt.tmp"
    tmp_meta = directory / "metadata.json.tmp"
    checkpoint = {"model_state": model.state_dict(), "class_count": CLASS_COUNT, "metadata": metadata}
    torch.save(checkpoint, tmp_model)
    tmp_model.replace(path)
    tmp_meta.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_meta.replace(meta_path)
    return path


# {
# 責務: [ load_model: 保存済みのモデルを指定デバイスへ読み込み評価モードにする ]
# 処理: [ 1: model.ptを重みのみ読み込み形式で開く, 2: 分類数が47か検査する, 3: モデルを作り重みを読み込む, 4: デバイスへ移し評価モードにする ]
# 引数: [ directory: モデル保存先フォルダ, device: 読み込み先のtorchデバイス ]
# 戻り値: [ model: 評価モードのモデル ]
# エラー: [ ValueError: 分類数が47と一致しない場合 ]
# }
def load_model(directory: Path, device):
    import torch

    checkpoint = torch.load(Path(directory) / "model.pt", map_location=device, weights_only=True)
    if checkpoint.get("class_count") != CLASS_COUNT:
        raise ValueError("Fashionpediaモデルの分類数が一致しません")
    model = create_model(pretrained=False)
    model.load_state_dict(checkpoint["model_state"])
    return model.to(device).eval()
