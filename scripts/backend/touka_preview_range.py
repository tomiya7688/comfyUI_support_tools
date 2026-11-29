"""東華のプレビュー範囲の計算を、Tkinter・OpenCV非依存で行う。"""

from __future__ import annotations

from scripts.backend.touka_auto_object import roi_text

# 候補プレビューの既定の長さ（秒）
DEFAULT_PREVIEW_SECONDS = 5.0
# 手動で選べる候補の長さの下限と上限（秒）
MIN_SELECTABLE_LENGTH = 0.5
MAX_SELECTABLE_LENGTH = 30.0
# 開始位置を動画の終わりから離す最小の余白（秒）
END_MARGIN_SECONDS = 0.1


# {
#   責務: [initial_preview_range: 手動選択ダイアログの初期値を入力欄の文字列から作る]
#   処理: [1: 開始秒を空欄0として数値化し動画長に収める, 2: 長さを空欄5として数値化し0.5秒以上・動画長以下に収める]
#   引数: [start_text: 開始秒の入力文字列, length_text: 長さの入力文字列, duration: 動画長（秒）]
#   戻り値: [tuple[float, float]: (開始秒, 長さ秒)]
#   エラー: [ValueError: 数値にできない入力の場合]
# }
def initial_preview_range(
    start_text: str, length_text: str, duration: float
) -> tuple[float, float]:
    start = min(float(start_text or 0), duration)
    length = min(
        max(MIN_SELECTABLE_LENGTH, float(length_text or DEFAULT_PREVIEW_SECONDS)), duration
    )
    return start, length


# {
#   責務: [confirmed_preview_range: 選択された範囲を動画の終わりに収まる値へ丸める]
#   処理: [1: 開始を終端の余白より前に収める, 2: 長さを開始から動画の終わりまでに収める]
#   引数: [start: 選択された開始秒, length: 選択された長さ秒, duration: 動画長（秒）]
#   戻り値: [tuple[float, float]: 丸めた(開始秒, 長さ秒)]
# }
def confirmed_preview_range(start: float, length: float, duration: float) -> tuple[float, float]:
    selected_start = min(start, max(0, duration - END_MARGIN_SECONDS))
    selected_length = min(length, max(0.1, duration - selected_start))
    return selected_start, selected_length


# {
#   責務: [representative_window: 最も情報量が多いフレームを中心に、既定長の代表区間を作る]
#   処理: [1: 長さを既定値と動画長の小さい方にする, 2: 中心から長さの半分を引いて開始を求める, 3: 動画の範囲に収める]
#   引数: [best_frame: 最高スコアのフレーム番号, fps: 動画のfps, total_frames: 総フレーム数]
#   戻り値: [tuple[float, float]: (開始秒, 長さ秒)]
# }
def representative_window(best_frame: int, fps: float, total_frames: int) -> tuple[float, float]:
    duration = total_frames / fps
    length = min(DEFAULT_PREVIEW_SECONDS, duration)
    center = best_frame / fps
    start = min(max(0.0, center - length / 2), max(0.0, duration - length))
    return start, length


# {
#   責務: [frame_score: フレームの細部量と前フレームからの動きを1つの候補スコアにする]
#   処理: [細部量は2000で頭打ちにして0.02倍、動きは1.5倍して加算する]
#   引数: [detail: ラプラシアン分散, motion: 前フレームとの平均絶対差]
#   戻り値: [float: 候補スコア]
# }
def frame_score(detail: float, motion: float) -> float:
    return min(detail, 2000.0) * 0.02 + motion * 1.5


# {
#   責務: [parse_roi: ROI文字列を4つの比率に変換する]
#   処理: [カンマで分け、要素が4つの時だけ小数の組を返す]
#   引数: [text: 「x,y,w,h」形式の文字列]
#   戻り値: [tuple[float, float, float, float] | None: 4つの比率。空や要素数違いはNone]
#   エラー: [ValueError: 要素に数値でないものがある場合]
# }
def parse_roi(text: str) -> tuple[float, float, float, float] | None:
    if not text.strip():
        return None
    values = tuple(float(value) for value in text.split(","))
    return values if len(values) == 4 else None


# {
#   責務: [roi_pixel_box: 比率のROIを画像上の解析範囲（左上と右下）へ変換する]
#   処理: [1: 左上を比率から求める, 2: 幅と高さは最低2pxにして画像内に収める]
#   引数: [roi: 比率のROI, width: 画像幅, height: 画像高さ]
#   戻り値: [tuple[int, int, int, int]: (x, y, right, bottom)]
# }
def roi_pixel_box(
    roi: tuple[float, float, float, float], width: int, height: int
) -> tuple[int, int, int, int]:
    x = int(roi[0] * width)
    y = int(roi[1] * height)
    right = min(width, x + max(2, int(roi[2] * width)))
    bottom = min(height, y + max(2, int(roi[3] * height)))
    return x, y, right, bottom


# {
#   責務: [video_frame_step: 自動解析で飛ばすフレーム数を決める]
#   処理: [fpsを整数にして1未満なら1にする]
#   引数: [fps: 動画のfps]
#   戻り値: [int: 1秒おきのフレーム数（最低1）]
# }
def video_frame_step(fps: float) -> int:
    return max(1, int(fps))


# {
#   責務: [roi_from_drag: 画面上でドラッグした矩形を、画像内の比率ROI文字列へ変換する]
#   処理: [1: 2点を画像内に収めて左右・上下を並べる, 2: 幅か高さが4px未満なら範囲なしとしてNoneを返す, 3: 比率ROI文字列を作る]
#   引数: [x0: 開始x, y0: 開始y, x1: 終了x, y1: 終了y, width: 表示画像の幅, height: 表示画像の高さ]
#   戻り値: [str | None: 比率ROI文字列。小さすぎる場合はNone]
# }
def roi_from_drag(x0: int, y0: int, x1: int, y1: int, width: int, height: int) -> str | None:
    left, right = sorted((max(0, min(width, x0)), max(0, min(width, x1))))
    top, bottom = sorted((max(0, min(height, y0)), max(0, min(height, y1))))
    if right - left < 4 or bottom - top < 4:
        return None
    return roi_text((left, top, right, bottom), width, height)
