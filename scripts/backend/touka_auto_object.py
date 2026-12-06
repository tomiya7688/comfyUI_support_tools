"""東華の自動対象検出の範囲と対象物プリセットの判定を、Tkinter・OpenCV非依存で行う。"""

from __future__ import annotations

# 動画として扱う拡張子（小文字）
VIDEO_SUFFIXES = frozenset({".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"})


# {
#   責務: [grabcut_rect: 前景推定に与える初期矩形を画像の外周から一定幅だけ内側に取る]
#   処理: [1: 余白を画像の短辺の8%・最低2pxで決める, 2: 余白を除いた矩形を(x, y, 幅, 高さ)で返す]
#   引数: [width: 画像幅, height: 画像高さ]
#   戻り値: [tuple[int, int, int, int]: 初期矩形]
# }
def grabcut_rect(width: int, height: int) -> tuple[int, int, int, int]:
    margin = max(2, min(width, height) * 8 // 100)
    return margin, margin, width - margin * 2, height - margin * 2


# {
#   責務: [padded_box: 検出した外接矩形に余白を付け、画像内に収めた範囲を返す]
#   処理: [1: 余白を画像の短辺の2%・最低2pxで決める, 2: 左上と右下を画像の範囲へ丸める]
#   引数: [x: 外接矩形のx, y: 外接矩形のy, box_width: 外接矩形の幅, box_height: 外接矩形の高さ, width: 画像幅, height: 画像高さ]
#   戻り値: [tuple[int, int, int, int]: (left, top, right, bottom)]
# }
def padded_box(
    x: int, y: int, box_width: int, box_height: int, width: int, height: int
) -> tuple[int, int, int, int]:
    padding = max(2, min(width, height) // 50)
    left = max(0, x - padding)
    top = max(0, y - padding)
    right = min(width, x + box_width + padding)
    bottom = min(height, y + box_height + padding)
    return left, top, right, bottom


# {
#   責務: [roi_text: 範囲を正規化した比率のROI文字列にする]
#   処理: [左上座標と幅高さを画像サイズで割り、小数6桁の「x,y,w,h」を作る]
#   引数: [box: (left, top, right, bottom), width: 画像幅, height: 画像高さ]
#   戻り値: [str: ROI文字列]
# }
def roi_text(box: tuple[int, int, int, int], width: int, height: int) -> str:
    left, top, right, bottom = box
    return (
        f"{left / width:.6f},{top / height:.6f},"
        f"{(right - left) / width:.6f},{(bottom - top) / height:.6f}"
    )


# {
#   責務: [choose_object_preset: 範囲の縦横比と前景の面積率から対象物プリセット名を決める]
#   処理: [1: 縦横比3以上はribbon, 2: 面積率0.45以上はsolid, 3: 縦横比1.8以下はcloth, 4: それ以外はregular]
#   引数: [box: (left, top, right, bottom), foreground_area: 最大輪郭の面積(px), width: 画像幅, height: 画像高さ]
#   戻り値: [str: 内部の対象物プリセット名]
# }
def choose_object_preset(
    box: tuple[int, int, int, int], foreground_area: float, width: int, height: int
) -> str:
    left, top, right, bottom = box
    long_side = max(right - left, bottom - top)
    short_side = max(1, min(right - left, bottom - top))
    aspect = long_side / short_side
    area = foreground_area / max(1, width * height)
    if aspect >= 3.0:
        return "ribbon"
    if area >= 0.45:
        return "solid"
    if aspect <= 1.8:
        return "cloth"
    return "regular"
