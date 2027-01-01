from __future__ import annotations

from fractions import Fraction

from comfyui_support_tools.shared.contracts.body_retouch_region import (
    NormalizedRetouchRegion,
    PixelPoint,
    PixelRect,
    RegionShape,
    RetouchRegionSpec,
)

# 対象の外側へ編集を許す余白の上限（画素）。大きすぎると範囲外の変化を検査できなくなるため上限を設ける。
MAX_EDIT_MARGIN_PX = 256

# 多角形として扱う最小の頂点数。
_MIN_POLYGON_POINTS = 3


# {
#   責務: [RetouchRegionError: 編集範囲の入力が不正で、正規化できないことを表す]
#   フィールド: [なし: 例外メッセージに理由を入れる]
# }
class RetouchRegionError(ValueError):
    pass


# {
#   責務: [normalize_retouch_region: 利用者の編集範囲を画像内に収め、対象範囲と編集許可範囲へ決定的に正規化する]
#   処理: [1: 画像サイズを検査する, 2: 対象キャラクターIDを検査する, 3: 余白の値を検査する, 4: 形状に応じて矩形または多角形を正規化する, 5: 対象の外接矩形を求める, 6: 余白を広げて編集許可範囲を求める, 7: 正規化結果を返す]
#   引数: [spec: 利用者が指定した編集範囲, image_width: 画像の幅（画素）, image_height: 画像の高さ（画素）]
#   戻り値: [NormalizedRetouchRegion: 画像内に収まった対象範囲と編集許可範囲]
#   エラー: [RetouchRegionError: 形状と入力の組み合わせ、画像サイズ、キャラクターID、余白、範囲のいずれかが不正]
#   補足: [編集許可範囲は対象の外接矩形を広げたものとし、多角形の外側の形は厳密に表さない]
# }
def normalize_retouch_region(
    spec: RetouchRegionSpec, image_width: int, image_height: int
) -> NormalizedRetouchRegion:
    # 画像サイズが正の整数か確認する
    _require_image_size(image_width, image_height)
    # 対象キャラクターIDの前後空白を除き、空でないことを確認する
    character_id = spec.character_id.strip() if isinstance(spec.character_id, str) else ""
    if not character_id:
        raise RetouchRegionError("対象キャラクターを選択してください")
    # 余白が0以上の整数で、上限以内か確認する
    margin = _require_margin(spec.edit_margin_px)

    # 形状に応じて、対象範囲の頂点または矩形を正規化する
    if spec.shape == RegionShape.RECTANGLE:
        if spec.rect is None or spec.polygon:
            raise RetouchRegionError("矩形の範囲には矩形だけを指定してください")
        target_rect = normalize_rect(spec.rect, image_width, image_height)
        target_points: tuple[PixelPoint, ...] = ()
    elif spec.shape == RegionShape.POLYGON:
        if spec.rect is not None or not spec.polygon:
            raise RetouchRegionError("多角形の範囲には頂点列だけを指定してください")
        target_points = normalize_polygon(spec.polygon, image_width, image_height)
        # 多角形の外接矩形を対象範囲として扱う
        target_rect = _bounding_rect(target_points)
    else:
        raise RetouchRegionError("未対応の範囲の形状です")

    # 対象範囲を余白分だけ広げ、画像内に収めて編集許可範囲とする
    edit_allowed_rect = expand_rect(target_rect, margin, image_width, image_height)

    return NormalizedRetouchRegion(
        mode=spec.mode,
        character_id=character_id,
        target_rect=target_rect,
        target_points=target_points,
        edit_allowed_rect=edit_allowed_rect,
    )


# {
#   責務: [normalize_rect: 矩形の座標の大小を整え、画像内に収まるよう切り詰める]
#   処理: [1: 左右と上下の座標の大小を揃える, 2: 画像の範囲へ切り詰める, 3: 面積が0の矩形を拒否する]
#   引数: [rect: 指定された矩形, image_width: 画像の幅（画素）, image_height: 画像の高さ（画素）]
#   戻り値: [PixelRect: 画像内に収まった矩形]
#   エラー: [RetouchRegionError: 切り詰めた結果に面積が残らない場合]
# }
def normalize_rect(rect: PixelRect, image_width: int, image_height: int) -> PixelRect:
    # 座標が整数であることを確認する
    for name, value in (
        ("left", rect.left),
        ("top", rect.top),
        ("right", rect.right),
        ("bottom", rect.bottom),
    ):
        _require_int(name, value)
    # 逆向きに指定された場合に備えて、座標の大小を揃える
    left, right = sorted((rect.left, rect.right))
    top, bottom = sorted((rect.top, rect.bottom))
    # 画像の範囲へ切り詰める
    left = _clamp(left, 0, image_width)
    right = _clamp(right, 0, image_width)
    top = _clamp(top, 0, image_height)
    bottom = _clamp(bottom, 0, image_height)
    # 面積が残らない矩形は範囲として扱えないため拒否する
    if right <= left or bottom <= top:
        raise RetouchRegionError("範囲が画像の外にあるか、面積が0です")
    return PixelRect(left=left, top=top, right=right, bottom=bottom)


# {
#   責務: [normalize_polygon: 多角形を画像と照合して画像内の頂点列に正規化し、重複を除き、面積のある多角形か確認する]
#   処理: [1: 頂点数を確認する, 2: 各頂点の整数性を確認する, 3: 多角形と画像の交差の面積が0でないか確認する, 4: 各頂点を画像内へ切り詰める, 5: 連続する重複頂点と閉じ点の重複を除く, 6: 頂点数を再確認する, 7: 面積が0でないか確認する, 8: 正規化した頂点列を返す]
#   引数: [points: 利用者が指定した頂点列, image_width: 画像の幅（画素）, image_height: 画像の高さ（画素）]
#   戻り値: [tuple[PixelPoint, ...]: 画像内に収まり重複の無い頂点列]
#   エラー: [RetouchRegionError: 頂点が3点未満、画像と重ならない（交差が空）、重複除去後に3点未満、または面積が0の場合]
#   補足: [画像と一部だけ重なる多角形は従来どおり頂点を切り詰める。自己交差の検査は行わない。頂点の順序は入力のまま保つ]
# }
def normalize_polygon(
    points: tuple[PixelPoint, ...], image_width: int, image_height: int
) -> tuple[PixelPoint, ...]:
    # 最低3点が無ければ多角形にならない
    if len(points) < _MIN_POLYGON_POINTS:
        raise RetouchRegionError("多角形の頂点は3点以上必要です")
    for point in points:
        _require_int("x", point.x)
        _require_int("y", point.y)
    # 頂点を個別に切り詰める前に、多角形が画像と重なる面積があるか確認する（重ならない選択で編集領域を作らないため）
    if _image_overlap_doubled_area(points, image_width, image_height) == 0:
        raise RetouchRegionError("多角形が画像の外にあり、画像と重なる部分がありません")
    # 各頂点を画像内へ切り詰める
    clamped: list[PixelPoint] = []
    for point in points:
        clamped.append(
            PixelPoint(x=_clamp(point.x, 0, image_width), y=_clamp(point.y, 0, image_height))
        )
    # 連続する重複頂点を除く
    unique: list[PixelPoint] = []
    for point in clamped:
        if not unique or unique[-1] != point:
            unique.append(point)
    # 閉じ点が先頭と同じ場合は取り除く
    while len(unique) > 1 and unique[-1] == unique[0]:
        unique.pop()
    if len(unique) < _MIN_POLYGON_POINTS:
        raise RetouchRegionError("重複を除くと頂点が3点未満になります")
    # 面積が0の多角形（一直線上の頂点）は範囲として扱えない
    if _doubled_area(unique) == 0:
        raise RetouchRegionError("多角形の面積が0です")
    return tuple(unique)


# {
#   責務: [expand_rect: 矩形を指定の余白分だけ広げ、画像内に収まるよう切り詰める]
#   処理: [1: 余白を各辺へ加える, 2: 画像の範囲へ切り詰める]
#   引数: [rect: 広げる対象の矩形, margin: 各辺へ加える余白（画素）, image_width: 画像の幅（画素）, image_height: 画像の高さ（画素）]
#   戻り値: [PixelRect: 余白を加えて画像内に収めた矩形]
# }
def expand_rect(rect: PixelRect, margin: int, image_width: int, image_height: int) -> PixelRect:
    return PixelRect(
        left=_clamp(rect.left - margin, 0, image_width),
        top=_clamp(rect.top - margin, 0, image_height),
        right=_clamp(rect.right + margin, 0, image_width),
        bottom=_clamp(rect.bottom + margin, 0, image_height),
    )


# {
#   責務: [_bounding_rect: 頂点列の外接矩形を求める]
#   処理: [1: 頂点のx座標の最小と最大を求める, 2: 頂点のy座標の最小と最大を求める, 3: 矩形にまとめる]
#   引数: [points: 頂点列（空でないこと）]
#   戻り値: [PixelRect: 頂点を囲む最小の矩形]
# }
def _bounding_rect(points: tuple[PixelPoint, ...]) -> PixelRect:
    xs = [point.x for point in points]
    ys = [point.y for point in points]
    return PixelRect(left=min(xs), top=min(ys), right=max(xs), bottom=max(ys))


# {
#   責務: [_doubled_area: 多角形の面積の2倍を整数で求める（符号は使わない）]
#   処理: [1: 隣接する頂点の外積を順に足し合わせる, 2: 絶対値を返す]
#   引数: [points: 頂点列（3点以上）]
#   戻り値: [int: 面積の2倍の絶対値]
# }
def _doubled_area(points: list[PixelPoint]) -> int:
    total = 0
    count = len(points)
    for index in range(count):
        current = points[index]
        following = points[(index + 1) % count]
        total += current.x * following.y - following.x * current.y
    return abs(total)


# {
#   責務: [_image_overlap_doubled_area: 多角形と画像の矩形の交差の面積の2倍を、有理数で正確に求める]
#   処理: [1: 頂点を有理数に変換する, 2: 画像の4辺を順に半平面として多角形を切り取る, 3: 切り取った多角形の面積の2倍を求める]
#   引数: [points: 多角形の頂点列（整数の座標）, image_width: 画像の幅（画素）, image_height: 画像の高さ（画素）]
#   戻り値: [Fraction: 交差の面積の2倍の絶対値（交差が無ければ0）]
# }
def _image_overlap_doubled_area(
    points: tuple[PixelPoint, ...], image_width: int, image_height: int
) -> Fraction:
    # 画像の内側は a*x + b*y + c >= 0 で表す（x>=0, x<=幅, y>=0, y<=高さ）
    half_planes = (
        (1, 0, 0),
        (-1, 0, image_width),
        (0, 1, 0),
        (0, -1, image_height),
    )
    polygon = [(Fraction(point.x), Fraction(point.y)) for point in points]
    for a, b, c in half_planes:
        if not polygon:
            break
        polygon = _clip_half_plane(polygon, a, b, c)
    if len(polygon) < _MIN_POLYGON_POINTS:
        return Fraction(0)
    total = Fraction(0)
    count = len(polygon)
    for index in range(count):
        cx, cy = polygon[index]
        nx, ny = polygon[(index + 1) % count]
        total += cx * ny - nx * cy
    return abs(total)


# {
#   責務: [_clip_half_plane: 多角形を半平面 a*x + b*y + c >= 0 で切り取る（Sutherland-Hodgman法の1段）]
#   処理: [1: 各辺について内側の頂点を残す, 2: 内側と外側をまたぐ辺では境界との交点を加える]
#   引数: [polygon: 頂点列（有理数）, a: x の係数, b: y の係数, c: 定数項]
#   戻り値: [list[tuple[Fraction, Fraction]]: 半平面の内側へ切り取った頂点列]
# }
def _clip_half_plane(
    polygon: list[tuple[Fraction, Fraction]], a: int, b: int, c: int
) -> list[tuple[Fraction, Fraction]]:
    result: list[tuple[Fraction, Fraction]] = []
    count = len(polygon)
    for index in range(count):
        current = polygon[index]
        previous = polygon[index - 1]
        current_value = a * current[0] + b * current[1] + c
        previous_value = a * previous[0] + b * previous[1] + c
        current_inside = current_value >= 0
        previous_inside = previous_value >= 0
        if current_inside != previous_inside:
            # 境界との交点（符号が異なるため分母は0にならない）
            t = previous_value / (previous_value - current_value)
            result.append(
                (
                    previous[0] + (current[0] - previous[0]) * t,
                    previous[1] + (current[1] - previous[1]) * t,
                )
            )
        if current_inside:
            result.append(current)
    return result


# {
#   責務: [_clamp: 値を下限と上限の範囲に収める]
#   処理: [1: 下限より小さければ下限にする, 2: 上限より大きければ上限にする]
#   引数: [value: 対象の値, low: 下限, high: 上限]
#   戻り値: [int: 範囲内の値]
# }
def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(value, high))


# {
#   責務: [_require_int: 値が整数（bool除く）であることを確認する]
#   処理: [1: 整数型か確認する, 2: boolを除外する]
#   引数: [name: 項目名, value: 確認する値]
#   戻り値: [None: 確認のみで値を返さない]
#   エラー: [RetouchRegionError: 整数でない場合]
# }
def _require_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RetouchRegionError(f"{name} は整数で指定してください")


# {
#   責務: [_require_image_size: 画像の幅と高さが正の整数であることを確認する]
#   処理: [1: 幅を確認する, 2: 高さを確認する, 3: 0以下を拒否する]
#   引数: [image_width: 画像の幅, image_height: 画像の高さ]
#   戻り値: [None: 確認のみで値を返さない]
#   エラー: [RetouchRegionError: 整数でない、または0以下の場合]
# }
def _require_image_size(image_width: int, image_height: int) -> None:
    _require_int("image_width", image_width)
    _require_int("image_height", image_height)
    if image_width <= 0 or image_height <= 0:
        raise RetouchRegionError("画像の幅と高さは1以上で指定してください")


# {
#   責務: [_require_margin: 余白が0以上かつ上限以内の整数であることを確認する]
#   処理: [1: 整数か確認する, 2: 負数を拒否する, 3: 上限を超えたものを拒否する]
#   引数: [margin: 余白（画素）]
#   戻り値: [int: 確認済みの余白]
#   エラー: [RetouchRegionError: 整数でない、負数、または上限超過の場合]
# }
def _require_margin(margin: int) -> int:
    _require_int("edit_margin_px", margin)
    if margin < 0 or margin > MAX_EDIT_MARGIN_PX:
        raise RetouchRegionError(f"余白は0から{MAX_EDIT_MARGIN_PX}画素の範囲で指定してください")
    return margin
