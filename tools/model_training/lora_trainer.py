"""モデル学習（LoRA）の実行本体。自動で用意された専用環境の中で動く。

GUIの側とはJSONの計画ファイルだけで受け渡す。GUI側のモジュールは読み込まない。
計算の場所は GPU（CUDA・Apple の MPS）を優先し、無ければ CPU を使う。
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import random
import sys
import time
from pathlib import Path

PLAN_VERSION = 1
SUPPORTED_FAMILIES = ("sd15", "sdxl")
SUPPORTED_ENGINES = ("in_app",)
SUPPORTED_DEVICES = ("auto", "cuda", "mps", "cpu")
SUPPORTED_METHODS = ("lora", "full")
# 全重みの学習で使ってよい空きメモリの割合（scripts/backend/model_training_memory.py と同じ値）
USABLE_MEMORY_FRACTION = 0.9
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
LORA_TARGET_MODULES = ["to_q", "to_k", "to_v", "to_out.0"]
STATUS_NAME = "training_status.json"
LOCK_NAME = "training.lock"


# {
#   責務: [validate_output_name: 出力ファイル名が1つのファイル名として安全かを確かめる]
#   処理: [1: 文字列かを確かめる, 2: パス区切りや親フォルダ指定を拒む, 3: safetensors の拡張子を求める]
#   引数: [name: 出力ファイル名]
#   戻り値: []
#   エラー: [不正な名前の時は ValueError を出す]
# }
def validate_output_name(name: object) -> None:
    if not isinstance(name, str) or not name:
        raise ValueError("出力ファイル名が空です")
    if "/" in name or "\\" in name or name in (".", "..") or Path(name).name != name:
        raise ValueError(f"出力ファイル名にフォルダの指定は使えません: {name}")
    if not name.endswith(".safetensors"):
        raise ValueError("出力ファイル名は .safetensors で終えてください")


# {
#   責務: [load_plan: 計画JSONを読み、学習に必要な項目と値の範囲が正しいかを確かめる]
#   処理: [1: JSONを読み辞書か確かめる, 2: 版と必須項目を確かめる, 3: 方式・系統・装置を確かめる, 4: 数値の範囲と出力名を確かめる]
#   引数: [path: 計画JSONのパス]
#   戻り値: [dict: 検証済みの計画]
#   エラー: [不備があれば ValueError を出す]
# }
def load_plan(path: Path) -> dict:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(plan, dict):
        raise ValueError("計画は JSON のオブジェクトにしてください")
    if plan.get("version") != PLAN_VERSION:
        raise ValueError(f"対応していない計画の版です: {plan.get('version')}")
    for key in (
        "base_model",
        "family",
        "engine",
        "data_dir",
        "output_dir",
        "output_name",
        "steps",
        "rank",
        "learning_rate",
        "resolution",
    ):
        if key not in plan:
            raise ValueError(f"計画に必要な項目がありません: {key}")
    if plan["engine"] not in SUPPORTED_ENGINES:
        raise ValueError(f"対応していない学習方式です: {plan['engine']}")
    if plan["family"] not in SUPPORTED_FAMILIES:
        raise ValueError(f"対応していないモデルの系統です: {plan['family']}")
    if str(plan["base_model"]).lower().endswith(".ckpt"):
        raise ValueError(".ckpt は安全に読めないため使えません。safetensors を選んでください")
    if plan.get("device", "auto") not in SUPPORTED_DEVICES:
        raise ValueError(f"対応していない装置です: {plan.get('device')}")
    if int(plan["steps"]) <= 0 or int(plan["rank"]) <= 0 or int(plan.get("batch_size", 1)) <= 0:
        raise ValueError("ステップ数・rank・バッチサイズは1以上にしてください")
    learning_rate = float(plan["learning_rate"])
    if not math.isfinite(learning_rate) or learning_rate <= 0:
        raise ValueError("学習率は0より大きい有限の数にしてください")
    resolution = int(plan["resolution"])
    if resolution <= 0 or resolution % 8 != 0:
        raise ValueError("解像度は8の倍数の正の数にしてください")
    method = plan.get("method", "lora")
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"対応していない学習の方法です: {method}")
    if method == "full":
        if not isinstance(plan.get("required_bytes"), int) or plan["required_bytes"] <= 0:
            raise ValueError("全重みの学習には required_bytes（必要メモリの見積もり）が要ります")
        full_rate = float(plan.get("full_learning_rate", 0))
        if not math.isfinite(full_rate) or full_rate <= 0:
            raise ValueError("全重みの学習率は0より大きい有限の数にしてください")
    validate_output_name(plan["output_name"])
    return plan


# {
#   責務: [choose_device: 使う計算装置を決める。GPUがあればGPUを優先する]
#   処理: [1: CUDAが使えればcudaを返す, 2: Apple の MPS が使えればmpsを返す, 3: どちらも無ければcpuを返す]
#   引数: [requested: 利用者の指定（auto・cuda・mps・cpu）]
#   戻り値: [str: 使う装置の名前]
#   エラー: [指定した装置が使えない時は RuntimeError を出す]
# }
def choose_device(requested: str = "auto") -> str:
    import torch

    if requested not in SUPPORTED_DEVICES:
        raise ValueError(f"対応していない装置です: {requested}")
    cuda_ok = torch.cuda.is_available()
    mps_ok = getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available()
    if requested == "auto":
        return "cuda" if cuda_ok else ("mps" if mps_ok else "cpu")
    if requested == "cuda" and not cuda_ok:
        raise RuntimeError("CUDA が使えないため、cuda を指定できません")
    if requested == "mps" and not mps_ok:
        raise RuntimeError("MPS が使えないため、mps を指定できません")
    return requested


# {
#   責務: [collect_samples: 画像とキャプションの組を集める]
#   処理: [1: 画像フォルダを再帰的に調べる, 2: 同名の .txt をキャプションとして読む, 3: キャプションが無い画像は空の文字として扱う]
#   引数: [data_dir: 画像とキャプションのフォルダ]
#   戻り値: [list[tuple[Path, str]]: 画像のパスとキャプションの組]
#   エラー: [使える画像が1枚も無い時は ValueError を出す]
# }
def collect_samples(data_dir: Path) -> list[tuple[Path, str]]:
    samples: list[tuple[Path, str]] = []
    for image in sorted(Path(data_dir).rglob("*")):
        if not image.is_file() or image.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        caption_file = image.with_suffix(".txt")
        caption = caption_file.read_text(encoding="utf-8").strip() if caption_file.is_file() else ""
        samples.append((image, caption))
    if not samples:
        raise ValueError(f"学習に使える画像がありません: {data_dir}")
    return samples


# {
#   責務: [load_base_pipeline: 元になるモデルを読み込む。フォルダ形式と safetensors 単体ファイルの両方に対応する]
#   処理: [1: 系統に合うパイプラインを選ぶ, 2: safetensors 単体なら from_single_file、それ以外は from_pretrained で読む]
#   引数: [base_model: モデルのフォルダまたはsafetensorsファイル, family: sd15 または sdxl, dtype: 重みの型]
#   戻り値: [object: 読み込んだパイプライン]
#   エラー: [.ckpt は読まずに ValueError を出す]
# }
def load_base_pipeline(base_model: str, family: str, dtype):
    from diffusers import StableDiffusionPipeline, StableDiffusionXLPipeline

    if base_model.lower().endswith(".ckpt"):
        raise ValueError(".ckpt は安全に読めないため使えません")
    pipeline_class = StableDiffusionXLPipeline if family == "sdxl" else StableDiffusionPipeline
    path = Path(base_model)
    if path.is_file() and path.suffix.lower() == ".safetensors":
        return pipeline_class.from_single_file(str(path), torch_dtype=dtype)
    # フォルダまたは Hugging Face のリポジトリ名は from_pretrained で読む
    return pipeline_class.from_pretrained(base_model, torch_dtype=dtype, safety_checker=None)


# {
#   責務: [encode_prompts: キャプションを text encoder の出力へ変換する（SDXL は2つ分を連結する）]
#   処理: [1: 各 text encoder で token 化する, 2: SD1.5 は最終層、SDXL は末尾から2番目の層を埋め込みにする, 3: SDXL なら連結し pooled 出力も返す]
#   引数: [pipe: パイプライン, captions: キャプションの一覧, device: 計算装置, family: sd15 または sdxl]
#   戻り値: [tuple[torch.Tensor, object]: 埋め込みと、SDXL の pooled 出力（SD1.5 は None）]
# }
def encode_prompts(pipe, captions: list[str], device: str, family: str):
    import torch

    encoders = [(pipe.tokenizer, pipe.text_encoder)]
    if getattr(pipe, "text_encoder_2", None) is not None:
        encoders.append((pipe.tokenizer_2, pipe.text_encoder_2))
    hidden_parts = []
    pooled = None
    for index, (tokenizer, encoder) in enumerate(encoders):
        tokens = tokenizer(
            captions,
            padding="max_length",
            max_length=tokenizer.model_max_length,
            truncation=True,
            return_tensors="pt",
        ).input_ids.to(device)
        with torch.no_grad():
            output = encoder(tokens, output_hidden_states=True)
        # SD1.5 は最終層（last_hidden_state）、SDXL は末尾から2番目の層を使う（diffusers の学習と同じ）
        if family == "sdxl":
            hidden_parts.append(output.hidden_states[-2])
        else:
            hidden_parts.append(output[0])
        if index == 1:
            pooled = output[0]
    return torch.cat(hidden_parts, dim=-1), pooled


# {
#   責務: [encode_images: 画像を VAE の潜在表現へ変換し、SDXL の条件に使う元の大きさと切り抜き位置も返す]
#   処理: [1: 画像を読み正方形に中央で切り抜いて解像度へ縮小する, 2: 画素を -1〜1 へ直す, 3: VAE で潜在表現を作る, 4: 元の大きさと切り抜き位置を記録する]
#   引数: [pipe: パイプライン, samples: 画像とキャプション, resolution: 解像度, device: 計算装置, dtype: 型]
#   戻り値: [tuple[torch.Tensor, list[tuple[int, int, int, int]]]: 潜在表現の並びと、各画像の（元の高さ・幅・切り抜きの上・左）]
# }
def encode_images(pipe, samples, resolution: int, device: str, dtype):
    import numpy as np
    import torch
    from PIL import Image

    latents = []
    geometry: list[tuple[int, int, int, int]] = []
    for image_path, _ in samples:
        with Image.open(image_path) as source:
            image = source.convert("RGB")
        orig_height, orig_width = image.height, image.width
        # SDXL の流儀に合わせ、短い辺を解像度へ縮めてから中央で切り抜く。
        # 切り抜き位置は縮めた後の座標で記録する（time_ids はこの座標を使う）
        scale = resolution / min(orig_height, orig_width)
        new_width = max(resolution, round(orig_width * scale))
        new_height = max(resolution, round(orig_height * scale))
        image = image.resize((new_width, new_height), Image.BICUBIC)
        top = (new_height - resolution) // 2
        left = (new_width - resolution) // 2
        geometry.append((orig_height, orig_width, top, left))
        image = image.crop((left, top, left + resolution, top + resolution))
        array = np.asarray(image).astype("float32") / 127.5 - 1.0
        tensor = (
            torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0).to(device=device, dtype=dtype)
        )
        with torch.no_grad():
            # 画像ごとに CPU へ移してから保持する（件数が多い時に装置のメモリを圧迫しない）
            latent = pipe.vae.encode(tensor).latent_dist.sample() * pipe.vae.config.scaling_factor
            latents.append(latent.cpu())
    return torch.cat(latents, dim=0), geometry


# {
#   責務: [add_lora: UNetにLoRAの層を付け、学習させる重みだけを有効にする]
#   処理: [1: LoRAの設定を作る, 2: UNetへアダプタを追加する, 3: LoRAの重みだけ学習可能にして返す]
#   引数: [unet: UNet, rank: LoRAのrank]
#   戻り値: [list[torch.nn.Parameter]: 学習させる重みの一覧]
# }
def add_lora(unet, rank: int) -> list:
    from peft import LoraConfig

    config = LoraConfig(
        r=rank, lora_alpha=rank, init_lora_weights="gaussian", target_modules=LORA_TARGET_MODULES
    )
    unet.add_adapter(config)
    trainable = [param for param in unet.parameters() if param.requires_grad]
    for param in trainable:
        param.data = param.data.float()
    return trainable


# {
#   責務: [save_lora: 学習したLoRAを safetensors として保存する。既存の同名ファイルは上書きしない]
#   処理: [1: 出力フォルダを作る, 2: 同名ファイルが無いか確かめる, 3: UNetのLoRA重みを取り出す, 4: diffusers の形式で保存する]
#   引数: [pipe_class: パイプラインの種類, unet: LoRAを付けたUNet, output_dir: 保存先, name: ファイル名]
#   戻り値: [Path: 保存したファイル]
#   エラー: [同名のファイルが既にあれば FileExistsError を出す]
# }
def save_lora(pipe_class, unet, output_dir: Path, name: str) -> Path:
    from peft.utils import get_peft_model_state_dict

    validate_output_name(name)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / name
    if target.exists():
        raise FileExistsError(f"同じ名前の LoRA が既にあります。別の出力名にしてください: {target}")
    state_dict = get_peft_model_state_dict(unet)
    pipe_class.save_lora_weights(
        save_directory=str(output_dir),
        unet_lora_layers=state_dict,
        weight_name=name,
        safe_serialization=True,
    )
    return target


# {
#   責務: [verify_saved_lora: 保存した LoRA の中身が有効かを確かめる（キーの存在と数値の有限性）]
#   処理: [1: safetensors として読む, 2: LoRA の重みが1つ以上あるか確かめる, 3: 全ての値が有限かを確かめる]
#   引数: [path: 保存したLoRAのファイル]
#   戻り値: [int: LoRA の重みの件数]
#   エラー: [中身が無い・壊れている時は ValueError を出す]
# }
def verify_saved_lora(path: Path) -> int:
    import torch
    from safetensors.torch import load_file

    tensors = load_file(str(path))
    lora_keys = [key for key in tensors if "lora" in key]
    if not lora_keys:
        raise ValueError("保存したファイルに LoRA の重みがありません")
    for key in lora_keys:
        if not torch.isfinite(tensors[key]).all():
            raise ValueError(f"保存した LoRA に有限でない値があります: {key}")
    return len(lora_keys)


# {
#   責務: [write_status: 学習の進み具合を状態ファイルへ書く。GUIがこれを読んで表示する]
#   処理: [1: 状態を辞書にまとめる, 2: 一時ファイルへ書く, 3: 一時ファイルで本体を置き換える（読む側が途中の内容を見ないため）]
#   引数: [path: 状態ファイル, state: 状態の辞書]
#   戻り値: []
# }
def write_status(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


# {
#   責務: [_encode_captions_in_chunks: キャプションを一定の件数ずつ埋め込みにし、結果を連結する（データセット全体を一度に処理しない）]
#   処理: [1: 一定件数ごとに区切る, 2: 各区切りを encode_prompts で埋め込みにする, 3: 埋め込みと pooled 出力を連結する]
#   引数: [pipe: パイプライン, captions: キャプションの一覧, device: 計算装置, family: sd15 または sdxl]
#   戻り値: [tuple[torch.Tensor, object]: 全件の埋め込みと、SDXL の pooled 出力（SD1.5 は None）]
# }
def _encode_captions_in_chunks(pipe, captions: list[str], device: str, family: str):
    import torch

    chunk = 8
    embeddings = []
    pooled_parts = []
    for start in range(0, len(captions), chunk):
        part_embeddings, part_pooled = encode_prompts(
            pipe, captions[start : start + chunk], device, family
        )
        embeddings.append(part_embeddings.cpu())
        if part_pooled is not None:
            pooled_parts.append(part_pooled.cpu())
    pooled = torch.cat(pooled_parts, dim=0) if pooled_parts else None
    return torch.cat(embeddings, dim=0), pooled


# {
#   責務: [acquire_run_lock: 同じ出力先で2つの学習が同時に動かないよう、ロックのファイルを作る]
#   処理: [1: 出力フォルダを作る, 2: ロックのファイルを排他的に作る, 3: 既にあれば使用中として失敗させる]
#   引数: [output_dir: 出力先のフォルダ]
#   戻り値: [Path: 作ったロックのファイル]
#   エラー: [既に別の学習が使用中なら RuntimeError を出す]
# }
def acquire_run_lock(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    lock = output_dir / LOCK_NAME
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as error:
        raise RuntimeError(
            "同じ出力先で別の学習が動いています。終わってから再度お試しください"
        ) from error
    os.close(fd)
    return lock


# {
#   責務: [train: 計画に従ってLoRAを学習し、保存する。失敗時は状態ファイルに失敗を残す]
#   処理: [1: 出力先のロックを取る, 2: 学習本体を実行する, 3: 失敗した場合は失敗の状態を書いて例外を渡す, 4: 最後に必ずロックを外す]
#   引数: [plan: 検証済みの計画, device_request: 利用者が指定した装置（None なら計画の値）]
#   戻り値: [dict: 学習の結果（保存先・使った装置・損失など）]
# }
def train(plan: dict, device_request: str | None = None) -> dict:
    output_dir = Path(plan["output_dir"])
    lock = acquire_run_lock(output_dir)
    status_path = output_dir / STATUS_NAME
    try:
        return _train_locked(plan, device_request, output_dir, status_path)
    except Exception as error:
        write_status(status_path, {"state": "failed", "error": str(error)})
        raise
    finally:
        lock.unlink(missing_ok=True)


# {
#   責務: [check_full_memory: 全重みの学習を始める前に、学習する装置の空きメモリが見積もりに足りるかを確かめる]
#   処理: [1: 装置の空きを読む（cuda は GPU の空き、それ以外は /proc/meminfo）, 2: 使ってよい割合を掛ける, 3: 見積もりより少なければ学習を止める]
#   引数: [plan: 全重みの計画（required_bytes を持つ）, device: 解決済みの計算装置]
#   戻り値: []
#   エラー: [空きが不明、または見積もりに足りない時は MemoryError を出す]
#   補足: [GUI 側の検査と同じ式を使う。GPU の学習では VRAM を見る（ホストの空きでは判断しない）]
# }
def check_full_memory(plan: dict, device: str) -> None:
    required = int(plan["required_bytes"])
    free = read_device_free_bytes(device)
    where = "GPU の空きメモリ" if device == "cuda" else "空きメモリ"
    if free is None:
        raise MemoryError(f"{where}を確かめられないため、全重みの学習は始めません")
    if required > free * USABLE_MEMORY_FRACTION:
        raise MemoryError(
            f"{where}が足りません（必要 約{required / 1024**3:.1f}GB、空き 約{free / 1024**3:.1f}GB）"
        )


# {
#   責務: [read_device_free_bytes: 学習する装置の空きメモリ量（バイト）を読む]
#   処理: [1: cuda なら torch.cuda.mem_get_info で GPU の空きを読む, 2: それ以外はホストの空きを読む]
#   引数: [device: 解決済みの計算装置]
#   戻り値: [int | None: 空きのバイト数。読めない時は None]
#   補足: [mps はホストと同じメモリを使うため、ホストの空きを見る]
# }
def read_device_free_bytes(device: str) -> int | None:
    if device != "cuda":
        return read_available_memory_bytes()
    try:
        import torch

        free, _total = torch.cuda.mem_get_info()
    except (ImportError, RuntimeError, OSError):
        return None
    return int(free)


# {
#   責務: [read_available_memory_bytes: 今の空きメモリ量（バイト）を /proc/meminfo から読む]
#   処理: [1: MemAvailable の行を探す, 2: キロバイトをバイトに直す]
#   引数: []
#   戻り値: [int | None: 空きのバイト数。読めない環境では None]
#   補足: [scripts/backend/model_training_memory.py と同じ読み方。学習本体は scripts を読み込まないため重複させている]
# }
def read_available_memory_bytes() -> int | None:
    try:
        text = Path("/proc/meminfo").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        parts = line.split()
        if line.startswith("MemAvailable:") and len(parts) >= 2 and parts[1].isdigit():
            return int(parts[1]) * 1024
    return None


# {
#   責務: [make_full_optimizer: 全重みの学習に使う最適化を作る（既定は 8bit AdamW）]
#   処理: [1: 8bit を使う計画なら bitsandbytes を読む, 2: 読めなければ理由付きで止める, 3: 8bit か標準の AdamW を返す]
#   引数: [params: 学習する重みの一覧, plan: 計画]
#   戻り値: [object: 最適化]
#   エラー: [8bit が使えない時は RuntimeError を出す（標準の AdamW に黙って戻さない）]
# }
def make_full_optimizer(params: list, plan: dict):
    import torch

    rate = float(plan["full_learning_rate"])
    if not plan.get("use_8bit_optimizer", True):
        return torch.optim.AdamW(params, lr=rate)
    try:
        import bitsandbytes as bnb
    except Exception as error:  # 導入の不備・CUDA の不在など、読めない理由は問わない
        raise RuntimeError(
            f"8bit AdamW が使えないため学習を始めません（bitsandbytes: {error}）"
        ) from error
    return bnb.optim.AdamW8bit(params, lr=rate)


# {
#   責務: [save_full_unet: 学習した UNet の全重みを safetensors として保存する。一時名で書き、確かめてから本来の名前にする]
#   処理: [1: 出力フォルダを作る, 2: 同名ファイルが無いか確かめる, 3: 一時名（.partial）へ書く, 4: 後で verify_saved_unet を通してから改名する]
#   引数: [unet: 学習した UNet, output_dir: 保存先, name: 最終のファイル名]
#   戻り値: [Path: 保存した最終ファイル]
#   エラー: [同名のファイルが既にあれば FileExistsError を出す]
# }
def save_full_unet(unet, output_dir: Path, name: str) -> Path:
    from safetensors.torch import save_file

    validate_output_name(name)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / name
    if target.exists():
        raise FileExistsError(
            f"同じ名前の学習結果が既にあります。別の出力名にしてください: {target}"
        )
    partial = output_dir / (name + ".partial")
    state = {key: value.detach().cpu().contiguous() for key, value in unet.state_dict().items()}
    save_file(state, str(partial), metadata={"format": "pt"})
    del state
    gc.collect()
    return partial


# {
#   責務: [verify_saved_unet: 保存した UNet が完全かを確かめ、問題が無ければ本来の名前にする]
#   処理: [1: 一時ファイルを読む, 2: 件数が学習した UNet と一致するかを見る, 3: 全ての値が有限かを見る, 4: 問題が無ければ改名する]
#   引数: [partial: 一時ファイル, expected_count: UNet の重みの件数]
#   戻り値: [int: 確かめた重みの件数]
#   エラー: [件数の不一致・有限でない値があれば ValueError を出し、一時ファイルは残す]
#   補足: [改名後のパスは一時名から末尾の .partial を除いたもの]
# }
def verify_saved_unet(partial: Path, expected_count: int) -> int:
    import torch
    from safetensors.torch import load_file

    tensors = load_file(str(partial))
    if len(tensors) != expected_count:
        raise ValueError(
            f"保存した重みの件数が一致しません（保存 {len(tensors)}、学習 {expected_count}）"
        )
    for key, value in tensors.items():
        if not torch.isfinite(value).all():
            raise ValueError(f"保存した重みに有限でない値があります: {key}")
    del tensors
    gc.collect()
    final = partial.with_name(partial.name[: -len(".partial")])
    os.replace(partial, final)
    return expected_count


# {
#   責務: [_train_locked: ロックを取った後の学習本体。モデルとデータを読み、学習して保存する]
#   処理: [1: 装置と乱数を決める, 2: モデルを読み VAE・text encoder を準備する, 3: 画像とキャプションを埋め込みにする, 4: 指定ステップだけ学習する, 5: LoRA を保存して中身を確かめる]
#   引数: [plan: 検証済みの計画, device_request: 利用者が指定した装置, output_dir: 出力先, status_path: 状態ファイル]
#   戻り値: [dict: 学習の結果]
# }
def _train_locked(plan: dict, device_request, output_dir: Path, status_path: Path) -> dict:
    import torch
    import torch.nn.functional as functional
    from diffusers import DDPMScheduler, StableDiffusionPipeline, StableDiffusionXLPipeline

    device = choose_device(device_request or plan.get("device", "auto"))
    method = plan.get("method", "lora")
    if method == "full":
        # 全重みを学習するので、重みは fp32 のまま持つ（fp16 で学習すると更新が消えやすい）
        check_full_memory(plan, device)
    dtype = torch.float16 if device == "cuda" and method == "lora" else torch.float32
    seed = int(plan.get("seed", 42))
    torch.manual_seed(seed)
    random.seed(seed)

    write_status(
        status_path,
        {"state": "loading", "device": device, "steps_done": 0, "steps": int(plan["steps"])},
    )
    pipe = load_base_pipeline(plan["base_model"], plan["family"], dtype)
    # SDXL の VAE は半精度で NaN になりやすいため、符号化は float32 で行う
    pipe.vae.to(device=device, dtype=torch.float32).requires_grad_(False)
    pipe.text_encoder.to(device=device).requires_grad_(False)
    if getattr(pipe, "text_encoder_2", None) is not None:
        pipe.text_encoder_2.to(device=device).requires_grad_(False)
    pipe.unet.to(device=device).requires_grad_(method == "full")
    pipe.unet.train()

    samples = collect_samples(Path(plan["data_dir"]))
    resolution = int(plan["resolution"])
    latents, geometry = encode_images(pipe, samples, resolution, device, torch.float32)
    captions = [caption or "" for _, caption in samples]
    embeddings, pooled = _encode_captions_in_chunks(pipe, captions, device, plan["family"])
    # 作った埋め込みは CPU に置き、学習の1ステップ分だけ装置へ送る（装置のメモリを画像数で使い切らない）
    latents = latents.cpu()
    embeddings = embeddings.cpu()
    pooled = pooled.cpu() if pooled is not None else None
    # SDXL の条件（元の大きさ・切り抜き位置・目標の大きさ）を画像ごとに作る
    time_ids = torch.tensor(
        [[h, w, top, left, resolution, resolution] for h, w, top, left in geometry],
        dtype=torch.float32,
    )

    scheduler = DDPMScheduler.from_config(pipe.scheduler.config)
    prediction_type = scheduler.config.prediction_type
    if prediction_type not in ("epsilon", "v_prediction"):
        raise ValueError(f"対応していない予測の種類です: {prediction_type}")
    if method == "full":
        pipe.unet.enable_gradient_checkpointing()
        trainable = list(pipe.unet.parameters())
        optimizer = make_full_optimizer(trainable, plan)
    else:
        trainable = add_lora(pipe.unet, int(plan["rank"]))
        optimizer = torch.optim.AdamW(trainable, lr=float(plan["learning_rate"]))
    batch_size = min(int(plan.get("batch_size", 1)), len(samples))
    total_steps = int(plan["steps"])
    losses: list[float] = []
    started = time.time()
    write_status(
        status_path, {"state": "training", "device": device, "steps_done": 0, "steps": total_steps}
    )

    for step in range(1, total_steps + 1):
        indices = random.sample(range(len(samples)), batch_size)
        batch_latents = latents[indices].to(device=device, dtype=torch.float32)
        noise = torch.randn_like(batch_latents)
        timesteps = torch.randint(
            0, scheduler.config.num_train_timesteps, (batch_size,), device=device
        ).long()
        noisy = scheduler.add_noise(batch_latents, noise, timesteps)
        added = {}
        if pooled is not None:
            added = {
                "text_embeds": pooled[indices].to(device=device, dtype=dtype),
                "time_ids": time_ids[indices].to(device=device, dtype=dtype),
            }
        prediction = pipe.unet(
            noisy.to(dtype),
            timesteps,
            encoder_hidden_states=embeddings[indices].to(device=device, dtype=dtype),
            added_cond_kwargs=added or None,
        ).sample
        if prediction_type == "v_prediction":
            target = scheduler.get_velocity(batch_latents, noise, timesteps)
        else:
            target = noise
        loss = functional.mse_loss(prediction.float(), target.float())
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
        write_status(
            status_path,
            {
                "state": "training",
                "device": device,
                "steps_done": step,
                "steps": total_steps,
                "last_loss": losses[-1],
            },
        )
        print(f"step {step}/{total_steps} loss={losses[-1]:.4f} device={device}", flush=True)

    if method == "full":
        # 保存前に最適化の状態を解放し、読み戻しの分のメモリを空ける
        del optimizer, trainable
        gc.collect()
        partial = save_full_unet(pipe.unet, output_dir, str(plan["output_name"]))
        # 確かめた後に改名されるため、結果には改名後のパスを書く
        trained_count = verify_saved_unet(partial, len(pipe.unet.state_dict()))
        saved = partial.with_name(partial.name[: -len(".partial")])
    else:
        pipeline_class = (
            StableDiffusionXLPipeline if plan["family"] == "sdxl" else StableDiffusionPipeline
        )
        saved = save_lora(pipeline_class, pipe.unet, output_dir, str(plan["output_name"]))
        trained_count = verify_saved_lora(saved)
    result = {
        "state": "done",
        "method": method,
        "device": device,
        "steps": total_steps,
        "steps_done": total_steps,
        "output": str(saved),
        "trained_tensors": trained_count,
        "first_loss": losses[0],
        "last_loss": losses[-1],
        "seconds": round(time.time() - started, 1),
    }
    write_status(status_path, result)
    return result


# {
#   責務: [main: 計画JSONを指定して学習を実行する]
#   処理: [1: 引数を読む, 2: 計画を検証する, 3: 学習を実行し結果を表示する]
#   引数: [argv: コマンドライン引数（None なら実際の引数）]
#   戻り値: [int: 成功なら0、失敗なら1]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LoRA学習を計画JSONに従って実行する")
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--device", default=None, choices=list(SUPPORTED_DEVICES))
    args = parser.parse_args(argv)
    try:
        plan = load_plan(args.plan)
        result = train(plan, args.device)
    except Exception as error:  # 学習の失敗は状態ファイルへ残し、終了コードで伝える
        print(f"学習に失敗しました: {error}", file=sys.stderr, flush=True)
        return 1
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
