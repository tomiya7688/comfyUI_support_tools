"""Video frame analysis normalization: letterbox detection, PTS conversion, VFR detection.

2次元のグレースケール画素行（値は0..255）と、動画のPTS値だけを扱う純粋関数の集まり。
I/O・外部ライブラリ・Application固有の処理は持たない。
"""

from collections.abc import Sequence

# 固定fpsとみなすPTS差分のばらつきの上限（タイムベースの最小単位の数）。ミリ秒丸めの1〜2単位のずれを許容する
VFR_PTS_TOLERANCE = 2


# {
# 責務: [ _is_dark_row: 1行の画素がすべて黒帯の閾値以下かを判定する ]
# 処理: [ 1: 行の最大値を求める, 2: 閾値以下かを返す, 3: 空の行は黒として扱う ]
# 引数: [ row: 判定する1行の画素値, threshold: 黒とみなす最大値 ]
# 戻り値: [ is_dark: 行が黒帯とみなせる場合 True ]
# 補足: [ 空の行は画素がないため黒とみなす ]
# }
def _is_dark_row(row: Sequence[int], threshold: int) -> bool:
    return max(row, default=0) <= threshold


# {
# 責務: [ detect_letterbox: 上下の黒帯（レターボックス）の行数を検出する ]
# 処理: [ 1: 先頭から黒い行を数える, 2: 残りの行で末尾から黒い行を数える, 3: 上下の合計が全行数を超えないようにする ]
# 引数: [ rows: 2次元のグレースケール画素行, threshold: 黒とみなす画素値の最大値（既定16） ]
# 戻り値: [ top_bottom: (上側の黒帯行数, 下側の黒帯行数) のタプル。黒帯が無い場合は (0, 0) ]
# エラー: [ なし。空の入力は (0, 0) を返す ]
# 補足: [ 全行が黒の場合は上側に全行を数え、下側は 0 とする ]
# }
def detect_letterbox(rows: Sequence[Sequence[int]], threshold: int = 16) -> tuple[int, int]:
    total = len(rows)
    if total == 0:
        return (0, 0)
    # 先頭から黒い行を数える
    top = 0
    while top < total and _is_dark_row(rows[top], threshold):
        top += 1
    if top == total:
        return (top, 0)
    # 残りの行で末尾から黒い行を数える（上側と重ならないようにする）
    bottom = 0
    while bottom < total - top and _is_dark_row(rows[total - 1 - bottom], threshold):
        bottom += 1
    return (top, bottom)


# {
# 責務: [ crop_letterbox: 上下の黒帯を取り除いた画素行を返す ]
# 処理: [ 1: detect_letterboxで黒帯の行数を求める, 2: 黒帯を除いた範囲の行を複製して返す, 3: 全行が黒の場合は先頭の1行だけを残す ]
# 引数: [ rows: 2次元のグレースケール画素行, threshold: 黒とみなす画素値の最大値（既定16） ]
# 戻り値: [ cropped: 黒帯を除いた画素行（少なくとも1行）。元の行は変更しない ]
# エラー: [ ValueError: rows が空の場合 ]
# 補足: [ 全行が黒のフレームでも1行は残す ]
# }
def crop_letterbox(rows: Sequence[Sequence[int]], threshold: int = 16) -> list[list[int]]:
    if len(rows) == 0:
        raise ValueError("rows must not be empty")
    top, bottom = detect_letterbox(rows, threshold)
    end = len(rows) - bottom
    if top >= end:
        # 全行が黒の場合は先頭の1行だけを残す
        return [list(rows[0])]
    return [list(row) for row in rows[top:end]]


# {
# 責務: [ pts_to_seconds: PTS値を秒へ変換する ]
# 処理: [ 1: 分母が正であることを確認する, 2: pts × 分子 ÷ 分母で秒を求める ]
# 引数: [ pts: 表示時刻（time_baseの単位）, time_base_num: time_baseの分子, time_base_den: time_baseの分母（正の値） ]
# 戻り値: [ seconds: 秒単位の時刻 ]
# エラー: [ ValueError: time_base_den が 0 以下の場合 ]
# 補足: [ 浮動小数の誤差を抑えるため、先に分子との積を整数で計算する ]
# }
def pts_to_seconds(pts: int, time_base_num: int, time_base_den: int) -> float:
    if time_base_den <= 0:
        raise ValueError("time_base_den must be positive")
    return (pts * time_base_num) / time_base_den


# {
# 責務: [ is_variable_frame_rate: PTS列の間隔が一定でないか（可変フレームレートか）を判定する ]
# 処理: [ 1: 3個未満なら判定しない, 2: 連続するPTSの差分を求める, 3: 差分の最大と最小の差がtolerance を超えるかを返す ]
# 引数: [ pts_list: フレームのPTS値の列（表示順）, tolerance: 固定fps とみなす差分のばらつきの上限（タイムベースの最小単位、既定 VFR_PTS_TOLERANCE = 2）。ミリ秒などに丸められた固定fpsの1単位ずれを許容するため ]
# 戻り値: [ is_vfr: 差分の最大と最小の差が tolerance を超える場合 True、以内の場合やPTSが3個未満の場合 False ]
# エラー: [ ValueError: tolerance が負の場合 ]
# 補足: [ 差分の比較は整数で行う。tolerance=0 なら全差分が完全に等しい場合のみ固定扱いになる ]
# }
def is_variable_frame_rate(pts_list: Sequence[int], tolerance: int = VFR_PTS_TOLERANCE) -> bool:
    if tolerance < 0:
        raise ValueError("tolerance must not be negative")
    if len(pts_list) < 3:
        return False
    deltas = [later - earlier for earlier, later in zip(pts_list, pts_list[1:], strict=False)]
    return max(deltas) - min(deltas) > tolerance
