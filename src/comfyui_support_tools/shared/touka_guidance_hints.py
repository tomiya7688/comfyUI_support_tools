from __future__ import annotations

from dataclasses import dataclass

# 点ヒントの種類（表面・隠れた物体・背景・輪郭。色サンプルは後続段階）
POINT_KINDS: tuple[str, ...] = ("surface", "hidden", "background", "edge")
# 線（スクリブル）ヒントの種類（表面・隠れた領域・除外・輪郭）
LINE_KINDS: tuple[str, ...] = ("surface", "hidden", "exclude", "contour")
# 対象カテゴリの許可名（暫定。後続段階で見直す）
CATEGORY_NAMES: tuple[str, ...] = (
    "clothing",
    "hair",
    "face",
    "body",
    "accessory",
    "object",
    "other",
)

# 点ヒントの種類 → 出力チャンネル
_POINT_CHANNEL: dict[str, str] = {
    "surface": "object",
    "hidden": "object",
    "background": "background",
    "edge": "contour",
}
# 線ヒントの種類 → 出力チャンネル
_LINE_CHANNEL: dict[str, str] = {
    "surface": "object",
    "hidden": "object",
    "exclude": "background",
    "contour": "contour",
}


# {
# 責務: [ _require_int: 値がboolでない整数かを検証する ]
# 処理: [ 1: boolを除外する, 2: intでなければ例外にする ]
# 引数: [ name: エラー表示用の名前, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 整数でない場合 ]
# }
def _require_int(name: str, value: object) -> None:
    # bool は int の部分型だが、座標・寸法としては不正なので除外する
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}は整数で指定してください")


# {
# 責務: [ _require_choice: 値が許可された名前の一つかを検証する ]
# 処理: [ 1: 文字列でなければ例外にする, 2: 許可一覧に無ければ例外にする ]
# 引数: [ name: エラー表示用の名前, value: 検証する値, choices: 許可された名前の一覧 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 文字列でない、または許可されていない場合 ]
# }
def _require_choice(name: str, value: object, choices: tuple[str, ...]) -> None:
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"{name}は{', '.join(choices)}のいずれかで指定してください: {value!r}")


# {
# 責務: [ _validate_weight: ヒントの重みが0より大きく1以下の数値かを検証する ]
# 処理: [ 1: boolを除外して数値かを確認する, 2: 0より大きく1以下かを確認する（NaNと無限大も弾く） ]
# 引数: [ weight: 検証する重み ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 数値でない、または範囲外の場合 ]
# }
def _validate_weight(weight: object) -> None:
    if isinstance(weight, bool) or not isinstance(weight, (int, float)):
        raise ValueError("weightは数値で指定してください")
    # NaN は比較が常に偽になるため、この条件で弾かれる
    if not 0 < weight <= 1:
        raise ValueError(f"weightは0より大きく1以下で指定してください: {weight}")


# {
# 責務: [ PointHint: 1画素の座標と種類・重みを保持する不変の点ヒント ]
# フィールド: [ x: 横座標, y: 縦座標, kind: POINT_KINDSのいずれか, weight: 信頼度に相当する重み（0より大きく1以下） ]
# 処理: [ 1: 座標が整数かを検証する, 2: 種類を検証する, 3: 重みを検証する ]
# 補足: [ 座標の画像範囲はbuild_guidance_mapで検証する ]
# }
@dataclass(frozen=True)
class PointHint:
    x: int
    y: int
    kind: str
    weight: float = 1.0

    # {
    # 責務: [ __post_init__: 生成直後の点ヒントの値を検証する ]
    # 処理: [ 1: 座標を検証する, 2: 種類を検証する, 3: 重みを検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 座標・種類・重みが不正な場合 ]
    # }
    def __post_init__(self) -> None:
        _require_int("x", self.x)
        _require_int("y", self.y)
        _require_choice("kind", self.kind, POINT_KINDS)
        _validate_weight(self.weight)


# {
# 責務: [ LineHint: 折れ線（スクリブル）の点列と種類・重みを保持する不変の線ヒント ]
# フィールド: [ points: (x, y) の点列（1点以上）, kind: LINE_KINDSのいずれか, weight: 重み（0より大きく1以下） ]
# 処理: [ 1: 点列をtupleに正規化する, 2: 各点が(x, y)の整数かを検証する, 3: 種類と重みを検証する ]
# 補足: [ 隣り合う点の間は整数の直線（Bresenham）で結ぶ ]
# }
@dataclass(frozen=True)
class LineHint:
    points: tuple[tuple[int, int], ...]
    kind: str
    weight: float = 1.0

    # {
    # 責務: [ __post_init__: 生成直後の線ヒントの点列と値を検証し、不変のtupleにする ]
    # 処理: [ 1: 点列が空でないかを確認する, 2: 各点を(x, y)のtupleにして整数かを確認する, 3: 種類と重みを検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 点列が空、点の形式・座標・種類・重みが不正な場合 ]
    # }
    def __post_init__(self) -> None:
        normalized: list[tuple[int, int]] = []
        for point in self.points:
            if not isinstance(point, (tuple, list)) or len(point) != 2:
                raise ValueError("線の点は(x, y)で指定してください")
            _require_int("x", point[0])
            _require_int("y", point[1])
            normalized.append((point[0], point[1]))
        if not normalized:
            raise ValueError("線ヒントには1点以上必要です")
        object.__setattr__(self, "points", tuple(normalized))
        _require_choice("kind", self.kind, LINE_KINDS)
        _validate_weight(self.weight)


# {
# 責務: [ CategoryHint: 対象カテゴリ名を保持する不変のカテゴリヒント ]
# フィールド: [ name: CATEGORY_NAMESのいずれか ]
# 処理: [ 1: カテゴリ名が許可一覧に含まれるかを検証する ]
# }
@dataclass(frozen=True)
class CategoryHint:
    name: str

    # {
    # 責務: [ __post_init__: 生成直後のカテゴリ名を許可一覧で検証する ]
    # 処理: [ 1: カテゴリ名が許可一覧に含まれるかを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 許可されていないカテゴリ名の場合 ]
    # }
    def __post_init__(self) -> None:
        _require_choice("name", self.name, CATEGORY_NAMES)


# {
# 責務: [ GuidanceHints: 点・線・カテゴリのヒントをまとめた不変の入力契約 ]
# フィールド: [ points: 点ヒントの列, lines: 線ヒントの列, category: 対象カテゴリ（無ければNone） ]
# 処理: [ 1: 各列をtupleに正規化する, 2: 各要素の型を確認する ]
# 補足: [ 全てのヒントが空なら、ガイドは全画素0となり従来の完全自動と同じ扱いになる ]
# }
@dataclass(frozen=True)
class GuidanceHints:
    points: tuple[PointHint, ...] = ()
    lines: tuple[LineHint, ...] = ()
    category: CategoryHint | None = None

    # {
    # 責務: [ __post_init__: ヒント列を不変のtupleにし、要素の型を検証する ]
    # 処理: [ 1: 点ヒント列の要素型を確認してtupleにする, 2: 線ヒント列の要素型を確認してtupleにする, 3: カテゴリの型を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 要素の型が想定と異なる場合 ]
    # }
    def __post_init__(self) -> None:
        points = tuple(self.points)
        lines = tuple(self.lines)
        if not all(isinstance(p, PointHint) for p in points):
            raise ValueError("pointsはPointHintの列で指定してください")
        if not all(isinstance(line, LineHint) for line in lines):
            raise ValueError("linesはLineHintの列で指定してください")
        if self.category is not None and not isinstance(self.category, CategoryHint):
            raise ValueError("categoryはCategoryHintまたはNoneで指定してください")
        object.__setattr__(self, "points", points)
        object.__setattr__(self, "lines", lines)


# {
# 責務: [ GuidanceMap: 画素ごとの重み付きガイド配列を保持する不変の出力契約 ]
# フィールド: [ width: 横幅, height: 縦幅, object_weight: 物体らしさの重み列, background_weight: 背景らしさの重み列, contour_weight: 輪郭らしさの重み列, category: 対象カテゴリ名（無ければNone） ]
# 処理: [ 1: 寸法を検証する, 2: 各重み列の長さが幅×高さと一致するかを検証する, 3: 重み列をtupleにする ]
# 補足: [ 各重み列は行優先で、値は0以上1以下。画素に当たるヒントが無ければ0 ]
# }
@dataclass(frozen=True)
class GuidanceMap:
    width: int
    height: int
    object_weight: tuple[float, ...]
    background_weight: tuple[float, ...]
    contour_weight: tuple[float, ...]
    category: str | None = None

    # {
    # 責務: [ __post_init__: 生成直後のガイド配列の寸法と長さを検証し、重み列をtupleにする ]
    # 処理: [ 1: 幅と高さが1以上の整数かを確認する, 2: 各重み列をtupleにする, 3: 各重み列の長さが幅×高さと一致するかを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 寸法や重み列の長さが不正な場合 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (("width", self.width), ("height", self.height)):
            _require_int(name, value)
            if value < 1:
                raise ValueError(f"{name}は1以上の整数で指定してください")
        size = self.width * self.height
        for name in ("object_weight", "background_weight", "contour_weight"):
            channel = tuple(getattr(self, name))
            if len(channel) != size:
                raise ValueError(f"{name}の長さが幅×高さと一致しません")
            object.__setattr__(self, name, channel)

    # {
    # 責務: [ at: 指定座標の3チャンネルの重みを返す ]
    # 処理: [ 1: 行優先の添字を計算する, 2: 物体・背景・輪郭の重みを順に返す ]
    # 引数: [ x: 横座標, y: 縦座標 ]
    # 戻り値: [ tuple[float, float, float]: (物体, 背景, 輪郭) の重み ]
    # }
    def at(self, x: int, y: int) -> tuple[float, float, float]:
        index = y * self.width + x
        return (
            self.object_weight[index],
            self.background_weight[index],
            self.contour_weight[index],
        )


# {
# 責務: [ _check_in_range: 座標が画像の範囲内かを検証する ]
# 処理: [ 1: 横座標が0以上width未満かを確認する, 2: 縦座標が0以上height未満かを確認する ]
# 引数: [ x: 横座標, y: 縦座標, width: 画像の横幅, height: 画像の縦幅 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 座標が範囲外の場合 ]
# }
def _check_in_range(x: int, y: int, width: int, height: int) -> None:
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError(f"点の座標が範囲外です: ({x}, {y}), 画像サイズ {width}x{height}")


# {
# 責務: [ _bresenham: 2点を結ぶ整数座標の直線上の画素を求める ]
# 処理: [ 1: 差分と進行方向を求める, 2: 誤差項を使って端点まで1画素ずつ進める ]
# 引数: [ x0: 始点の横座標, y0: 始点の縦座標, x1: 終点の横座標, y1: 終点の縦座標 ]
# 戻り値: [ list[tuple[int, int]]: 始点から終点までの画素座標（両端を含む） ]
# }
def _bresenham(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    dx = abs(x1 - x0)
    sx = 1 if x0 < x1 else -1
    dy = -abs(y1 - y0)
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    cells: list[tuple[int, int]] = []
    x, y = x0, y0
    while True:
        cells.append((x, y))
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy
    return cells


# {
# 責務: [ _rasterize: 線ヒントの点列を、隣り合う点を結ぶ画素座標の列にする ]
# 処理: [ 1: 点が1つなら、その点だけを返す, 2: 隣り合う点の組ごとにBresenhamで直線を求めて連結する ]
# 引数: [ points: (x, y) の点列（1点以上） ]
# 戻り値: [ list[tuple[int, int]]: 線が通る画素座標の列（重複を含み得る） ]
# }
def _rasterize(points: tuple[tuple[int, int], ...]) -> list[tuple[int, int]]:
    if len(points) == 1:
        return [points[0]]
    cells: list[tuple[int, int]] = []
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        cells.extend(_bresenham(x0, y0, x1, y1))
    return cells


# {
# 責務: [ _paint: 指定画素の重みを、既存値と比べて大きい方で更新する ]
# 処理: [ 1: 各画素の添字を計算する, 2: 新しい重みが既存値より大きい場合だけ書き込む ]
# 引数: [ channel: 書き込み先の重み列（in-place更新）, width: 画像の横幅, cells: 画素座標の列, weight: 書き込む重み ]
# 戻り値: [ なし ]
# 補足: [ 最大値で合成するため、ヒントの順序に結果が依存しない ]
# }
def _paint(channel: list[float], width: int, cells: list[tuple[int, int]], weight: float) -> None:
    for x, y in cells:
        index = y * width + x
        if weight > channel[index]:
            channel[index] = weight


# {
# 責務: [ build_guidance_map: 点・線・カテゴリのヒントから画素ごとの重み付きガイド配列を作る純粋関数 ]
# 処理: [ 1: 画像寸法を検証する, 2: 全ヒントの座標が範囲内かを検証する, 3: 点ヒントを対応するチャンネルへ描く, 4: 線ヒントをBresenhamで画素化して対応するチャンネルへ描く, 5: 各チャンネルを不変のGuidanceMapにまとめて返す ]
# 引数: [ width: 画像の横幅, height: 画像の縦幅, hints: 点・線・カテゴリのヒント ]
# 戻り値: [ GuidanceMap: 画素ごとの物体・背景・輪郭の重みとカテゴリ ]
# エラー: [ ValueError: 寸法が不正、ヒントの型が不正、または座標が画像範囲外の場合 ]
# 補足: [ 入力が同じなら結果は常に同じ。重みは最大値で合成する。画像I/O・GUI・モデル推論は行わない ]
# }
def build_guidance_map(width: int, height: int, hints: GuidanceHints) -> GuidanceMap:
    _require_int("width", width)
    _require_int("height", height)
    if width < 1 or height < 1:
        raise ValueError("widthとheightは1以上の整数で指定してください")
    if not isinstance(hints, GuidanceHints):
        raise ValueError("hintsはGuidanceHintsで指定してください")

    # 全ヒントの座標を先に検証し、途中で一部だけ描かれた結果を残さない
    for point in hints.points:
        _check_in_range(point.x, point.y, width, height)
    for line in hints.lines:
        for x, y in line.points:
            _check_in_range(x, y, width, height)

    size = width * height
    channels: dict[str, list[float]] = {
        "object": [0.0] * size,
        "background": [0.0] * size,
        "contour": [0.0] * size,
    }
    for point in hints.points:
        _paint(channels[_POINT_CHANNEL[point.kind]], width, [(point.x, point.y)], point.weight)
    for line in hints.lines:
        _paint(channels[_LINE_CHANNEL[line.kind]], width, _rasterize(line.points), line.weight)

    category = hints.category.name if hints.category is not None else None
    return GuidanceMap(
        width=width,
        height=height,
        object_weight=tuple(channels["object"]),
        background_weight=tuple(channels["background"]),
        contour_weight=tuple(channels["contour"]),
        category=category,
    )
