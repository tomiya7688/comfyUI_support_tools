"""モデル学習（LoRA）の実行本体。自動で用意された専用環境の中で動く。

GUIの側とはJSONの計画ファイルだけで受け渡す。GUI側のモジュールは読み込まない。
計算の場所は GPU（CUDA・Apple の MPS）を優先し、無ければ CPU を使う。
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

PLAN_VERSION = 1
SUPPORTED_FAMILIES = ("sd15", "sdxl")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
LORA_TARGET_MODULES = ["to_q", "to_k", "to_v", "to_out.0"]


# {
#   責務: [load_plan: 計画JSONを読み、学習に必要な項目が揃っているか確かめる]
#   処理: [1: JSONを読む, 2: 版と必須項目を確かめる, 3: 数値の範囲を確かめる]
#   引数: [path: 計画JSONのパス]
#   戻り値: [dict: 検証済みの計画]
# }
def load_plan(path: Path) -> dict:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if plan.get("version") != PLAN_VERSION:
        raise ValueError(f"対応していない計画の版です: {plan.get('version')}")
    for key in (
        "base_model",
        "family",
        "data_dir",
        "output_dir",
        "steps",
        "rank",
        "learning_rate",
        "resolution",
    ):
        if key not in plan:
            raise ValueError(f"計画に必要な項目がありません: {key}")
    if plan["family"] not in SUPPORTED_FAMILIES:
        raise ValueError(f"対応していないモデルの系統です: {plan['family']}")
    if int(plan["steps"]) <= 0 or int(plan["rank"]) <= 0:
        raise ValueError("ステップ数と rank は1以上にしてください")
    if int(plan["resolution"]) % 8 != 0:
        raise ValueError("解像度は8の倍数にしてください")
    return plan


# {
#   責務: [choose_device: 使う計算装置を決める。GPUがあればGPUを優先する]
#   処理: [1: CUDAが使えればcudaを返す, 2: Apple の MPS が使えればmpsを返す, 3: どちらも無ければcpuを返す]
#   引数: [requested: 利用者の指定（auto・cuda・mps・cpu）]
#   戻り値: [str: 使う装置の名前]
# }
def choose_device(requested: str = "auto") -> str:
    import torch

    if requested not in ("auto", "cuda", "mps", "cpu"):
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
#   責務: [load_base_pipeline: 元になるモデルを読み込む。フォルダ形式と単体ファイル形式の両方に対応する]
#   処理: [1: 系統に合うパイプラインを選ぶ, 2: フォルダなら from_pretrained、ファイルなら from_single_file で読む]
#   引数: [base_model: モデルのフォルダまたはsafetensorsファイル, family: sd15 または sdxl, dtype: 重みの型]
#   戻り値: [object: 読み込んだパイプライン]
# }
def load_base_pipeline(base_model: str, family: str, dtype):
    from diffusers import StableDiffusionPipeline, StableDiffusionXLPipeline

    pipeline_class = StableDiffusionXLPipeline if family == "sdxl" else StableDiffusionPipeline
    path = Path(base_model)
    if path.is_file() and path.suffix.lower() in (".safetensors", ".ckpt"):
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
#   責務: [encode_images: 画像を VAE の潜在表現へ変換する]
#   処理: [1: 画像を読み正方形に切り抜いて解像度へ縮小する, 2: 画素を -1〜1 へ直す, 3: VAE で潜在表現を作る]
#   引数: [pipe: パイプライン, samples: 画像とキャプション, resolution: 解像度, device: 計算装置, dtype: 型]
#   戻り値: [torch.Tensor: 潜在表現の並び]
# }
def encode_images(pipe, samples, resolution: int, device: str, dtype):
    import numpy as np
    import torch
    from PIL import Image

    latents = []
    for image_path, _ in samples:
        image = Image.open(image_path).convert("RGB")
        side = min(image.size)
        left = (image.width - side) // 2
        top = (image.height - side) // 2
        image = image.crop((left, top, left + side, top + side)).resize(
            (resolution, resolution), Image.BICUBIC
        )
        array = np.asarray(image).astype("float32") / 127.5 - 1.0
        tensor = (
            torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0).to(device=device, dtype=dtype)
        )
        with torch.no_grad():
            latents.append(
                pipe.vae.encode(tensor).latent_dist.sample() * pipe.vae.config.scaling_factor
            )
    return torch.cat(latents, dim=0)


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
#   責務: [save_lora: 学習したLoRAを safetensors として保存する]
#   処理: [1: 出力フォルダを作る, 2: UNetのLoRA重みを取り出す, 3: diffusers の形式で保存する]
#   引数: [pipe_class: パイプラインの種類, unet: LoRAを付けたUNet, output_dir: 保存先, name: ファイル名]
#   戻り値: [Path: 保存したファイル]
# }
def save_lora(pipe_class, unet, output_dir: Path, name: str) -> Path:
    from peft.utils import get_peft_model_state_dict

    output_dir.mkdir(parents=True, exist_ok=True)
    state_dict = get_peft_model_state_dict(unet)
    pipe_class.save_lora_weights(
        save_directory=str(output_dir),
        unet_lora_layers=state_dict,
        weight_name=name,
        safe_serialization=True,
    )
    return output_dir / name


# {
#   責務: [write_status: 学習の進み具合を状態ファイルへ書く。GUIがこれを読んで表示する]
#   処理: [1: 状態を辞書にまとめる, 2: JSONとして上書きする]
#   引数: [path: 状態ファイル, state: 状態の辞書]
#   戻り値: []
# }
def write_status(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


# {
#   責務: [train: 計画に従ってLoRAを学習し、保存する]
#   処理: [1: 計画と装置を決める, 2: モデルとデータを読み、潜在表現と埋め込みを作る, 3: 指定ステップだけ学習する, 4: LoRAを保存し、結果を状態へ書く]
#   引数: [plan: 検証済みの計画, device_request: 利用者が指定した装置]
#   戻り値: [dict: 学習の結果（保存先・使った装置・損失など）]
# }
def train(plan: dict, device_request: str | None = None) -> dict:
    import torch
    import torch.nn.functional as functional
    from diffusers import DDPMScheduler, StableDiffusionPipeline, StableDiffusionXLPipeline

    device = choose_device(device_request or plan.get("device", "auto"))
    dtype = torch.float16 if device == "cuda" else torch.float32
    seed = int(plan.get("seed", 42))
    torch.manual_seed(seed)
    random.seed(seed)

    output_dir = Path(plan["output_dir"])
    status_path = output_dir / "training_status.json"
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
    pipe.unet.to(device=device).requires_grad_(False)
    pipe.unet.train()

    samples = collect_samples(Path(plan["data_dir"]))
    resolution = int(plan["resolution"])
    latents = encode_images(pipe, samples, resolution, device, torch.float32).to(dtype)
    captions = [caption or "" for _, caption in samples]
    embeddings, pooled = encode_prompts(pipe, captions, device, plan["family"])

    scheduler = DDPMScheduler.from_config(pipe.scheduler.config)
    prediction_type = scheduler.config.prediction_type
    if prediction_type not in ("epsilon", "v_prediction"):
        raise ValueError(f"対応していない予測の種類です: {prediction_type}")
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
        batch_latents = latents[indices]
        noise = torch.randn_like(batch_latents)
        timesteps = torch.randint(
            0, scheduler.config.num_train_timesteps, (batch_size,), device=device
        ).long()
        noisy = scheduler.add_noise(batch_latents, noise, timesteps)
        added = {}
        if pooled is not None:
            size_ids = torch.tensor(
                [[resolution, resolution, 0, 0, resolution, resolution]] * batch_size,
                device=device,
                dtype=dtype,
            )
            added = {"text_embeds": pooled[indices].to(dtype), "time_ids": size_ids}
        prediction = pipe.unet(
            noisy.to(dtype),
            timesteps,
            encoder_hidden_states=embeddings[indices].to(dtype),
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

    pipeline_class = (
        StableDiffusionXLPipeline if plan["family"] == "sdxl" else StableDiffusionPipeline
    )
    name = str(plan.get("output_name", "trained_lora.safetensors"))
    saved = save_lora(pipeline_class, pipe.unet, output_dir, name)
    result = {
        "state": "done",
        "device": device,
        "steps": total_steps,
        "steps_done": total_steps,
        "output": str(saved),
        "first_loss": losses[0],
        "last_loss": losses[-1],
        "seconds": round(time.time() - started, 1),
    }
    write_status(status_path, result)
    return result


# {
#   責務: [main: 計画JSONを指定して学習を実行する]
#   処理: [1: 引数を読む, 2: 計画を検証する, 3: 学習を実行し結果を表示する]
#   引数: []
#   戻り値: [int: 成功なら0、失敗なら1]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LoRA学習を計画JSONに従って実行する")
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--device", default=None, choices=["auto", "cuda", "mps", "cpu"])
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
