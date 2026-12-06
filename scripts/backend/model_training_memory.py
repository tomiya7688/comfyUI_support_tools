"""全重みの微調整に必要なメモリを見積もり、空きメモリと比べる。

学習を始める前に、メモリ不足で途中終了しないかを確かめるための計算だけを行う。
学習本体（torch）は読み込まない。数値の根拠は設計書（全重み微調整）の実測に従う。
"""

from __future__ import annotations

import math
from pathlib import Path

# 全重みの学習で必要になるメモリの係数（元モデルの fp32 サイズに対する倍率）
# 重み 1 + 勾配 1 + 最適化の状態（8bit AdamW は約 0.5、標準の fp32 AdamW は 2）
OPTIMIZER_STATE_RATIO_8BIT = 0.5
OPTIMIZER_STATE_RATIO_FP32 = 2.0
# 活性化（順伝播の中間結果）の見込み。256px・バッチ1 の実測から、fp32 サイズの 0.2 倍とする
ACTIVATION_RATIO_AT_256 = 0.2
REFERENCE_RESOLUTION = 256
# 空きメモリのうち、学習に使ってよい割合（残りは OS と他の処理に残す）
USABLE_MEMORY_FRACTION = 0.9
FP32_BYTES = 4


# {
#   責務: [fp32_model_bytes: テンソルの形から元モデルを fp32 で持った時のバイト数を求める]
#   処理: [1: 各テンソルの要素数を掛けて足す, 2: 1要素あたり4バイトを掛ける]
#   引数: [shapes: テンソル名から形（タプル）への対応]
#   戻り値: [int: fp32 のバイト数]
# }
def fp32_model_bytes(shapes: dict[str, tuple[int, ...]]) -> int:
    elements = 0
    for shape in shapes.values():
        count = 1
        for dim in shape:
            count *= int(dim)
        elements += count
    return elements * FP32_BYTES


# {
#   責務: [required_training_bytes: 全重みの学習に必要なメモリ量（バイト）を見積もる]
#   処理: [1: 重みと勾配を数える, 2: 最適化の状態を方式に応じて足す, 3: 解像度とバッチに比例する活性化分を足す]
#   引数: [fp32_bytes: 元モデルの fp32 サイズ, resolution: 解像度, batch_size: バッチサイズ, use_8bit: 8bit AdamW を使うか]
#   戻り値: [int: 必要なバイト数の見積もり]
#   補足: [見積もりは256px・バッチ1の実測に基づく。解像度とバッチによる増え方は2乗・線形の仮定]
# }
def required_training_bytes(
    fp32_bytes: int, resolution: int, batch_size: int, use_8bit: bool
) -> int:
    state_ratio = OPTIMIZER_STATE_RATIO_8BIT if use_8bit else OPTIMIZER_STATE_RATIO_FP32
    base = fp32_bytes * (1.0 + 1.0 + state_ratio)
    scale = (resolution / REFERENCE_RESOLUTION) ** 2 * batch_size
    activation = fp32_bytes * ACTIVATION_RATIO_AT_256 * scale
    return int(math.ceil(base + activation))


# {
#   責務: [usable_memory_bytes: 学習に使ってよいメモリ量（バイト）を求める]
#   処理: [1: 空きメモリを読む, 2: 使ってよい割合を掛ける]
#   引数: [available: 空きメモリのバイト数（不明なら None）]
#   戻り値: [int | None: 使ってよいバイト数。不明なら None]
# }
def usable_memory_bytes(available: int | None) -> int | None:
    if available is None:
        return None
    return int(available * USABLE_MEMORY_FRACTION)


# {
#   責務: [available_memory_bytes: 今の空きメモリ量（バイト）を Linux の /proc/meminfo から読む]
#   処理: [1: /proc/meminfo の MemAvailable を探す, 2: キBをバイトに直す]
#   引数: []
#   戻り値: [int | None: 空きメモリのバイト数。読めない環境では None]
#   補足: [Linux 以外では None を返す。None の時は全重みの学習を始めない]
# }
def available_memory_bytes(meminfo: Path = Path("/proc/meminfo")) -> int | None:
    try:
        text = meminfo.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1]) * 1024
    return None


# {
#   責務: [memory_problem: 必要量と空きメモリを比べ、足りない時は理由の文を返す]
#   処理: [1: 空きメモリが不明なら理由を返す, 2: 使ってよい量を求める, 3: 必要量がそれを超えるなら理由を返す]
#   引数: [required: 必要量のバイト数, available: 空きメモリのバイト数（不明なら None）]
#   戻り値: [str: 問題の理由。問題が無ければ空文字]
# }
def memory_problem(required: int, available: int | None) -> str:
    usable = usable_memory_bytes(available)
    if usable is None:
        return "空きメモリを確かめられないため、全重みの学習は始めません（LoRA を使ってください）"
    if required > usable:
        return (
            f"全重みの学習には約 {required / 1024**3:.1f}GB のメモリが要ります。"
            f"使える空きは約 {usable / 1024**3:.1f}GB です。LoRA にするか、解像度・バッチを下げてください"
        )
    return ""
