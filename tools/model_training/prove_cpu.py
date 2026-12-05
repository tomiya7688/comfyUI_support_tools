"""CPUだけで学習→保存→読み戻し→出力変化を確かめる再現スクリプト。

小さな公開テスト用モデル（hf-internal-testing/tiny-stable-diffusion-pipe）を使う。
実行には Hugging Face からの取得が必要。結果は画面に出すだけで、リポジトリへ何も書かない。
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

TINY_MODEL = "hf-internal-testing/tiny-stable-diffusion-pipe"
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


# {
#   責務: [make_dataset: 証明用の小さな画像とキャプションを作る]
#   処理: [1: 3色の正方形を保存する, 2: 同名のキャプションを書く]
#   引数: [data_dir: 作成先]
#   戻り値: []
# }
def make_dataset(data_dir: Path) -> None:
    from PIL import Image

    data_dir.mkdir(parents=True, exist_ok=True)
    for index, color in enumerate([(200, 40, 40), (40, 200, 40), (40, 40, 200)]):
        Image.new("RGB", (96, 96), color).save(data_dir / f"img{index}.png")
        (data_dir / f"img{index}.txt").write_text(
            f"a plain colored square, sample {index}", encoding="utf-8"
        )


# {
#   責務: [verify_lora: 保存したLoRAを元モデルへ読み込み、出力が変わることを確かめる]
#   処理: [1: 元モデルで1枚生成する, 2: LoRAを読み込んで同じ条件で生成する, 3: 画素差の平均を返す]
#   引数: [lora_dir: LoRAのフォルダ, weight_name: ファイル名]
#   戻り値: [tuple[int, float]: LoRAの層の数と画素差の平均]
# }
def verify_lora(lora_dir: Path, weight_name: str) -> tuple[int, float]:
    import numpy as np
    import torch
    from diffusers import StableDiffusionPipeline

    pipe = StableDiffusionPipeline.from_pretrained(TINY_MODEL, safety_checker=None)

    # {
    #   責務: [generate: 同じ条件で1枚生成し、結果の画像を返す]
    #   処理: [固定の乱数種で生成器を作り、2ステップで1枚生成する]
    #   引数: []
    #   戻り値: [numpy.ndarray: 生成した画像]
    # }
    def generate():
        generator = torch.Generator("cpu").manual_seed(0)
        return pipe(
            "a plain colored square", num_inference_steps=2, generator=generator, output_type="np"
        ).images[0]

    base = generate()
    pipe.load_lora_weights(str(lora_dir), weight_name=weight_name)
    lora_tensors = sum(1 for key in pipe.unet.state_dict() if "lora" in key)
    changed = generate()
    return lora_tensors, float(np.abs(base - changed).mean())


# {
#   責務: [main: 学習から読み戻しまでを順に実行し、結果を表示する]
#   処理: [1: 一時フォルダに学習データと計画を作る, 2: 学習本体をCPUで実行する, 3: LoRAを読み戻して結果を表示する]
#   引数: []
#   戻り値: [int: 証明できたら0、できなければ1]
# }
def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data_dir = root / "data"
        out_dir = root / "out"
        make_dataset(data_dir)
        plan = {
            "version": 1,
            "base_model": TINY_MODEL,
            "family": "sd15",
            "engine": "in_app",
            "data_dir": str(data_dir),
            "output_dir": str(out_dir),
            "output_name": "tiny_lora.safetensors",
            "steps": 20,
            "rank": 4,
            "learning_rate": 0.001,
            "resolution": 32,
            "batch_size": 1,
            "seed": 42,
        }
        plan_path = root / "plan.json"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        # 学習本体の CLI（main）を同じプロセスで呼ぶ。出力は捕まえて結果の行だけ読む
        import lora_trainer

        captured = io.StringIO()
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(io.StringIO()):
            code = lora_trainer.main(["--plan", str(plan_path), "--device", "cpu"])
        if code != 0:
            print("学習に失敗しました")
            return 1
        result = json.loads(captured.getvalue().strip().splitlines()[-1])
        print("学習結果:", json.dumps(result, ensure_ascii=False))
        tensors, diff = verify_lora(out_dir, plan["output_name"])
        print(f"読み戻し: LoRA の層 {tensors} 個 / 出力の画素差の平均 {diff:.6f}")
        ok = result["state"] == "done" and tensors > 0 and diff > 0
        print("結果: 証明できました" if ok else "結果: 証明できませんでした")
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
