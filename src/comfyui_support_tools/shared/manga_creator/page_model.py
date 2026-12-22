"""Manga Creator の純粋なデータモデル（コマ・ページ割り・セリフ）。

画像生成・GUI・保存を呼ばず、編集可能な中間表現の値だけを検証する。
座標はページの幅と高さを1とする正規化座標（0以上1以下）で表す。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 読み方向。rtl は日本式の右から左、ltr は左から右へ読む。
READING_DIRECTION_RTL = "rtl"
READING_DIRECTION_LTR = "ltr"
READING_DIRECTIONS = frozenset({READING_DIRECTION_RTL, READING_DIRECTION_LTR})

# フキダシの種類。画像生成ではなく文字配置の段階で扱うための分類。
BALLOON_TYPES = frozenset(
    {
        "normal",
        "thought",
        "shout",
        "whisper",
        "narration",
        "caption",
        "off_panel",
        "electronic",
    }
)

# 正規化座標の許容誤差。隣接コマの境界が浮動小数の誤差で重なって判定されないようにする。
COORDINATE_TOLERANCE = 1e-9


# {
#   責務: [数値の型と有限性を確認し、float として返す]
#   処理: [bool・非数値・NaN/無限大を ValueError にする]
#   引数: [value は検証する値、name はエラー文に出す項目名]
#   戻り値: [検証済みの float]
# }
def _require_finite_number(value: object, name: str) -> float:
    # bool は int の一種だが、座標や数値としては誤入力として扱う
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
    return float(value)


# {
#   責務: [空でない文字列であることを確認する]
#   処理: [型が str であり、空白以外の文字を含むか確認する]
#   引数: [value は検証する値、name はエラー文に出す項目名]
#   戻り値: [なし（不正な場合は例外）]
# }
def _require_non_blank_text(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} は空でない文字列で指定してください")


# {
#   責務: [PanelRect: ページ内の1コマの矩形（正規化座標）を表し、範囲を検証する]
#   フィールド: [
#     panel_id: コマの識別子（ページ内で一意）
#     x: 左上の横座標（0以上1未満）
#     y: 左上の縦座標（0以上1未満）
#     width: 横幅（0より大きく、x+width は1以下）
#     height: 縦幅（0より大きく、y+height は1以下）
#   ]
#   処理: [
#     1: panel_idが空でない文字列か検証する
#     2: 各座標が有限の数値か検証する
#     3: 幅・高さが正で、ページ内に収まるか検証する
#   ]
#   補足: [right と bottom は x+width と y+height を返す派生値]
# }
@dataclass(frozen=True)
class PanelRect:
    panel_id: str
    x: float
    y: float
    width: float
    height: float

    # {
    #   責務: [__post_init__: 生成直後にコマの識別子と矩形の範囲を検証する]
    #   処理: [
    #     1: panel_idを検証する
    #     2: x・y・width・heightを有限の数値として検証する
    #     3: width・heightが正であることを確認する
    #     4: 矩形がページ内（0〜1）に収まることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 識別子・数値・範囲のいずれかが不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_non_blank_text(self.panel_id, "panel_id")
        x = _require_finite_number(self.x, "x")
        y = _require_finite_number(self.y, "y")
        width = _require_finite_number(self.width, "width")
        height = _require_finite_number(self.height, "height")
        if width <= 0 or height <= 0:
            raise ValueError(f"コマ {self.panel_id!r} の width と height は正の値にしてください")
        if x < -COORDINATE_TOLERANCE or y < -COORDINATE_TOLERANCE:
            raise ValueError(f"コマ {self.panel_id!r} の x と y は 0 以上にしてください")
        if x + width > 1 + COORDINATE_TOLERANCE or y + height > 1 + COORDINATE_TOLERANCE:
            raise ValueError(f"コマ {self.panel_id!r} がページの外にはみ出しています")

    # {
    #   責務: [right: コマの右端の横座標を返す]
    #   処理: [1: x と width の和を返す]
    #   引数: []
    #   戻り値: [右端の横座標（正規化座標）]
    # }
    @property
    def right(self) -> float:
        return self.x + self.width

    # {
    #   責務: [bottom: コマの下端の縦座標を返す]
    #   処理: [1: y と height の和を返す]
    #   引数: []
    #   戻り値: [下端の縦座標（正規化座標）]
    # }
    @property
    def bottom(self) -> float:
        return self.y + self.height


# {
#   責務: [2つのコマの矩形が面積を持って重なるかを判定する]
#   処理: [横方向と縦方向の両方で許容誤差より大きく重なるかを確認する]
#   引数: [first と second は比較する2つのコマ]
#   戻り値: [重なる場合 True（辺が接するだけなら False）]
# }
def _overlaps_with_area(first: PanelRect, second: PanelRect) -> bool:
    # 横方向・縦方向の両方で正の重なりがある場合だけ、面積を持つ重なりとみなす
    horizontal = (
        first.x < second.right - COORDINATE_TOLERANCE
        and second.x < first.right - COORDINATE_TOLERANCE
    )
    vertical = (
        first.y < second.bottom - COORDINATE_TOLERANCE
        and second.y < first.bottom - COORDINATE_TOLERANCE
    )
    return horizontal and vertical


# {
#   責務: [PageLayout: 1ページ分のコマ割りを表し、読み方向・識別子・重なりを検証する]
#   フィールド: [
#     page_id: ページの識別子
#     reading_direction: 読み方向（rtl / ltr）
#     panels: ページ内のコマ（PanelRectのtuple、1件以上）
#   ]
#   処理: [
#     1: page_idを検証する
#     2: 読み方向が既知の値か検証する
#     3: panelsを tuple に正規化し、1件以上あるか検証する
#     4: コマ識別子が重複していないか検証する
#     5: 面積を持って重なるコマの組がないか検証する
#   ]
#   補足: [コマの配置（順序・サイズ）の決定は持たず、検証と読み順の入力として使う]
# }
@dataclass(frozen=True)
class PageLayout:
    page_id: str
    reading_direction: str
    panels: tuple[PanelRect, ...]

    # {
    #   責務: [__post_init__: ページ割りの整合性（読み方向・コマ数・ID重複・重なり）を検証する]
    #   処理: [
    #     1: page_idと読み方向を検証する
    #     2: panelsをtupleに正規化し、空でないことを確認する
    #     3: 各要素がPanelRectであることを確認する
    #     4: panel_idの重複がないことを確認する
    #     5: 面積を持って重なるコマの組がないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの整合性条件に違反する場合]
    # }
    def __post_init__(self) -> None:
        _require_non_blank_text(self.page_id, "page_id")
        if self.reading_direction not in READING_DIRECTIONS:
            raise ValueError(f"未知の読み方向です: {self.reading_direction!r}")
        # list で渡された場合も tuple に揃え、以後は不変の値として扱う
        object.__setattr__(self, "panels", tuple(self.panels))
        if not self.panels:
            raise ValueError(f"ページ {self.page_id!r} にはコマが1件以上必要です")
        if not all(isinstance(panel, PanelRect) for panel in self.panels):
            raise ValueError("panels は PanelRect のみで指定してください")
        ids = [panel.panel_id for panel in self.panels]
        duplicated = sorted({panel_id for panel_id in ids if ids.count(panel_id) > 1})
        if duplicated:
            raise ValueError(f"コマ識別子が重複しています: {duplicated}")
        # 総当たりで重なりを確認する。1ページのコマ数は少ないため計算量は問題にならない
        for index, first in enumerate(self.panels):
            for second in self.panels[index + 1 :]:
                if _overlaps_with_area(first, second):
                    raise ValueError(
                        f"コマ {first.panel_id!r} と {second.panel_id!r} が重なっています"
                    )


# {
#   責務: [DialogueLine: 1つのセリフ（フキダシ）を表し、所属コマ・種類・順序を検証する]
#   フィールド: [
#     line_id: セリフの識別子（プロジェクト内で一意）
#     panel_id: 所属するコマの識別子
#     speaker: 話者の名前（ナレーションなどでは空文字可）
#     text: セリフ本文（空白のみは不可）
#     balloon_type: フキダシの種類（BALLOON_TYPESのいずれか）
#     sequence: 同じコマ内での発話順（0以上の整数）
#   ]
#   処理: [
#     1: line_idとpanel_idを検証する
#     2: textが空でないことを確認する
#     3: balloon_typeが既知の値か確認する
#     4: sequenceが0以上の整数か確認する
#   ]
#   補足: [読み順との突合せは reading_order.order_dialogue_lines で行う]
# }
@dataclass(frozen=True)
class DialogueLine:
    line_id: str
    panel_id: str
    speaker: str
    text: str
    balloon_type: str = "normal"
    sequence: int = 0

    # {
    #   責務: [__post_init__: セリフの識別子・本文・フキダシ種別・発話順を検証する]
    #   処理: [
    #     1: line_idとpanel_idが空でないか検証する
    #     2: speakerが文字列か検証する
    #     3: textが空でない文字列か検証する
    #     4: balloon_typeが既知の値か検証する
    #     5: sequenceが0以上の整数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_non_blank_text(self.line_id, "line_id")
        _require_non_blank_text(self.panel_id, "panel_id")
        if not isinstance(self.speaker, str):
            raise ValueError("speaker は文字列で指定してください")
        _require_non_blank_text(self.text, "text")
        if self.balloon_type not in BALLOON_TYPES:
            raise ValueError(f"未知のフキダシ種別です: {self.balloon_type!r}")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int):
            raise ValueError("sequence は整数で指定してください")
        if self.sequence < 0:
            raise ValueError("sequence は 0 以上で指定してください")
