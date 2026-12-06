"""モデル学習の計画を作る・検証する・保存する。

GUIと学習実行（専用環境）の間の受け渡しに使う計画JSONを作る。
学習の実行はここでは行わない。学習に使える系統（SD1.5・SDXL）の判定もここで行う。
"""

from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass
from pathlib import Path

from src.comfyui_support_tools.shared.model_identity import ModelFamily, ModelKind, classify_model
from scripts.backend.model_training_memory import (
    available_memory_bytes,
    fp32_model_bytes,
    memory_problem,
    required_training_bytes,
    unet_fp32_bytes,
)
from src.comfyui_support_tools.shared.safetensors_metadata import (
    SafetensorsMetadataError,
    read_safetensors_evidence,
)

PLAN_VERSION = 1
DEVICE_CHOICES = ("auto", "cuda", "mps", "cpu")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
# 実装済みの学習方式。外部ツール（sd-scripts）の実行はまだ無いので含めない。
ENGINES = ("in_app",)
FAMILY_CODES = {ModelFamily.SD_1_5: "sd15", ModelFamily.SDXL: "sdxl"}
# 学習の元にできる種類。LoRA・VAE・単体UNet は完全なモデルではないので除く。
# unknown は名前から種類が分からない完全なモデルとして扱う（系統は別に確かめる）
COMPLETE_KINDS = (ModelKind.CHECKPOINT, ModelKind.UNKNOWN)
# 安全に読めるのは safetensors だけ。.ckpt は pickle として任意コードを実行しうる
SAFE_SUFFIXES = (".safetensors",)
# 学習の方法。LoRA は重みの一部だけ、full は UNet の全重みを学習する
METHODS = ("lora", "full")
# 全重みの学習で使う最適化の既定の学習率（LoRA より小さい値）
FULL_LEARNING_RATE_DEFAULT = 1e-6
# 空きメモリを実際に読むことを表す印（テストでは数値を渡して差し替える）
READ_MEMORY = object()


# {
#   責務: [TrainingInputs: 画面で入力された学習の条件をまとめる不変のデータ]
#   フィールド: [base_model: 元モデルのパス, data_dir: 画像とキャプションのフォルダ, output_dir: 保存先, steps: 学習ステップ数, rank: LoRAのrank, learning_rate: 学習率, resolution: 解像度, batch_size: 1回に使う件数, engine: 学習の方式, device: 使う装置の指定, method: lora または full, full_learning_rate: full の時の学習率, use_8bit_optimizer: full で8bit AdamW を使うか]
# }
@dataclass(frozen=True)
class TrainingInputs:
    base_model: str
    data_dir: str
    output_dir: str
    steps: int = 1000
    rank: int = 16
    learning_rate: float = 1e-4
    resolution: int = 512
    batch_size: int = 1
    engine: str = "in_app"
    device: str = "auto"
    method: str = "lora"
    full_learning_rate: float = FULL_LEARNING_RATE_DEFAULT
    use_8bit_optimizer: bool = True


# {
#   責務: [DataCheck: 学習フォルダの確認結果を保持する不変のデータ]
#   フィールド: [image_count: 画像の件数, caption_count: キャプションの件数, error: 問題の理由（無ければ空）]
# }
@dataclass(frozen=True)
class DataCheck:
    image_count: int
    caption_count: int
    error: str


# {
#   責務: [family_for_model: 元モデルの系統を判定し、学習に使える系統の略号を返す]
#   処理: [1: .ckpt を拒否する, 2: safetensors のヘッダ（メタデータと形状）だけを読む, 3: 系統と完全なチェックポイントかを判定する, 4: SD1.5・SDXL なら略号を返す, 5: それ以外は理由付きの例外にする]
#   引数: [base_model: 元モデルのパス]
#   戻り値: [str: sd15 または sdxl]
#   エラー: [.ckpt・読めない safetensors・完全でないモデル・対応外の系統は ValueError]
#   補足: [ファイル名だけでなく、ヘッダのメタデータとテンソルの形から判定する。テンソルの本体は読まない]
# }
def family_for_model(base_model: str) -> str:
    path = Path(base_model)
    if path.suffix.lower() == ".ckpt":
        raise ValueError(
            ".ckpt は安全に読めないため使えません。safetensors 形式のモデルを選んでください。"
        )
    try:
        metadata, tensor_shapes = read_safetensors_evidence(base_model)
    except SafetensorsMetadataError as error:
        raise ValueError(f"元モデルを safetensors として読めませんでした: {error}") from error
    classification = classify_model(base_model, metadata=metadata, tensor_shapes=tensor_shapes)
    if classification.kind not in COMPLETE_KINDS:
        raise ValueError(
            f"元モデルは完全なチェックポイントを選んでください（判定: {classification.kind.value}）。"
        )
    code = FAMILY_CODES.get(classification.family)
    if code is None:
        raise ValueError(
            f"この系統は学習に対応していません（判定: {classification.family.value}）。SD1.5 と SDXL だけ学習できます。"
        )
    return code


# {
#   責務: [model_shapes: 元モデルのテンソルの形を、ヘッダだけ読んで返す]
#   処理: [1: 拡張子を確かめる, 2: safetensors のヘッダを読む, 3: テンソルの形を返す]
#   引数: [base_model: 元モデルのパス]
#   戻り値: [dict[str, tuple[int, ...]]: テンソル名から形への対応]
#   エラー: [読めない時は ValueError]
# }
def model_shapes(base_model: str) -> dict[str, tuple[int, ...]]:
    try:
        _, shapes = read_safetensors_evidence(base_model)
    except SafetensorsMetadataError as error:
        raise ValueError(f"元モデルを safetensors として読めませんでした: {error}") from error
    return shapes


# {
#   責務: [check_data_folder: 学習フォルダに画像とキャプションがあるかを確かめる]
#   処理: [1: フォルダの存在を確かめる, 2: 画像を数える, 3: 同名の .txt キャプションを数える]
#   引数: [data_dir: 学習フォルダ]
#   戻り値: [DataCheck: 確認結果]
# }
def check_data_folder(data_dir: str) -> DataCheck:
    folder = Path(data_dir)
    if not folder.is_dir():
        return DataCheck(0, 0, "学習フォルダが見つかりません")
    images = [
        path
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    ]
    captions = [path for path in images if path.with_suffix(".txt").is_file()]
    if not images:
        return DataCheck(0, 0, "学習フォルダに画像がありません")
    return DataCheck(len(images), len(captions), "")


# {
#   責務: [validate_inputs: 学習の条件に不備が無いかを確かめ、不備の理由を一覧で返す]
#   処理: [1: 元モデルの系統を確かめる, 2: 学習フォルダを確かめる, 3: 数値の範囲と方式を確かめる, 4: 全重みの学習ならメモリが足りるかを確かめる]
#   引数: [inputs: 画面の入力, available: 空きメモリのバイト数（テスト用。省略時は実際の値を読む）]
#   戻り値: [list[str]: 不備の理由。空なら開始できる]
# }
def validate_inputs(inputs: TrainingInputs, available: object = READ_MEMORY) -> list[str]:
    errors: list[str] = []
    if not Path(inputs.base_model).exists() and "/" not in inputs.base_model:
        errors.append("元モデルが見つかりません")
    else:
        try:
            family_for_model(inputs.base_model)
        except ValueError as error:
            errors.append(str(error))
    check = check_data_folder(inputs.data_dir)
    if check.error:
        errors.append(check.error)
    if inputs.steps <= 0:
        errors.append("ステップ数は1以上にしてください")
    if inputs.rank <= 0:
        errors.append("rank は1以上にしてください")
    if not math.isfinite(inputs.learning_rate) or inputs.learning_rate <= 0:
        errors.append("学習率は0より大きい数にしてください")
    if inputs.resolution <= 0 or inputs.resolution % 8 != 0:
        errors.append("解像度は8の倍数の正の数にしてください")
    if inputs.batch_size <= 0:
        errors.append("バッチサイズは1以上にしてください")
    if inputs.engine not in ENGINES:
        errors.append(f"対応していない学習方式です: {inputs.engine}")
    if inputs.device not in DEVICE_CHOICES:
        errors.append(f"対応していない装置です: {inputs.device}")
    if inputs.method not in METHODS:
        errors.append(f"対応していない学習の方法です: {inputs.method}")
    elif inputs.method == "full":
        errors.extend(_full_method_problems(inputs, available))
    return errors


# {
#   責務: [_full_method_problems: 全重みの学習に固有の不備（学習率・メモリ）を理由の一覧で返す]
#   処理: [1: 学習率を確かめる, 2: 元モデルの fp32 サイズを求める, 3: 必要メモリを見積もり空きと比べる]
#   引数: [inputs: 画面の入力, available: 空きメモリのバイト数（テスト用。省略時は実際の値）]
#   戻り値: [list[str]: 不備の理由。空なら問題なし]
#   補足: [元モデルが読めない時は、その理由を返す（family_for_model の検査と重複するが、メモリ計算のために必要）]
# }
def _full_method_problems(inputs: TrainingInputs, available: object = READ_MEMORY) -> list[str]:
    problems: list[str] = []
    rate = inputs.full_learning_rate
    if not math.isfinite(rate) or rate <= 0:
        problems.append("全重みの学習率は0より大きい数にしてください")
        return problems
    if not Path(inputs.base_model).is_file():
        return problems
    try:
        required = _full_required_bytes(inputs)
    except ValueError as error:
        problems.append(str(error))
        return problems
    # CUDA と auto は学習側が解決した装置の空きを確かめる（GPU の空きはここでは読めない）
    if inputs.device not in ("cpu", "mps"):
        return problems
    free = available_memory_bytes() if available is READ_MEMORY else available
    reason = memory_problem(required, free)
    if reason:
        problems.append(reason)
    return problems


# {
#   責務: [_full_required_bytes: 全重みの学習に必要なメモリ量の見積もりを、学習する部分と凍結する部分に分けて求める]
#   処理: [1: 元モデルのテンソルの形を読む, 2: 全体と UNet の fp32 サイズを求める, 3: 見積もりを求める]
#   引数: [inputs: 検証済みの入力（base_model・resolution・batch_size・use_8bit_optimizer を使う）]
#   戻り値: [int: 必要なバイト数の見積もり]
#   エラー: [元モデルを読めない時は ValueError]
#   補足: [VAE と文章モデルは凍結するので重みだけを数える。UNet が無い形式は全体を学習すると見なす]
# }
def _full_required_bytes(inputs: TrainingInputs) -> int:
    shapes = model_shapes(inputs.base_model)
    total = fp32_model_bytes(shapes)
    # UNet が見つからない形式は全体を学習するものとして、安全側に見積もる
    trainable = unet_fp32_bytes(shapes) or total
    return required_training_bytes(
        total, trainable, inputs.resolution, inputs.batch_size, inputs.use_8bit_optimizer
    )


# {
#   責務: [build_plan: 検証済みの入力から計画JSONの内容を作る]
#   処理: [1: 系統を判定する, 2: 版・方式・条件を辞書にまとめる]
#   引数: [inputs: 検証済みの入力]
#   戻り値: [dict: 計画の内容]
# }
def build_plan(inputs: TrainingInputs) -> dict:
    kind = "trained_unet" if inputs.method == "full" else "trained_lora"
    plan = {
        "version": PLAN_VERSION,
        "engine": inputs.engine,
        "method": inputs.method,
        "base_model": inputs.base_model,
        "family": family_for_model(inputs.base_model),
        "data_dir": str(Path(inputs.data_dir)),
        "output_dir": str(Path(inputs.output_dir)),
        # 実行ごとに別の名前にし、以前の学習結果を上書きしない
        "output_name": f"{kind}_{uuid.uuid4().hex[:12]}.safetensors",
        "steps": int(inputs.steps),
        "rank": int(inputs.rank),
        "learning_rate": float(inputs.learning_rate),
        "resolution": int(inputs.resolution),
        "batch_size": int(inputs.batch_size),
        "device": inputs.device,
        "seed": 42,
    }
    if inputs.method == "full":
        plan["full_learning_rate"] = float(inputs.full_learning_rate)
        plan["use_8bit_optimizer"] = bool(inputs.use_8bit_optimizer)
        plan["required_bytes"] = _full_required_bytes(inputs)
    return plan


# {
#   責務: [write_plan: 計画JSONを指定の場所へ保存する]
#   処理: [1: 保存先のフォルダを作る, 2: 計画をJSONとして書く]
#   引数: [plan: 計画の内容, path: 保存先]
#   戻り値: [Path: 保存したファイル]
# }
def write_plan(plan: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
