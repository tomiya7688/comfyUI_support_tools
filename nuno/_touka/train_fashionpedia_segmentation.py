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
from touka_training_runtime import (
    RuntimeConfig,
    group_weight,
    loader_kwargs,
    resolve_runtime,
    should_step,
)


# {
#   責務: [parse_args: 学習コマンドの引数を読み取る]
#   処理: [1: 学習条件の引数を定義する, 2: 引数を解析して返す]
#   引数: []
#   戻り値: [argparse.Namespace: 解析済みの引数]
#   補足: [--plan を指定すると、学習画面が保存した計画JSONから透過させる画像・透過素材・種類を読む]
# }
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Touka Fashionpedia segmentation training")
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=Path(__file__).resolve().parents[2]
        / "user_data"
        / "input"
        / "image"
        / "dataset"
        / "fashionpedia",
    )
    parser.add_argument("--model-dir", type=Path, default=default_model_dir())
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--image-size", type=int, default=384)
    parser.add_argument("--max-samples", type=int, default=0, help="0なら全画像を使う")
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--no-pretrained", action="store_true")
    parser.add_argument(
        "--amp",
        choices=("auto", "on", "off"),
        default="auto",
        help="fp16混合精度。autoはCUDAのとき有効",
    )
    parser.add_argument(
        "--grad-accum-steps", type=int, default=1, help="勾配累積回数。実効バッチ=batch-size×この値"
    )
    parser.add_argument(
        "--gradient-checkpointing",
        action="store_true",
        help="バックボーンの勾配チェックポイントでVRAMを節約する",
    )
    parser.add_argument("--num-workers", type=int, default=-1, help="-1なら自動(CUDA時のみ最大2)")
    parser.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="学習画面が保存した学習計画JSON。指定時は透過させる画像・透過素材・種類をここから読む",
    )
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
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )


# {
# 責務: [ validate_args: 学習引数の範囲を検査し、不正なら止める ]
# 処理: [ 1: エポック数・バッチ数・画像サイズを検査, 2: 累積回数を検査, 3: 検証割合を検査 ]
# 引数: [ args: parse_argsの結果 ]
# 戻り値: []
# エラー: [ 範囲外の値はValueErrorを投げる ]
# }
def validate_args(args: argparse.Namespace) -> None:
    if args.epochs <= 0 or args.batch_size <= 0 or args.image_size < 128:
        raise ValueError("epochs、batch-sizeは1以上、image-sizeは128以上で指定してください")
    if args.grad_accum_steps <= 0:
        raise ValueError("grad-accum-stepsは1以上で指定してください")
    if not 0.0 < args.validation_ratio < 0.5:
        raise ValueError("validation-ratioは0より大きく0.5未満で指定してください")


# {
# 責務: [ split_indices: 全件のインデックスを学習用と検証用に分ける ]
# 処理: [ 1: 検証件数を割合から決める, 2: 先頭を学習・末尾を検証に割り当てる ]
# 引数: [ count: 全件数, ratio: 検証に使う割合 ]
# 戻り値: [ train, validation: 学習用と検証用のインデックス一覧 ]
# }
def split_indices(count: int, ratio: float) -> tuple[list[int], list[int]]:
    if count < 2:
        raise ValueError("学習には有効な画像が2枚以上必要です")
    indices = list(range(count))
    random.Random(20260830).shuffle(indices)
    validation_count = max(1, round(count * ratio))
    return indices[validation_count:], indices[:validation_count]


# {
# 責務: [ loader: データセットの一部からDataLoaderを作る ]
# 処理: [ 1: Subsetを作る, 2: RuntimeConfigのworker数・pin_memoryを付けてDataLoader化する ]
# 引数: [ dataset: 元データセット, indices: 使う添字, batch_size: バッチ数, shuffle: 並べ替えるか, runtime: RuntimeConfig ]
# 戻り値: [ loader: DataLoader ]
# }
def loader(
    dataset, indices: list[int], batch_size: int, shuffle: bool, runtime: RuntimeConfig
) -> DataLoader:
    return DataLoader(
        Subset(dataset, indices), batch_size=batch_size, shuffle=shuffle, **loader_kwargs(runtime)
    )


# {
# 責務: [ batch_loss: 1バッチの損失を(有効ならfp16 autocastで)計算する ]
# 処理: [ 1: non_blockingでデバイスへ転送, 2: autocast内で順伝播, 3: 損失はfloat32で計算 ]
# 引数: [ model: セグメンテーションモデル, batch: pixel_valuesとlabels, criterion: 損失関数, device: torch.device, runtime: RuntimeConfig ]
# 戻り値: [ loss: スカラー損失 ]
# }
def batch_loss(model, batch: dict, criterion, device, runtime: RuntimeConfig) -> torch.Tensor:
    pixels = batch["pixel_values"].to(device, non_blocking=runtime.non_blocking)
    labels = batch["labels"].to(device, non_blocking=runtime.non_blocking)
    with torch.autocast(
        device_type=runtime.device_type, dtype=torch.float16, enabled=runtime.use_amp
    ):
        logits = model(pixels)["out"]
    return criterion(logits.float(), labels)


# {
# 責務: [ enable_backbone_checkpointing: バックボーンの順伝播を勾配チェックポイント化してVRAMを節約する ]
# 処理: [ 1: backboneが無ければFalseを返す, 2: backbone.forwardを学習中だけtorch.utils.checkpoint経由にする ]
# 引数: [ model: backboneを持つモデル ]
# 戻り値: [ enabled: 対応していて有効化したか ]
# 副作用: [ model.backbone.forward: チェックポイント付きに差し替える ]
# 補足: [ 1: BatchNormは固定(eval)のため再計算しても統計が変わらない ]
# }
def enable_backbone_checkpointing(model) -> bool:
    backbone = getattr(model, "backbone", None)
    if backbone is None:
        return False
    from torch.utils.checkpoint import checkpoint

    original = backbone.forward

    # {
    #   責務: [wrapped: backboneの順伝播を、学習中だけ勾配チェックポイント経由にする]
    #   処理: [1: 学習中かつbackboneが学習モードならcheckpointで包む, 2: それ以外は元の順伝播を返す]
    #   引数: [x: backboneの入力テンソル]
    #   戻り値: [backboneの出力]
    # }
    def wrapped(x):
        if torch.is_grad_enabled() and backbone.training:
            return checkpoint(original, x, use_reentrant=False)
        return original(x)

    backbone.forward = wrapped
    return True


# {
# 責務: [ freeze_batch_norm: BatchNormの統計を固定し、学習中も移動平均を更新させない ]
# 処理: [ 1: モデル内のBatchNormを探す, 2: 見つけたモジュールをevalにする ]
# 引数: [ model: 対象モデル ]
# 戻り値: []
# 副作用: [ model: BatchNormのモードを変更する ]
# }
def freeze_batch_norm(model) -> None:
    for module in model.modules():
        if isinstance(module, nn.modules.batchnorm._BatchNorm):
            module.eval()


# {
# 責務: [ train_epoch: 1エポック学習する。fp16 AMPと勾配累積に対応 ]
# 処理: [ 1: BN固定でtrainモードにする, 2: バッチ損失に画像数の比率(グループ内で合計1)を掛けscaler経由でbackward, 3: 累積回数または最終バッチでstep/update, 4: 平均損失を返す ]
# 引数: [ model: モデル, batches: DataLoader, optimizer: 最適化器, criterion: 損失関数, device: torch.device, runtime: RuntimeConfig, scaler: GradScaler(AMP無効時は素通し), accum_steps: 勾配累積回数 ]
# 戻り値: [ mean_loss: 累積で割る前の平均損失 ]
# 副作用: [ model: 重みを更新, optimizer: 状態を更新 ]
# }
def train_epoch(
    model,
    batches,
    optimizer,
    criterion,
    device,
    runtime: RuntimeConfig,
    scaler,
    accum_steps: int = 1,
) -> float:
    model.train()
    freeze_batch_norm(model)
    total = 0.0
    count = len(batches)
    optimizer.zero_grad(set_to_none=True)
    for index, batch in enumerate(batches):
        loss = batch_loss(model, batch, criterion, device, runtime)
        weight = group_weight(index, count, batches.batch_size, len(batches.dataset), accum_steps)
        scaler.scale(loss * weight).backward()
        if should_step(index, count, accum_steps):
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
        total += float(loss.detach().cpu())
    return total / max(1, count)


# {
# 責務: [ validation_loss: 検証損失の平均を勾配なしで計算する ]
# 処理: [ 1: evalモードでno_gradにする, 2: batch_lossを平均する ]
# 引数: [ model: モデル, batches: DataLoader, criterion: 損失関数, device: torch.device, runtime: RuntimeConfig ]
# 戻り値: [ mean_loss: 平均検証損失 ]
# }
def validation_loss(model, batches, criterion, device, runtime: RuntimeConfig) -> float:
    model.eval()
    total = 0.0
    with torch.no_grad():
        for batch in batches:
            total += float(batch_loss(model, batch, criterion, device, runtime).detach().cpu())
    return total / max(1, len(batches))


# {
# 責務: [ main: 引数を解釈し、GPU優先で学習してモデルとmetadataを保存する ]
# 処理: [ 1: RuntimeConfigを決めcuDNN benchmarkを有効化, 2: データ分割とDataLoader作成, 3: モデル・GradScaler・最適化器を用意, 4: エポックごとに学習と検証, 5: モデルとmetadata(実効バッチ・AMP・チェックポイント)を保存 ]
# 引数: []
# 戻り値: []
# 副作用: [ model_dir: model.ptとmetadata.jsonを書き込む, stdout: エポックごとの損失を出力 ]
# エラー: [計画で指定された透過素材フォルダに画像が無い時は学習を始めず ValueError を投げる]
# 補足: [ 1: 実行は共通キュー(gpu-training)経由で行う ]
# }
def main() -> None:
    args = parse_args()
    validate_args(args)
    runtime = resolve_runtime(torch.cuda.is_available(), args.amp, args.num_workers)
    device = torch.device(runtime.device_type)
    if runtime.device_type == "cuda":
        torch.backends.cudnn.benchmark = True
    plan = load_plan(args.plan) if args.plan else None
    if plan is not None:
        args.dataset_root = Path(plan["source_dir"])
    material_files = list_material_files(plan["material_dir"]) if plan else []
    # 計画で透過素材フォルダを指定したのに画像が無い場合は、単色へ黙って変えず止める
    if plan and plan["material_dir"] and not material_files:
        raise ValueError(f"透過素材の参考フォルダに画像がありません: {plan['material_dir']}")
    ratio = translucent_ratio_for(plan["kinds"]) if plan else 1.0
    dataset = FashionpediaTrainingDataset(
        args.dataset_root,
        image_size=args.image_size,
        max_samples=args.max_samples,
        material_files=material_files,
        translucent_ratio=ratio,
    )
    train_indices, validation_indices = split_indices(len(dataset), args.validation_ratio)
    train_batches = loader(dataset, train_indices, args.batch_size, True, runtime)
    validation_batches = loader(dataset, validation_indices, args.batch_size, False, runtime)
    model = create_model(pretrained=not args.no_pretrained).to(device)
    checkpointing = args.gradient_checkpointing and enable_backbone_checkpointing(model)
    scaler = torch.amp.GradScaler(runtime.device_type, enabled=runtime.use_amp)
    optimizer = AdamW(model.parameters(), lr=args.learning_rate, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()
    history = []
    for epoch in range(1, args.epochs + 1):
        dataset.seed = 20260830 + epoch * max(1, len(dataset))
        train_loss = train_epoch(
            model,
            train_batches,
            optimizer,
            criterion,
            device,
            runtime,
            scaler,
            args.grad_accum_steps,
        )
        validation = validation_loss(model, validation_batches, criterion, device, runtime)
        history.append({"epoch": epoch, "train_loss": train_loss, "validation_loss": validation})
        print(
            f"epoch={epoch} train_loss={train_loss:.5f} validation_loss={validation:.5f}",
            flush=True,
        )
    metadata = {
        "name": MODEL_NAME,
        "architecture": "DeepLabV3 MobileNetV3 Large",
        "dataset": "Fashionpedia 46 classes + background",
        "device": str(device),
        "image_size": args.image_size,
        "batch_size": args.batch_size,
        "grad_accum_steps": args.grad_accum_steps,
        "effective_batch_size": args.batch_size * args.grad_accum_steps,
        "amp_fp16": runtime.use_amp,
        "gradient_checkpointing": checkpointing,
        "num_workers": runtime.num_workers,
        "epochs": args.epochs,
        "pretrained": not args.no_pretrained,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "history": history,
        "training_plan": plan,
    }
    model_path = save_model(model, args.model_dir, metadata)
    print(
        json.dumps(
            {"model": str(model_path), "metadata": str(args.model_dir / "metadata.json")},
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
