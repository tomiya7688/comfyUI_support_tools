"""Image Dataset Classifier 用の軸ラベルを決定的に作る純粋ロジック。

画像の読み込みやファイル I/O は行わない。呼び出し側が求めた代表色と要約値から、
style 軸・background 軸のラベルを決める。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# 彩度要約値がこの値未満なら monochrome とする
SATURATION_LOW_MAX = 0.2
# 彩度要約値がこの値以上なら vivid とする
SATURATION_HIGH_MIN = 0.6
# 明暗要約値がこの値未満なら dark とする
BRIGHTNESS_DARK_MAX = 0.35
# 明暗要約値がこの値以上なら bright とする
BRIGHTNESS_BRIGHT_MIN = 0.65

# style 軸のラベル
STYLE_MONOCHROME = "monochrome"
STYLE_STANDARD = "standard"
STYLE_VIVID = "vivid"
# background 軸のラベル
BACKGROUND_DARK = "dark"
BACKGROUND_MID = "mid"
BACKGROUND_BRIGHT = "bright"

# チャンネル値の最小値と最大値（8bit）
_MIN_CHANNEL = 0
_MAX_CHANNEL = 255
# 要約値の最小値と最大値
_MIN_SUMMARY = 0.0
_MAX_SUMMARY = 1.0


# {
#   責務: [DatasetClassificationLabels: 画像1枚分の軸ラベルを保持する]
#   フィールド: [
#     style: 彩度から決めた style 軸のラベル
#     background: 明暗から決めた background 軸のラベル
#   ]
# }
@dataclass(frozen=True)
class DatasetClassificationLabels:
    style: str
    background: str


# {
#   責務: [_is_real_number: 値が有限な実数（bool除く）かを判定する]
#   処理: [bool を除外し、int または float で有限な値かを確認する]
#   引数: [value: 判定対象の値]
#   戻り値: [bool: 有限な実数ならTrue]
# }
def _is_real_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


# {
#   責務: [_validate_summary: 明暗または彩度の要約値が0.0〜1.0の実数かを検証する]
#   処理: [実数であることを確認し、範囲外なら例外にする]
#   引数: [name: エラー表示に使う要約値の名前, value: 検証対象の要約値]
#   戻り値: []
#   エラー: [ValueError: 実数でない、または0.0〜1.0の範囲外の場合]
# }
def _validate_summary(name: str, value: object) -> None:
    if not _is_real_number(value):
        raise ValueError(f"{name}は有限な実数で指定してください")
    if not _MIN_SUMMARY <= value <= _MAX_SUMMARY:
        raise ValueError(f"{name}は0.0〜1.0の範囲で指定してください")


# {
#   責務: [_validate_colors: 代表色の一覧が空でなく、各RGB値が0〜255の整数かを検証する]
#   処理: [空リストを拒否し、各要素が3要素の整数タプルで範囲内かを確認する]
#   引数: [colors: 代表色のRGBタプルの列]
#   戻り値: []
#   エラー: [ValueError: 空、または色の形式・範囲が不正な場合]
# }
def _validate_colors(colors: Sequence[tuple[int, int, int]]) -> None:
    if isinstance(colors, (str, bytes)) or len(colors) == 0:
        raise ValueError("代表色は1色以上のリストで指定してください")
    for color in colors:
        if isinstance(color, (str, bytes)) or len(color) != 3:
            raise ValueError("代表色はRGBの3要素タプルで指定してください")
        for channel in color:
            if isinstance(channel, bool) or not isinstance(channel, int):
                raise ValueError("RGB値は整数で指定してください")
            if not _MIN_CHANNEL <= channel <= _MAX_CHANNEL:
                raise ValueError("RGB値は0〜255の範囲で指定してください")


# {
#   責務: [_is_gray_palette: 代表色がすべて無彩色（R=G=B）かを判定する]
#   処理: [各色のR、G、Bが同じ値かを順に確認する]
#   引数: [colors: 検証済みの代表色のRGBタプルの列]
#   戻り値: [bool: 全色が無彩色ならTrue]
# }
def _is_gray_palette(colors: Sequence[tuple[int, int, int]]) -> bool:
    return all(r == g == b for r, g, b in colors)


# {
#   責務: [_decide_style_label: 彩度と代表色から style 軸のラベルを決める]
#   処理: [1: 代表色が全て無彩色ならmonochromeとする 2: 彩度が低い閾値未満ならmonochromeとする 3: 彩度が高い閾値以上ならvividとする 4: それ以外はstandardとする]
#   引数: [colors: 検証済みの代表色のRGBタプルの列, saturation: 彩度の要約値（0.0〜1.0）]
#   戻り値: [str: style 軸のラベル]
# }
def _decide_style_label(colors: Sequence[tuple[int, int, int]], saturation: float) -> str:
    if _is_gray_palette(colors):
        return STYLE_MONOCHROME
    if saturation < SATURATION_LOW_MAX:
        return STYLE_MONOCHROME
    if saturation >= SATURATION_HIGH_MIN:
        return STYLE_VIVID
    return STYLE_STANDARD


# {
#   責務: [_decide_background_label: 明暗の要約値から background 軸のラベルを決める]
#   処理: [1: 明暗が暗い閾値未満ならdarkとする 2: 明暗が明るい閾値以上ならbrightとする 3: それ以外はmidとする]
#   引数: [brightness: 明暗の要約値（0.0〜1.0）]
#   戻り値: [str: background 軸のラベル]
# }
def _decide_background_label(brightness: float) -> str:
    if brightness < BRIGHTNESS_DARK_MAX:
        return BACKGROUND_DARK
    if brightness >= BRIGHTNESS_BRIGHT_MIN:
        return BACKGROUND_BRIGHT
    return BACKGROUND_MID


# {
#   責務: [classify_dataset_labels: 代表色と要約値から style 軸・background 軸のラベルを決定的に作る]
#   処理: [1: 代表色の空や範囲外を検証する 2: 明暗と彩度の要約値を検証する 3: 彩度から style 軸を決める 4: 明暗から background 軸を決める 5: 結果を返す]
#   引数: [
#     colors: 代表色のRGBタプルの列（各値は0〜255の整数、空不可）
#     brightness: 明暗の要約値（0.0〜1.0）
#     saturation: 彩度の要約値（0.0〜1.0）
#   ]
#   戻り値: [DatasetClassificationLabels: style 軸と background 軸のラベル]
#   エラー: [ValueError: 代表色が空・範囲外、または要約値が実数でない・0.0〜1.0の範囲外の場合]
# }
def classify_dataset_labels(
    colors: Sequence[tuple[int, int, int]],
    brightness: float,
    saturation: float,
) -> DatasetClassificationLabels:
    _validate_colors(colors)
    _validate_summary("brightness", brightness)
    _validate_summary("saturation", saturation)
    return DatasetClassificationLabels(
        style=_decide_style_label(colors, saturation),
        background=_decide_background_label(brightness),
    )
