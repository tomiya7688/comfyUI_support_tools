from __future__ import annotations

from collections import deque
from dataclasses import dataclass

# 4近傍の差分（背景の穴の連結判定に使う）
_NEIGHBORS_4: tuple[tuple[int, int], ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))
# 8近傍の差分（前景の外周の連結判定に使う。前景8連結・背景4連結の組で穴を扱う）
_NEIGHBORS_8: tuple[tuple[int, int], ...] = _NEIGHBORS_4 + (
    (1, 1),
    (1, -1),
    (-1, 1),
    (-1, -1),
)


# {
# 責務: [ _validate_dimension: 幅または高さがboolでない1以上の整数かを検証する ]
# 処理: [ 1: boolまたは非整数を除外する, 2: 1未満を除外する ]
# 引数: [ name: エラーメッセージに出す名前, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型または範囲が不正な場合 ]
# }
def _validate_dimension(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name}は1以上の整数で指定してください")


# {
# 責務: [ MaskGrid: 領域の有無を真偽で保持する不変のマスクグリッド ]
# フィールド: [ width: 横幅, height: 縦幅, cells: 行優先の真偽値列（長さは width × height、Trueが前景） ]
# 処理: [ 1: 幅と高さを検証する, 2: セル数が幅×高さと一致するかを検証する, 3: 各セルがboolかを検証する ]
# 補足: [ 座標は(x, y)で、xは列、yは行。行優先のインデックスは y × width + x ]
# }
@dataclass(frozen=True)
class MaskGrid:
    width: int
    height: int
    cells: tuple[bool, ...]

    # {
    # 責務: [ __post_init__: 生成直後のマスクの整合性を検証し、セル列を不変のtupleにする ]
    # 処理: [ 1: セル列をtupleへ変換する, 2: 幅と高さを確認する, 3: セル数を確認する, 4: 各セルのbool型を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 寸法・セル数・セルの型が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "cells", tuple(self.cells))
        _validate_dimension("width", self.width)
        _validate_dimension("height", self.height)
        if len(self.cells) != self.width * self.height:
            raise ValueError("セル数が幅×高さと一致しません")
        for value in self.cells:
            if not isinstance(value, bool):
                raise ValueError("セルはbool（真偽値）で指定してください")

    # {
    # 責務: [ is_set: 指定座標が前景（True）かを返す ]
    # 処理: [ 1: 座標が範囲外なら偽を返す, 2: 範囲内なら行優先インデックスでセルを読む ]
    # 引数: [ x: 列の座標, y: 行の座標 ]
    # 戻り値: [ bool: 前景ならTrue。範囲外はFalse ]
    # }
    def is_set(self, x: int, y: int) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        return self.cells[y * self.width + x]


# {
# 責務: [ HoleRegion: 前景に囲まれた欠けた領域（穴）の座標を保持する不変のデータ ]
# フィールド: [ cells: 穴に含まれる(x, y)座標の列（走査順＝行優先で整列済み） ]
# 補足: [ 穴は画像の境界に接しない背景の連結成分である ]
# }
@dataclass(frozen=True)
class HoleRegion:
    cells: tuple[tuple[int, int], ...]


# {
# 責務: [ ReconstructionCandidate: 欠けた形状の補完候補を表す不変のデータ ]
# フィールド: [ mask: 穴を埋めた後のマスク, holes: 検出した穴の一覧（走査順）, closed_outline: 外周が閉曲線かどうか ]
# 補足: [ 疑似着色の対象を決めるための候補であり、画像そのものは扱わない ]
# }
@dataclass(frozen=True)
class ReconstructionCandidate:
    mask: MaskGrid
    holes: tuple[HoleRegion, ...]
    closed_outline: bool


# {
# 責務: [ _connected_components: 指定値のセルを近傍定義に従って連結成分に分ける ]
# 処理: [ 1: 走査順に未訪問の指定値セルを探す, 2: 幅優先探索で同じ連結成分を集める, 3: 成分内を走査順に整列する ]
# 引数: [ mask: 対象のマスク, value: 対象とするセルの値, neighbors: 近傍の差分の列 ]
# 戻り値: [ tuple[tuple[tuple[int, int], ...], ...]: 成分ごとの(x, y)座標の列。成分は最初のセルの走査順に並ぶ ]
# }
def _connected_components(
    mask: MaskGrid,
    value: bool,
    neighbors: tuple[tuple[int, int], ...],
) -> tuple[tuple[tuple[int, int], ...], ...]:
    visited = [False] * len(mask.cells)
    components: list[tuple[tuple[int, int], ...]] = []
    for start_y in range(mask.height):
        for start_x in range(mask.width):
            start_index = start_y * mask.width + start_x
            # 既に訪問済み、または対象の値でないセルは成分の起点にしない
            if visited[start_index] or mask.cells[start_index] != value:
                continue
            visited[start_index] = True
            queue: deque[tuple[int, int]] = deque([(start_x, start_y)])
            members: list[tuple[int, int]] = []
            while queue:
                x, y = queue.popleft()
                members.append((x, y))
                for dx, dy in neighbors:
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < mask.width and 0 <= ny < mask.height):
                        continue
                    neighbor_index = ny * mask.width + nx
                    if not visited[neighbor_index] and mask.cells[neighbor_index] == value:
                        visited[neighbor_index] = True
                        queue.append((nx, ny))
            # 成分内の座標を走査順（行優先）に整列し、結果を決定的にする
            members.sort(key=lambda point: (point[1], point[0]))
            components.append(tuple(members))
    return tuple(components)


# {
# 責務: [ _touches_border: 座標の列に画像の外周に接する座標が含まれるかを判定する ]
# 処理: [ 1: 各座標がx=0、x=幅-1、y=0、y=高さ-1のいずれかかを確認する ]
# 引数: [ mask: 対象のマスク（寸法の参照用）, cells: 判定する(x, y)座標の列 ]
# 戻り値: [ bool: 外周に接する座標が1つでもあればTrue ]
# }
def _touches_border(mask: MaskGrid, cells: tuple[tuple[int, int], ...]) -> bool:
    return any(x == 0 or y == 0 or x == mask.width - 1 or y == mask.height - 1 for x, y in cells)


# {
# 責務: [ find_holes: 前景に囲まれた欠けた領域（画像の境界に接しない背景の連結成分）を検出する ]
# 処理: [ 1: 背景を4連結で成分に分ける, 2: 外周に接する成分を除外する, 3: 残りを穴として走査順に返す ]
# 引数: [ mask: 対象のマスク ]
# 戻り値: [ tuple[HoleRegion, ...]: 検出した穴の一覧。空マスクや全前景では空タプル ]
# }
def find_holes(mask: MaskGrid) -> tuple[HoleRegion, ...]:
    background = _connected_components(mask, False, _NEIGHBORS_4)
    return tuple(
        HoleRegion(cells=component)
        for component in background
        if not _touches_border(mask, component)
    )


# {
# 責務: [ is_closed_outline: 前景の外周が画像内で閉じた1つの曲線を成しているかを判定する ]
# 処理: [ 1: 前景を8連結で成分に分ける, 2: 成分がちょうど1つかを確認する, 3: 前景が外周に接していないかを確認する ]
# 引数: [ mask: 対象のマスク ]
# 戻り値: [ bool: 前景が空でなく、1連結で外周に接しない場合はTrue ]
# 補足: [ 外周に接する前景は画像の端で切れている可能性があるため閉曲線とみなさない ]
# }
def is_closed_outline(mask: MaskGrid) -> bool:
    foreground = _connected_components(mask, True, _NEIGHBORS_8)
    if len(foreground) != 1:
        return False
    return not _touches_border(mask, foreground[0])


# {
# 責務: [ fill_holes: 検出した穴をすべて前景にしたマスクを作る ]
# 処理: [ 1: 元の前景セルをそのまま採用する, 2: 穴に含まれるセルを前景にする, 3: 新しいMaskGridを作る ]
# 引数: [ mask: 対象のマスク ]
# 戻り値: [ MaskGrid: 穴を埋めた新しいマスク。入力は変更しない ]
# }
def fill_holes(mask: MaskGrid) -> MaskGrid:
    filled = list(mask.cells)
    for hole in find_holes(mask):
        for x, y in hole.cells:
            filled[y * mask.width + x] = True
    return MaskGrid(width=mask.width, height=mask.height, cells=tuple(filled))


# {
# 責務: [ build_reconstruction_candidate: マスクから欠けた形状の補完候補を決定的に作る ]
# 処理: [ 1: 穴を検出する, 2: 穴を埋めたマスクを作る, 3: 外周が閉曲線かを判定する, 4: 結果をまとめる ]
# 引数: [ mask: 対象のマスク ]
# 戻り値: [ ReconstructionCandidate: 補完後のマスク、穴の一覧、外周の閉曲線判定を含む候補 ]
# 補足: [ 同じ入力には常に同じ結果を返す。外部状態や乱数は使わない ]
# }
def build_reconstruction_candidate(mask: MaskGrid) -> ReconstructionCandidate:
    holes = find_holes(mask)
    return ReconstructionCandidate(
        mask=fill_holes(mask),
        holes=holes,
        closed_outline=is_closed_outline(mask),
    )
