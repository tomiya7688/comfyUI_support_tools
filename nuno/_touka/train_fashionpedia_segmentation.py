#!/usr/bin/env python3
"""半透明素材を合成したFashionpediaデータでToukaモデルを学習する。"""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timezone
from pathlib import Path

import torch
from torch import nn
from torch.optim import AdamW
from torch.utils.data import DataLoader, Subset

from fashionpedia_segmentation_model import MODEL_NAME, default_model_dir, save_model, create_model
from fashionpedia_training_dataset import FashionpediaTrainingDataset


# {
#   責務: [parse_args: 学習コマンドの引数を読み取る]
#   処理: [1: 学習条件の引数を定義する, 2: 引数を解析して返す]
#   引数: []
#   戻り値: [argparse.Namespace: 解析済みの引数]
#   補足: [--plan を指定すると、学習画面が保存した計画JSONから透過させる画像・透過素材・種類を読む]
# }
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Touka Fashionpedia segmentation training")
    parser.add_argument("--dataset-root", type=Path, default=Path(__file__).resolve().parents[2] / "user_data" / "input" / "image" / "dataset" / "fashionpedia")
    parser.add_argument("--model-dir", type=Path, default=default_model_dir())
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--image-size", type=int, default=384)
    parser.add_argument("--max-samples", type=int, default=0, help="0なら全画像を使う")
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--no-pretrained", action="store_true")
    parser.add_argument("--plan", type=Path, default=None, help="学習画面が保存した学習計画JSON。指定時は透過させる画像・透過素材・種類をここから読む")
    return parser.parse_args()


# {
#   責務: [load_plan: 学習画面が保存した計画JSONを読み、学習に使える条件か検証する]
#   処理: [1: JSONを読む, 2: 版を確認する, 3: 種類・フォルダを確認する]
#   引数: [path: 計画JSONのパス]
#   戻り値: [dict: 検証済みの計画]
# }
def load_plan(path: Path) -> dict:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if plan.get("version") != 1:
        raise ValueError("学習計画の版が対応していません")
    kinds = plan.get("kinds", {})
    if not (kinds.get("clothing_labels") or kinds.get("translucent_synthetic")):
        raise ValueError("学習データの種類が1つも選ばれていません")
    source = Path(plan.get("source_dir", ""))
    if not source.is_dir():
        raise ValueError(f"透過させる画像フォルダが見つかりません: {source}")
    material = plan.get("material_dir", "")
    # 保存後に素材フォルダが消えた・空になった場合も、学習前に検出する
    if material and not Path(material).is_dir():
        raise ValueError(f"透過素材の参考フォルダが見つかりません: {material}")
    return plan


# {
#   責務: [translucent_ratio_for: 選ばれた種類から、1枚に透過合成をかける割合を決める]
#   処理: [1: 透過合成だけなら1.0, 2: 通常画像だけなら0.0, 3: 両方なら0.5]
#   引数: [kinds: 計画のkinds辞書]
#   戻り値: [float: 透過合成をかける割合]
# }
def translucent_ratio_for(kinds: dict) -> float:
    clothing = bool(kinds.get("clothing_labels"))
    synthetic = bool(kinds.get("translucent_synthetic"))
    if synthetic and clothing:
        return 0.5
    return 1.0 if synthetic else 0.0


# {
#   責務: [list_material_files: 透過素材の参考フォルダの画像ファイル一覧を作る]
#   処理: [1: フォルダが未指定なら空を返す, 2: 対応する拡張子の画像を名前順に集める]
#   引数: [folder: 透過素材の参考フォルダ（空文字は未指定）]
#   戻り値: [list[Path]: 画像ファイルの一覧]
# }
def list_material_files(folder: str) -> list[Path]:
    if not folder:
        return []
    root = Path(folder)
    return sorted(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"})


def validate_args(args: argparse.Namespace) -> None:
    if args.epochs <= 0 or args.batch_size <= 0 or args.image_size < 128:
        raise ValueError("epochs、batch-sizeは1以上、image-sizeは128以上で指定してください")
    if not 0.0 < args.validation_ratio < 0.5:
        raise ValueError("validation-ratioは0より大きく0.5未満で指定してください")


def split_indices(count: int, ratio: float) -> tuple[list[int], list[int]]:
    if count < 2:
        raise ValueError("学習には有効な画像が2枚以上必要です")
    indices = list(range(count))
    random.Random(20260830).shuffle(indices)
    validation_count = max(1, round(count * ratio))
    return indices[validation_count:], indices[:validation_count]


def loader(dataset, indices: list[int], batch_size: int, shuffle: bool) -> DataLoader:
    return DataLoader(Subset(dataset, indices), batch_size=batch_size, shuffle=shuffle, num_workers=0, pin_memory=torch.cuda.is_available())


def batch_loss(model, batch: dict, criterion, device) -> torch.Tensor:
    pixels = batch["pixel_values"].to(device, non_blocking=True)
    labels = batch["labels"].to(device, non_blocking=True)
    logits = model(pixels)["out"]
    return criterion(logits, labels)


def freeze_batch_norm(model) -> None:
    for module in model.modules():
        if isinstance(module, nn.modules.batchnorm._BatchNorm):
            module.eval()


def train_epoch(model, batches, optimizer, criterion, device) -> float:
    model.train()
    freeze_batch_norm(model)
    total = 0.0
    for batch in batches:
        optimizer.zero_grad(set_to_none=True)
        loss = batch_loss(model, batch, criterion, device)
        loss.backward()
        optimizer.step()
        total += float(loss.detach().cpu())
    return total / max(1, len(batches))


def validation_loss(model, batches, criterion, device) -> float:
    model.eval()
    total = 0.0
    with torch.no_grad():
        for batch in batches:
            total += float(batch_loss(model, batch, criterion, device).detach().cpu())
    return total / max(1, len(batches))


# {
#   責務: [main: 学習データを用意し、モデルを学習して保存する]
#   処理: [1: 引数と計画を読んで検証する, 2: 透過素材の参考フォルダを確認する, 3: データセットと分割を作る, 4: エポックごとに学習・検証する, 5: モデルと結果を保存する]
#   引数: []
#   戻り値: []
#   エラー: [計画で指定された透過素材フォルダに画像が無い時は学習を始めず ValueError を投げる]
#   副作用: [学習済みモデルとメタデータを保存し、進捗を標準出力へ出す]
# }
def main() -> None:
    args = parse_args()
    validate_args(args)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    plan = load_plan(args.plan) if args.plan else None
    if plan is not None:
        args.dataset_root = Path(plan["source_dir"])
    material_files = list_material_files(plan["material_dir"]) if plan else []
    # 計画で透過素材フォルダを指定したのに画像が無い場合は、単色へ黙って変えず止める
    if plan and plan["material_dir"] and not material_files:
        raise ValueError(f"透過素材の参考フォルダに画像がありません: {plan['material_dir']}")
    ratio = translucent_ratio_for(plan["kinds"]) if plan else 1.0
    dataset = FashionpediaTrainingDataset(args.dataset_root, image_size=args.image_size, max_samples=args.max_samples,
                                          material_files=material_files, translucent_ratio=ratio)
    train_indices, validation_indices = split_indices(len(dataset), args.validation_ratio)
    train_batches = loader(dataset, train_indices, args.batch_size, True)
    validation_batches = loader(dataset, validation_indices, args.batch_size, False)
    model = create_model(pretrained=not args.no_pretrained).to(device)
    optimizer = AdamW(model.parameters(), lr=args.learning_rate, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()
    history = []
    for epoch in range(1, args.epochs + 1):
        dataset.seed = 20260830 + epoch * max(1, len(dataset))
        train_loss = train_epoch(model, train_batches, optimizer, criterion, device)
        validation = validation_loss(model, validation_batches, criterion, device)
        history.append({"epoch": epoch, "train_loss": train_loss, "validation_loss": validation})
        print(f"epoch={epoch} train_loss={train_loss:.5f} validation_loss={validation:.5f}", flush=True)
    metadata = {"name": MODEL_NAME, "architecture": "DeepLabV3 MobileNetV3 Large", "dataset": "Fashionpedia 46 classes + background", "device": str(device), "image_size": args.image_size, "batch_size": args.batch_size, "epochs": args.epochs, "pretrained": not args.no_pretrained, "created_at": datetime.now(timezone.utc).isoformat(), "history": history, "training_plan": plan}
    model_path = save_model(model, args.model_dir, metadata)
    print(json.dumps({"model": str(model_path), "metadata": str(args.model_dir / 'metadata.json')}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
