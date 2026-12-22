"""Manga Creator の読み順（コマ順・セリフ順）を決める純粋ロジック。

同じ入力には常に同じ結果を返す決定的な並べ替えだけを行い、画像生成や描画を呼ばない。
コマ順は縦方向に重なるコマを1つの段にまとめ、段の上から下へ、段の中は読み方向に並べる。
"""

from __future__ import annotations

from collections.abc import Iterable

from .page_model import (
    COORDINATE_TOLERANCE,
    READING_DIRECTION_LTR,
    READING_DIRECTION_RTL,
    DialogueLine,
    PageLayout,
    PanelRect,
)

# 座標の比較で誤差を吸収する桁数。x・y の並べ替えキーを同じ値とみなすために使う。
_KEY_DECIMALS = 6


# {
#   責務: [_group_into_rows: コマを縦方向に重なる段へまとめ、上から下の順に返す]
#   処理: [
#     1: 上端・左端の順にコマを並べる
#     2: 直前の段の下端より上端が手前にあれば同じ段へ入れる
#     3: 下端を超えるコマは新しい段を作る
#   ]
#   引数: [panels: ページ内のコマ]
#   戻り値: [段のリスト（各段はコマのリスト）]
# }
def _group_into_rows(panels: Iterable[PanelRect]) -> list[list[PanelRect]]:
    ordered = sorted(panels, key=lambda panel: (panel.y, panel.x, panel.panel_id))
    rows: list[list[PanelRect]] = []
    row_bottom = 0.0
    for panel in ordered:
        # 段の下端より上端が手前にあるコマは、同じ段に縦方向で重なっている
        if rows and panel.y < row_bottom - COORDINATE_TOLERANCE:
            rows[-1].append(panel)
            row_bottom = max(row_bottom, panel.bottom)
        else:
            rows.append([panel])
            row_bottom = panel.bottom
    return rows


# {
#   責務: [_row_sort_key: 段の中での読み順のキーを読み方向に応じて作る]
#   処理: [
#     1: 右から左の場合は右端が右にあるコマを先にする
#     2: 左から右の場合は左端が左にあるコマを先にする
#     3: 同じ横位置は上にあるコマを先にし、最後は識別子で決める
#   ]
#   引数: [panel: 並べ替え対象のコマ, reading_direction: 読み方向（rtl / ltr）]
#   戻り値: [sorted に渡す比較キー]
# }
def _row_sort_key(panel: PanelRect, reading_direction: str) -> tuple[float, float, str]:
    # 比較の誤差を吸収するため、横位置と縦位置を同じ桁数で丸めてから比べる
    x = round(panel.x, _KEY_DECIMALS)
    y = round(panel.y, _KEY_DECIMALS)
    if reading_direction == READING_DIRECTION_RTL:
        return (-round(panel.right, _KEY_DECIMALS), y, panel.panel_id)
    if reading_direction == READING_DIRECTION_LTR:
        return (x, y, panel.panel_id)
    # 想定外の方向は PageLayout で弾かれるため、ここには届かない
    raise ValueError(f"未知の読み方向です: {reading_direction!r}")


# {
#   責務: [reading_order: ページ内のコマを読み順に並べたIDの列を返す]
#   処理: [
#     1: コマを縦方向に重なる段へまとめる
#     2: 段の中を読み方向で並べる
#     3: 段の順に連結してIDの列にする
#   ]
#   引数: [layout: 読み順を決めるページ割り]
#   戻り値: [panel_idの tuple（先に読むコマが先頭）]
# }
def reading_order(layout: PageLayout) -> tuple[str, ...]:
    ordered_ids: list[str] = []
    for row in _group_into_rows(layout.panels):
        row_sorted = sorted(row, key=lambda panel: _row_sort_key(panel, layout.reading_direction))
        ordered_ids.extend(panel.panel_id for panel in row_sorted)
    return tuple(ordered_ids)


# {
#   責務: [order_dialogue_lines: セリフをコマの読み順と発話順で並べ直す]
#   処理: [
#     1: セリフのline_idが重複していないか確認する
#     2: 各セリフのpanel_idがページ割りに存在するか確認する
#     3: コマの読み順の位置と発話順（sequence）でセリフを並べる
#   ]
#   引数: [layout: 読み順の基準になるページ割り, lines: 並べ替えるセリフ]
#   戻り値: [読み順に並んだDialogueLineの tuple]
#   エラー: [ValueError: line_idの重複、または存在しないpanel_idを参照する場合]
# }
def order_dialogue_lines(
    layout: PageLayout, lines: Iterable[DialogueLine]
) -> tuple[DialogueLine, ...]:
    line_list = list(lines)
    line_ids = [line.line_id for line in line_list]
    duplicated = sorted({line_id for line_id in line_ids if line_ids.count(line_id) > 1})
    if duplicated:
        raise ValueError(f"セリフ識別子が重複しています: {duplicated}")
    # コマIDから読み順の位置を引けるようにする
    rank = {panel_id: index for index, panel_id in enumerate(reading_order(layout))}
    unknown = sorted({line.panel_id for line in line_list if line.panel_id not in rank})
    if unknown:
        raise ValueError(f"ページ割りに無いコマを参照しています: {unknown}")
    return tuple(
        sorted(
            line_list,
            key=lambda line: (rank[line.panel_id], line.sequence, line.line_id),
        )
    )
