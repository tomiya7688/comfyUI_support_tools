"""Face Style Retouch の顔領域の矩形幾何（余白の拡張・画像内への切り詰め・重なり率）の純粋ロジック。

画素マスクや顔検出器は使わず、整数の矩形だけを扱う。髪や輪郭の精密なマスクは後段で作る。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 顔領域の一辺の最小画素数。これより小さい顔は表情・線の変更が崩れやすいため警告対象にする。
# 値は暫定で、実画像での確認は未確認。
FACE_MIN_SIDE_PX = 64
# 余白の比率の許容範囲（一辺の長さに対する割合）。
MARGIN_RATIO_MIN = 0.0
MARGIN_RATIO_MAX = 1.0


# {
#   責務: [FaceBox: 画像座標系の整数矩形（顔・髪・編集領域）を表す]
#   フィールド: [
#     x: 左上の横座標（0以上）
#     y: 左上の縦座標（0以上）
#     width: 幅（1以上）
#     height: 高さ（1以上）
#   ]
#   処理: [
#     1: 座標と寸法が整数で範囲内か検証する
#     2: 面積と重なり率を計算する
#   ]
#   補足: [右端・下端は x + width・y + height の排他的な境界とする]
# }
@dataclass(frozen=True)
class FaceBox:
    x: int
    y: int
    width: int
    height: int

    # {
    #   責務: [__post_init__: 生成直後に座標と寸法が整数で範囲内か検証する]
    #   処理: [
    #     1: x と y が0以上の整数か確認する
    #     2: width と height が1以上の整数か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 型が不正、または範囲外の場合]
    # }
    def __post_init__(self) -> None:
        for name in ("x", "y"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} は0以上の整数で指定してください")
        for name in ("width", "height"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} は1以上の整数で指定してください")

    # {
    #   責務: [area: 矩形の面積（画素数）を返す]
    #   処理: [1: width と height の積を返す]
    #   引数: []
    #   戻り値: [面積（画素数）]
    # }
    @property
    def area(self) -> int:
        return self.width * self.height

    # {
    #   責務: [overlap_ratio: 自分の面積に対する他の矩形との重なりの割合を返す]
    #   処理: [
    #     1: 2つの矩形の共通部分の幅と高さを求める
    #     2: 共通部分が無ければ0とする
    #     3: 共通部分の面積を自分の面積で割る
    #   ]
    #   引数: [other: 比較する矩形]
    #   戻り値: [0.0 から 1.0 の重なり率]
    # }
    def overlap_ratio(self, other: FaceBox) -> float:
        inter_width = min(self.x + self.width, other.x + other.width) - max(self.x, other.x)
        inter_height = min(self.y + self.height, other.y + other.height) - max(self.y, other.y)
        if inter_width <= 0 or inter_height <= 0:
            return 0.0
        return (inter_width * inter_height) / self.area


# {
#   責務: [_clip_to_image: 排他的な境界の座標を画像内に切り詰めて FaceBox を作る]
#   処理: [
#     1: 左上を0以上、右下を画像サイズ以下に切り詰める
#     2: 切り詰め後に幅か高さが0以下なら、画像外として拒否する
#     3: 切り詰めた矩形を FaceBox として返す
#   ]
#   引数: [
#     left: 左端の座標（画像外を含んでよい）
#     top: 上端の座標（画像外を含んでよい）
#     right: 右端の排他的な座標（画像外を含んでよい）
#     bottom: 下端の排他的な座標（画像外を含んでよい）
#     image_width: 画像の幅
#     image_height: 画像の高さ
#   ]
#   戻り値: [画像内に収まった FaceBox]
#   エラー: [ValueError: 切り詰めた結果が空になる（画像の外にある）場合]
# }
def _clip_to_image(
    left: int, top: int, right: int, bottom: int, image_width: int, image_height: int
) -> FaceBox:
    x0 = max(0, left)
    y0 = max(0, top)
    x1 = min(image_width, right)
    y1 = min(image_height, bottom)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("顔領域が画像の外にあります")
    return FaceBox(x=x0, y=y0, width=x1 - x0, height=y1 - y0)


# {
#   責務: [_validate_image_size: 画像の幅と高さが1以上の整数か検証する]
#   処理: [
#     1: 幅と高さがboolでない1以上の整数か確認する
#   ]
#   引数: [image_width: 画像の幅, image_height: 画像の高さ]
#   戻り値: []
#   エラー: [ValueError: 画像サイズが不正な場合]
# }
def _validate_image_size(image_width: int, image_height: int) -> None:
    for value in (image_width, image_height):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("画像サイズは1以上の整数で指定してください")


# {
#   責務: [clip_box: 矩形を画像の範囲内に切り詰める]
#   処理: [
#     1: 画像サイズを検証する
#     2: 矩形を画像の範囲に切り詰める
#   ]
#   引数: [
#     box: 切り詰める矩形
#     image_width: 画像の幅
#     image_height: 画像の高さ
#   ]
#   戻り値: [画像内に収まった FaceBox]
#   エラー: [ValueError: 画像サイズが不正、または矩形が画像の外にある場合]
# }
def clip_box(box: FaceBox, image_width: int, image_height: int) -> FaceBox:
    _validate_image_size(image_width, image_height)
    return _clip_to_image(
        box.x, box.y, box.x + box.width, box.y + box.height, image_width, image_height
    )


# {
#   責務: [expand_box: 顔の矩形を一辺の長さに対する比率で広げ、画像内に切り詰めて編集領域を作る]
#   処理: [
#     1: 余白比率と画像サイズを検証する
#     2: 長い辺に比率を掛けて四捨五入し、四方向の余白を求める
#     3: 矩形を余白分広げ、画像の範囲に切り詰める
#   ]
#   引数: [
#     box: 元の顔矩形
#     margin_ratio: 余白の比率（0.0 から 1.0）
#     image_width: 画像の幅
#     image_height: 画像の高さ
#   ]
#   戻り値: [余白を含み画像内に収まった編集領域の FaceBox]
#   エラー: [ValueError: 余白比率が範囲外、画像サイズが不正、または画像の外にある場合]
# }
def expand_box(box: FaceBox, margin_ratio: float, image_width: int, image_height: int) -> FaceBox:
    if isinstance(margin_ratio, bool) or not isinstance(margin_ratio, (int, float)):
        raise ValueError("margin_ratio は数値で指定してください")
    if not math.isfinite(margin_ratio):
        raise ValueError("margin_ratio は有限の数値で指定してください")
    if not MARGIN_RATIO_MIN <= margin_ratio <= MARGIN_RATIO_MAX:
        raise ValueError(
            f"margin_ratio は {MARGIN_RATIO_MIN} 以上 {MARGIN_RATIO_MAX} 以下で指定してください"
        )
    _validate_image_size(image_width, image_height)
    # 余白は整数画素へ四捨五入する（0.5 は切り上げ）
    margin = int(math.floor(max(box.width, box.height) * margin_ratio + 0.5))
    return _clip_to_image(
        box.x - margin,
        box.y - margin,
        box.x + box.width + margin,
        box.y + box.height + margin,
        image_width,
        image_height,
    )


# {
#   責務: [is_resolution_sufficient: 顔領域の短い辺が最小画素数以上かを判定する]
#   処理: [
#     1: 幅と高さの短い方を求める
#     2: 最小画素数以上なら真を返す
#   ]
#   引数: [
#     box: 判定する顔領域
#     min_side: 必要な最小の一辺（画素数）
#   ]
#   戻り値: [十分な解像度なら True、小さすぎれば False]
# }
def is_resolution_sufficient(box: FaceBox, min_side: int = FACE_MIN_SIDE_PX) -> bool:
    return min(box.width, box.height) >= min_side
