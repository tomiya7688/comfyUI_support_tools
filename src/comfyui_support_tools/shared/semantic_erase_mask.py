from __future__ import annotations

from collections.abc import Sequence

from .semantic_erase_core import MaskSpec, RectRange

# 消去範囲の膨張段階（tight は膨張なし、normal と expanded は対象の短辺に対する割合で決める）
DILATION_LEVELS: tuple[str, ...] = ("tight", "normal", "expanded")
# 膨張段階ごとの膨張率（百分率。対象の短辺に掛けて膨張量を求める）
DILATION_PERCENT: dict[str, int] = {"tight": 0, "normal": 10, "expanded": 25}
# 膨張量の上限（画素）。大きすぎる膨張で対象外を巻き込まないための安全側の上限
MAX_DILATION_RADIUS = 64


# {
# 責務: [ _require_int: 値がboolではない整数であることを検証する ]
# 処理: [ 1: boolを除外する, 2: intでなければ例外にする ]
# 引数: [ name: エラー文に出す項目名, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 整数でない場合 ]
# }
def _require_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}は整数で指定してください")


# {
# 責務: [ clip_rect_to_image: 矩形を画像の範囲に切り詰め、画像外の部分を除く ]
# 処理: [ 1: 画像寸法を検証する, 2: 矩形の左上を0以上、右下を画像寸法以下に切り詰める, 3: 切り詰め後に幅と高さが残るかを確認する ]
# 引数: [ rect: 切り詰める矩形, image_width: 画像の横幅, image_height: 画像の縦幅 ]
# 戻り値: [ RectRange | None: 画像内に残った矩形、画像内に1画素も残らない場合は None ]
# エラー: [ ValueError: 矩形の型が不正、または画像寸法が1未満の場合 ]
# 補足: [ 範囲の境界を画像内へ正規化するために使う。切り詰めた結果は元の矩形の内側に必ず収まる ]
# }
def clip_rect_to_image(rect: RectRange, image_width: int, image_height: int) -> RectRange | None:
    if not isinstance(rect, RectRange):
        raise ValueError("rectはRectRangeで指定してください")
    for name, value in (("image_width", image_width), ("image_height", image_height)):
        _require_int(name, value)
        if value < 1:
            raise ValueError(f"{name}は1以上で指定してください")
    left = max(0, rect.left)
    top = max(0, rect.top)
    right = min(image_width, rect.right)
    bottom = min(image_height, rect.bottom)
    # 切り詰めた結果に幅か高さが残らない場合は、画像内に対象が無いことになる
    if right <= left or bottom <= top:
        return None
    return RectRange(left, top, right, bottom)


# {
# 責務: [ mask_from_rows: 0と1（または真偽値）の二次元配列から二値マスクを作る ]
# 処理: [ 1: 行が空でないことと各行の長さが揃うことを確認する, 2: 各画素が真偽値または0・1の整数かを確認する, 3: 行優先の画素列へ変換して MaskSpec を作る ]
# 引数: [ rows: 上の行から順に並べた画素の行の列 ]
# 戻り値: [ MaskSpec: 検証済みの二値マスク ]
# エラー: [ ValueError: 行が空、行の長さが不揃い、または画素が0・1・真偽値以外の場合 ]
# 補足: [ 手動で描いたマスクの取り込みに使う。値の解釈は利用者の入力に依存せず、0以外を前景とはみなさない ]
# }
def mask_from_rows(rows: Sequence[Sequence[int]]) -> MaskSpec:
    if not rows:
        raise ValueError("マスクの行は1行以上で指定してください")
    width = len(rows[0])
    if width == 0:
        raise ValueError("マスクの列は1列以上で指定してください")
    bits: list[bool] = []
    for row in rows:
        if len(row) != width:
            raise ValueError("マスクの各行の長さを揃えてください")
        for value in row:
            if isinstance(value, bool):
                bits.append(value)
            elif isinstance(value, int) and value in (0, 1):
                bits.append(value == 1)
            else:
                raise ValueError("マスクの画素は0か1で指定してください")
    return MaskSpec(width=width, height=len(rows), bits=tuple(bits))


# {
# 責務: [ compute_dilation_radius: 膨張段階と対象の大きさから膨張量（画素）を決める ]
# 処理: [ 1: 矩形と段階の型・値域を確認する, 2: tight なら0を返す, 3: 対象の短辺に膨張率を掛けて整数演算で四捨五入する, 4: 1以上かつ上限以下に収める ]
# 引数: [ bbox: 消去対象の外接矩形, level: 膨張段階（DILATION_LEVELS のいずれか）]
# 戻り値: [ int: 膨張量（画素、0〜MAX_DILATION_RADIUS）]
# エラー: [ ValueError: 矩形の型が不正、または段階が仕様外の場合 ]
# 補足: [ 短辺を基準にするため、細い対象の周囲（影・にじみ）と大きな対象の周囲で同じ割合の余白になる。浮動小数点を使わず決定的にする ]
# }
def compute_dilation_radius(bbox: RectRange, level: str) -> int:
    if not isinstance(bbox, RectRange):
        raise ValueError("bboxはRectRangeで指定してください")
    if level not in DILATION_LEVELS:
        raise ValueError(f"膨張段階はいずれかを指定してください: {level}")
    percent = DILATION_PERCENT[level]
    if percent == 0:
        return 0
    short_side = min(bbox.right - bbox.left, bbox.bottom - bbox.top)
    # 整数演算で四捨五入し、浮動小数点の丸め差を避ける
    radius = (short_side * percent + 50) // 100
    return max(1, min(radius, MAX_DILATION_RADIUS))


# {
# 責務: [ _dilate_line: 一次元の前景列を半径分だけ前景側へ広げる ]
# 処理: [ 1: 接頭和で各位置の窓内の前景数を求める, 2: 窓内に前景が1つでもあれば前景とする ]
# 引数: [ line: 真偽値の列, radius: 膨張の半径（画素） ]
# 戻り値: [ list[bool]: 膨張後の列 ]
# 補足: [ 窓の幅に依らず一定時間で判定するため、大きな半径でも計算量が増えすぎない ]
# }
def _dilate_line(line: Sequence[bool], radius: int) -> list[bool]:
    count = len(line)
    prefix = [0] * (count + 1)
    for index, value in enumerate(line):
        prefix[index + 1] = prefix[index] + (1 if value else 0)
    result: list[bool] = []
    for index in range(count):
        low = max(0, index - radius)
        high = min(count, index + radius + 1)
        result.append(prefix[high] - prefix[low] > 0)
    return result


# {
# 責務: [ dilate_mask: 二値マスクを正方形の構造要素で半径分だけ膨張させる ]
# 処理: [ 1: 型と半径の値域を確認する, 2: 半径が0なら同じマスクを返す, 3: 各行を横方向に膨張させる, 4: 各列を縦方向に膨張させる, 5: 行優先の画素列へ戻す ]
# 引数: [ mask: 膨張させる二値マスク, radius: 膨張の半径（画素、0〜MAX_DILATION_RADIUS）]
# 戻り値: [ MaskSpec: 膨張後のマスク（寸法は元と同じ、画像外へは広がらない） ]
# エラー: [ ValueError: マスクの型が不正、または半径が0〜上限の外、または整数でない場合 ]
# 補足: [ 正方形の構造要素は横・縦の一次元膨張の組で表せるため、画素数に比例した時間で決定的に求める ]
# }
def dilate_mask(mask: MaskSpec, radius: int) -> MaskSpec:
    if not isinstance(mask, MaskSpec):
        raise ValueError("maskはMaskSpecで指定してください")
    _require_int("radius", radius)
    if not 0 <= radius <= MAX_DILATION_RADIUS:
        raise ValueError(f"radiusは0〜{MAX_DILATION_RADIUS}の範囲で指定してください: {radius}")
    if radius == 0:
        return mask
    width = mask.width
    height = mask.height
    # 横方向の膨張を各行に適用する
    horizontal = [
        _dilate_line(mask.bits[row * width : (row + 1) * width], radius) for row in range(height)
    ]
    # 縦方向の膨張を各列に適用する（横と縦の組で正方形の膨張になる）
    columns = [
        _dilate_line([horizontal[row][column] for row in range(height)], radius)
        for column in range(width)
    ]
    bits = tuple(columns[column][row] for row in range(height) for column in range(width))
    return MaskSpec(width=width, height=height, bits=bits)


# {
# 責務: [ exclude_protected_pixels: 消去マスクから保護マスクの画素を取り除く ]
# 処理: [ 1: 両方の型と寸法の一致を確認する, 2: 消去側が真で保護側が偽の画素だけを残す ]
# 引数: [ mask: 消去マスク, protected: 保護する画素のマスク ]
# 戻り値: [ MaskSpec: 保護画素を除いた消去マスク ]
# エラー: [ ValueError: 型が不正、または寸法が一致しない場合 ]
# 補足: [ 膨張させたマスクが保護対象に重なっても、その画素は消去しない。保護側の矩形判定（plan_matches）とは別の画素単位の規則 ]
# }
def exclude_protected_pixels(mask: MaskSpec, protected: MaskSpec) -> MaskSpec:
    if not isinstance(mask, MaskSpec) or not isinstance(protected, MaskSpec):
        raise ValueError("maskとprotectedはMaskSpecで指定してください")
    if (mask.width, mask.height) != (protected.width, protected.height):
        raise ValueError("保護マスクの寸法は消去マスクと一致させてください")
    # 寸法一致を確認済みなので、長さの違いは strict=True で検出する
    bits = tuple(erase and not keep for erase, keep in zip(mask.bits, protected.bits, strict=True))
    return MaskSpec(width=mask.width, height=mask.height, bits=bits)
