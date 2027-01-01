"""紙に描いた絵の写真に対する補正計画（補正項目と強さの列）を決める純粋ロジック。

入力種別（紙・ノート・本・漫画ページ・自動）と全体の補正強さ、有効にする補正項目から、
補正項目と強さの列を決定的に作る。画像の読み書き、紙の検出、モデル呼び出しは行わない。
補正は固定の順序（回転→透視→湾曲→影→露出→罫線→紙ノイズ）で並べ、
同じ入力に対して常に同じ計画を返す。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

# 受け付ける入力種別。
INPUT_TYPES: tuple[str, ...] = ("paper", "notebook", "book", "manga_page", "auto")

# 補正項目。タプルの並びがそのまま補正の実行順になる。
CORRECTION_ITEMS: tuple[str, ...] = (
    "rotation",
    "perspective",
    "page_curvature",
    "shadow_removal",
    "exposure_normalization",
    "notebook_line_removal",
    "paper_texture_suppression",
)

# 入力種別ごとの補正項目の基準強さ（0.0 は補正しない）。
# 罫線除去はノート向け、湾曲補正は本・漫画ページ向けとして既定を分けている。
# auto は両方の中間の既定にする（推測で絞らず、後段の検出結果で上書きできる値）。
BASE_STRENGTH: Mapping[str, Mapping[str, float]] = {
    "paper": {
        "rotation": 1.0,
        "perspective": 1.0,
        "page_curvature": 0.0,
        "shadow_removal": 0.8,
        "exposure_normalization": 0.6,
        "notebook_line_removal": 0.0,
        "paper_texture_suppression": 0.5,
    },
    "notebook": {
        "rotation": 1.0,
        "perspective": 1.0,
        "page_curvature": 0.0,
        "shadow_removal": 0.8,
        "exposure_normalization": 0.6,
        "notebook_line_removal": 1.0,
        "paper_texture_suppression": 0.5,
    },
    "book": {
        "rotation": 1.0,
        "perspective": 1.0,
        "page_curvature": 1.0,
        "shadow_removal": 0.8,
        "exposure_normalization": 0.6,
        "notebook_line_removal": 0.0,
        "paper_texture_suppression": 0.5,
    },
    "manga_page": {
        "rotation": 1.0,
        "perspective": 1.0,
        "page_curvature": 1.0,
        "shadow_removal": 0.8,
        "exposure_normalization": 0.6,
        "notebook_line_removal": 0.0,
        "paper_texture_suppression": 0.5,
    },
    "auto": {
        "rotation": 1.0,
        "perspective": 1.0,
        "page_curvature": 0.5,
        "shadow_removal": 0.8,
        "exposure_normalization": 0.6,
        "notebook_line_removal": 0.5,
        "paper_texture_suppression": 0.5,
    },
}

# 強さの小数点以下の桁数。計画の比較を安定させるために固定する。
STRENGTH_DECIMALS = 3


# {
#   責務: [CorrectionOptions: 利用者が個別に ON/OFF できる補正項目の設定を表す]
#   フィールド: [
#     page_curvature: ページ湾曲補正を行うか
#     shadow_removal: 影除去を行うか
#     notebook_line_removal: ノートの罫線除去を行うか
#   ]
#   処理: [1: 既定値はすべて ON とする]
# }
@dataclass(frozen=True)
class CorrectionOptions:
    page_curvature: bool = True
    shadow_removal: bool = True
    notebook_line_removal: bool = True


# {
#   責務: [CorrectionStep: 補正計画の1手順（補正項目と強さ）を表す]
#   フィールド: [
#     order: 実行順の番号（1 から始まる連番）
#     item: 補正項目名（CORRECTION_ITEMS のいずれか）
#     strength: 補正の強さ（0.0 より大きく 1.0 以下）
#   ]
#   処理: [1: 生成後に補正項目を固定の実行順で保持する]
# }
@dataclass(frozen=True)
class CorrectionStep:
    order: int
    item: str
    strength: float


# {
#   責務: [CorrectionPlan: 入力種別と強さから決まった補正手順の列を表す]
#   フィールド: [
#     input_type: 入力種別
#     correction_strength: 全体の補正強さ（0.0 以上 1.0 以下）
#     steps: 実行順に並んだ補正手順
#   ]
#   処理: [
#     1: 補正手順を実行順に保持する
#     2: 辞書形式へ変換して取り出せるようにする
#   ]
# }
@dataclass(frozen=True)
class CorrectionPlan:
    input_type: str
    correction_strength: float
    steps: tuple[CorrectionStep, ...]

    # {
    #   責務: [to_dict: 補正計画を JSON 化しやすい辞書へ変換する]
    #   処理: [
    #     1: 入力種別と全体の強さを写す
    #     2: 各手順を order / item / strength の辞書にする
    #   ]
    #   引数: []
    #   戻り値: [plan: 補正計画の辞書]
    # }
    def to_dict(self) -> dict:
        return {
            "input_type": self.input_type,
            "correction_strength": self.correction_strength,
            "steps": [
                {"order": s.order, "item": s.item, "strength": s.strength} for s in self.steps
            ],
        }


# {
#   責務: [validate_input_type: 入力種別が受け付けられる値か確認する]
#   処理: [
#     1: 文字列であることを確認する
#     2: INPUT_TYPES に含まれることを確認する
#   ]
#   引数: [input_type: 入力種別の文字列]
#   戻り値: [input_type: 検証済みの入力種別]
#   エラー: [ValueError: 未知の入力種別の場合]
# }
def validate_input_type(input_type: str) -> str:
    if not isinstance(input_type, str) or input_type not in INPUT_TYPES:
        raise ValueError(f"未知の入力種別です: {input_type!r}")
    return input_type


# {
#   責務: [validate_correction_strength: 補正の強さが 0.0 以上 1.0 以下の有限数か確認する]
#   処理: [
#     1: bool を除く数値であることを確認する
#     2: 有限かつ 0.0 以上 1.0 以下であることを確認する
#   ]
#   引数: [correction_strength: 全体の補正強さ]
#   戻り値: [strength: float に変換した補正強さ]
#   エラー: [ValueError: 数値でない、範囲外、または有限でない場合]
# }
def validate_correction_strength(correction_strength: float) -> float:
    if isinstance(correction_strength, bool) or not isinstance(correction_strength, (int, float)):
        raise ValueError(f"補正強さは数値で指定してください: {correction_strength!r}")
    value = float(correction_strength)
    if not math.isfinite(value) or value < 0.0 or value > 1.0:
        raise ValueError(f"補正強さは 0.0 以上 1.0 以下です: {correction_strength!r}")
    return value


# {
#   責務: [is_item_enabled: 利用者の設定で補正項目を有効にするか判定する]
#   処理: [
#     1: 設定で個別に切れる項目（湾曲・影・罫線）を判定する
#     2: それ以外の項目は常に有効とする
#   ]
#   引数: [
#     item: 補正項目名
#     options: 利用者の補正設定
#   ]
#   戻り値: [enabled: 有効な場合 true]
# }
def is_item_enabled(item: str, options: CorrectionOptions) -> bool:
    if item == "page_curvature":
        return options.page_curvature
    if item == "shadow_removal":
        return options.shadow_removal
    if item == "notebook_line_removal":
        return options.notebook_line_removal
    return True


# {
#   責務: [build_correction_plan: 入力種別・強さ・設定から補正計画を決定的に作る]
#   処理: [
#     1: 入力種別と全体の強さを検証する
#     2: 固定の実行順に各補正項目の強さを 基準強さ × 全体強さ で求める
#     3: 設定で無効な項目と強さが 0 になる項目を除外する
#     4: 残った項目に 1 から始まる実行順を付けて計画にまとめる
#   ]
#   引数: [
#     input_type: 入力種別（INPUT_TYPES のいずれか）
#     correction_strength: 全体の補正強さ（0.0 以上 1.0 以下）
#     options: 利用者の補正設定（省略時は既定値）
#   ]
#   戻り値: [plan: 実行順に並んだ補正計画]
#   エラー: [ValueError: 入力種別または補正強さが不正な場合]
# }
def build_correction_plan(
    input_type: str,
    correction_strength: float,
    options: CorrectionOptions | None = None,
) -> CorrectionPlan:
    kind = validate_input_type(input_type)
    strength = validate_correction_strength(correction_strength)
    settings = options if options is not None else CorrectionOptions()
    base = BASE_STRENGTH[kind]

    steps: list[CorrectionStep] = []
    for item in CORRECTION_ITEMS:
        if not is_item_enabled(item, settings):
            continue
        value = round(base[item] * strength, STRENGTH_DECIMALS)
        if value <= 0.0:
            continue
        steps.append(CorrectionStep(order=len(steps) + 1, item=item, strength=value))

    return CorrectionPlan(
        input_type=kind,
        correction_strength=strength,
        steps=tuple(steps),
    )
