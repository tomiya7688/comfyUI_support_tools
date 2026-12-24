"""標準Post Processor群の幾何計算（縮小・切り抜き・余白）の純粋ロジック。

画像の読み書きやPillow等の画像ライブラリを使わず、画像の幅と高さ（整数）だけから
出力寸法と矩形（整数）を決定的に求める。比は fractions.Fraction で厳密に計算し、
浮動小数の誤差で結果が揺れないようにする。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction


# {
#   責務: [Size: 画像の幅と高さ（ピクセル、正の整数）を保持する]
#   フィールド: [
#     width: 幅（ピクセル）
#     height: 高さ（ピクセル）
#   ]
#   処理: [
#     1: width と height が正の整数か検証する
#   ]
#   エラー: [ValueError: 型が不正、または0以下の場合]
# }
@dataclass(frozen=True)
class Size:
    width: int
    height: int

    # {
    #   責務: [__post_init__: 生成直後に幅と高さを検証する]
    #   処理: [
    #     1: widthとheightが整数（bool除く）か検証する
    #     2: widthとheightが1以上か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 型が不正、または1未満の場合]
    # }
    def __post_init__(self) -> None:
        _require_positive_int(self.width, "width")
        _require_positive_int(self.height, "height")


# {
#   責務: [Rect: 画像内の矩形（左上座標と幅・高さ、整数）を保持する]
#   フィールド: [
#     x: 左上のx座標（ピクセル、0以上）
#     y: 左上のy座標（ピクセル、0以上）
#     width: 幅（ピクセル、1以上）
#     height: 高さ（ピクセル、1以上）
#   ]
#   処理: [
#     1: x, y が0以上、width, height が1以上の整数か検証する
#   ]
#   エラー: [ValueError: 型が不正、または範囲外の場合]
# }
@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    # {
    #   責務: [__post_init__: 生成直後に座標と寸法を検証する]
    #   処理: [
    #     1: xとyが0以上の整数（bool除く）か検証する
    #     2: widthとheightが1以上の整数（bool除く）か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 型が不正、または範囲外の場合]
    # }
    def __post_init__(self) -> None:
        _require_non_negative_int(self.x, "x")
        _require_non_negative_int(self.y, "y")
        _require_positive_int(self.width, "width")
        _require_positive_int(self.height, "height")


# {
#   責務: [_require_positive_int: 値が1以上の整数（bool除く）であることを検証する]
#   処理: [
#     1: 型が int かつ bool でないことを確認する
#     2: 1以上であることを確認する
#   ]
#   引数: [
#     value: 検証する値
#     name: エラーメッセージに使う引数名
#   ]
#   戻り値: []
#   エラー: [ValueError: 型が不正、または1未満の場合]
# }
def _require_positive_int(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if value < 1:
        raise ValueError(f"{name} は1以上で指定してください")


# {
#   責務: [_require_non_negative_int: 値が0以上の整数（bool除く）であることを検証する]
#   処理: [
#     1: 型が int かつ bool でないことを確認する
#     2: 0以上であることを確認する
#   ]
#   引数: [
#     value: 検証する値
#     name: エラーメッセージに使う引数名
#   ]
#   戻り値: []
#   エラー: [ValueError: 型が不正、または0未満の場合]
# }
def _require_non_negative_int(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if value < 0:
        raise ValueError(f"{name} は0以上で指定してください")


# {
#   責務: [compute_fit_size: 縦横比を保ったまま箱の内側へ収まる出力寸法を求める（縮小専用ではなく拡大も含む）]
#   処理: [
#     1: 元画像と箱の幅・高さの比を Fraction で求め、小さい方を倍率にする
#     2: 倍率を元の幅・高さに掛け、小数点以下を切り捨てる
#     3: 切り捨て結果が0になる場合は1ピクセルに補正する
#     4: 出力寸法を Size として返す
#   ]
#   引数: [
#     source: 元画像の寸法
#     box: 収めたい箱の寸法
#   ]
#   戻り値: [箱の内側へ縦横比を保って収まる出力寸法]
#   エラー: [ValueError: source または box が不正な場合]
# }
def compute_fit_size(source: Size, box: Size) -> Size:
    scale = min(Fraction(box.width, source.width), Fraction(box.height, source.height))
    width = max(1, math.floor(source.width * scale))
    height = max(1, math.floor(source.height * scale))
    return Size(width=width, height=height)


# {
#   責務: [compute_cover_crop: 目標の縦横比になるよう元画像から中央基準の切り抜き矩形を求める]
#   処理: [
#     1: 元画像の縦横比と目標の縦横比を比較する
#     2: 元画像が横長なら高さ全体を使い、幅を目標比に合わせて決める
#     3: 元画像が縦長または同比なら幅全体を使い、高さを目標比に合わせて決める
#     4: 切り捨てた幅・高さを元画像に対して中央へ配置する左上座標を求める
#     5: 元画像内の切り抜き矩形を Rect として返す
#   ]
#   引数: [
#     source: 元画像の寸法
#     target: 切り抜き後に目標とする寸法（縦横比のみ使う）
#   ]
#   戻り値: [元画像内の切り抜き矩形（整数）]
#   エラー: [ValueError: source または target が不正な場合]
# }
def compute_cover_crop(source: Size, target: Size) -> Rect:
    if source.width * target.height >= source.height * target.width:
        crop_height = source.height
        crop_width = min(
            source.width,
            max(1, math.floor(Fraction(source.height * target.width, target.height))),
        )
    else:
        crop_width = source.width
        crop_height = min(
            source.height,
            max(1, math.floor(Fraction(source.width * target.height, target.width))),
        )
    x = (source.width - crop_width) // 2
    y = (source.height - crop_height) // 2
    return Rect(x=x, y=y, width=crop_width, height=crop_height)


# {
#   責務: [compute_letterbox_rect: 元画像を縦横比を保って余白付きのキャンバスへ中央配置する矩形を求める]
#   処理: [
#     1: compute_fit_size で元画像をキャンバス内へ収まる寸法にする
#     2: キャンバスとの差を2で割り、小数点以下を切り捨てて左上座標にする
#     3: 配置先の矩形を Rect として返す
#   ]
#   引数: [
#     source: 元画像の寸法
#     canvas: 余白を含む最終キャンバスの寸法
#   ]
#   戻り値: [キャンバス内で元画像を置く矩形（余白は矩形の外側）]
#   エラー: [ValueError: source または canvas が不正な場合]
# }
def compute_letterbox_rect(source: Size, canvas: Size) -> Rect:
    fitted = compute_fit_size(source, canvas)
    x = (canvas.width - fitted.width) // 2
    y = (canvas.height - fitted.height) // 2
    return Rect(x=x, y=y, width=fitted.width, height=fitted.height)
