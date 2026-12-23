from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# {
#   責務: [RetouchEditMode: 体型・手の編集の入口を列挙する。構造化モードと範囲選択＋自由指示モードを区別する]
#   フィールド: [STRUCTURED: 部位と操作を選ぶ構造化モード, FREE_INSTRUCTION: 範囲を選び自由文で指示するモード]
# }
class RetouchEditMode(str, Enum):
    STRUCTURED = "structured"
    FREE_INSTRUCTION = "free_instruction"


# {
#   責務: [RegionShape: 利用者が選んだ編集範囲の形状を列挙する]
#   フィールド: [RECTANGLE: 矩形の範囲, POLYGON: 頂点列で囲んだ多角形の範囲]
# }
class RegionShape(str, Enum):
    RECTANGLE = "rectangle"
    POLYGON = "polygon"


# {
#   責務: [PixelPoint: 画像上の1点を画素座標で表す]
#   フィールド: [x: 左端からの位置（画素の境界単位）, y: 上端からの位置（画素の境界単位）]
# }
@dataclass(frozen=True)
class PixelPoint:
    x: int
    y: int


# {
#   責務: [PixelRect: 画像上の矩形を画素座標で表す。右端と下端は範囲に含めない]
#   フィールド: [left: 左端, top: 上端, right: 右端（含まない）, bottom: 下端（含まない）]
# }
@dataclass(frozen=True)
class PixelRect:
    left: int
    top: int
    right: int
    bottom: int


# {
#   責務: [RetouchRegionSpec: 利用者が指定した編集範囲と編集モードを、正規化前の入力として表す]
#   フィールド: [mode: 編集モード, shape: 範囲の形状, character_id: 利用者が選んだ対象キャラクターのID, rect: 矩形範囲（RECTANGLEの時だけ指定）, polygon: 多角形の頂点列（POLYGONの時だけ指定）, edit_margin_px: 対象の外側へ編集を許す余白（画素）]
# }
@dataclass(frozen=True)
class RetouchRegionSpec:
    mode: RetouchEditMode
    shape: RegionShape
    character_id: str
    rect: PixelRect | None = None
    polygon: tuple[PixelPoint, ...] = ()
    edit_margin_px: int = 0


# {
#   責務: [NormalizedRetouchRegion: 画像内に収めて正規化した編集範囲を表す。対象範囲と編集許可範囲を分けて保持する]
#   フィールド: [mode: 編集モード, character_id: 対象キャラクターのID, target_rect: 対象範囲の外接矩形（画像内）, target_points: 正規化済みの多角形頂点列（矩形の時は空）, edit_allowed_rect: 編集を許す範囲（対象範囲を余白分広げ画像内に収めたもの）]
# }
@dataclass(frozen=True)
class NormalizedRetouchRegion:
    mode: RetouchEditMode
    character_id: str
    target_rect: PixelRect
    target_points: tuple[PixelPoint, ...]
    edit_allowed_rect: PixelRect
