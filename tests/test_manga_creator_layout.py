from __future__ import annotations

import unittest

from comfyui_support_tools.shared.manga_creator.page_model import (
    READING_DIRECTION_LTR,
    READING_DIRECTION_RTL,
    DialogueLine,
    PageLayout,
    PanelRect,
)
from comfyui_support_tools.shared.manga_creator.reading_order import (
    order_dialogue_lines,
    reading_order,
)


# {
#   責務: [_grid_layout: 2x2の4コマ割りを作る（左上・右上・左下・右下の順で定義）]
#   処理: [1: 4コマを定義したPageLayoutを作る]
#   引数: [reading_direction: ページの読み方向]
#   戻り値: [4コマのPageLayout]
# }
def _grid_layout(reading_direction: str) -> PageLayout:
    return PageLayout(
        page_id="page-1",
        reading_direction=reading_direction,
        panels=(
            PanelRect("tl", 0.0, 0.0, 0.5, 0.5),
            PanelRect("tr", 0.5, 0.0, 0.5, 0.5),
            PanelRect("bl", 0.0, 0.5, 0.5, 0.5),
            PanelRect("br", 0.5, 0.5, 0.5, 0.5),
        ),
    )


# {
#   責務: [PageLayoutValidationTests: コマ矩形とページ割りの値検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PageLayoutValidationTests(unittest.TestCase):
    # {
    #   責務: [test_valid_layout_keeps_panels_as_tuple: 正しいページ割りが tuple に正規化されることを確認する]
    #   処理: [
    #     1: list で渡したコマ列でページ割りを作る
    #     2: panelsがtupleになることを確認する
    #     3: 不変の値として比較できることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_layout_keeps_panels_as_tuple(self) -> None:
        layout = PageLayout(
            page_id="p",
            reading_direction=READING_DIRECTION_LTR,
            panels=[PanelRect("a", 0.0, 0.0, 1.0, 1.0)],
        )
        self.assertIsInstance(layout.panels, tuple)
        self.assertEqual(layout.panels[0].right, 1.0)
        self.assertEqual(layout.panels[0].bottom, 1.0)

    # {
    #   責務: [test_rejects_out_of_page_panel: ページ外にはみ出すコマを拒否することを確認する]
    #   処理: [
    #     1: 右端が1を超えるコマを作る
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_out_of_page_panel(self) -> None:
        with self.assertRaises(ValueError):
            PanelRect("a", 0.6, 0.0, 0.5, 0.5)

    # {
    #   責務: [test_rejects_non_positive_size_and_bad_numbers: 幅・高さ0以下、NaN、bool座標を拒否することを確認する]
    #   処理: [
    #     1: 幅0のコマを作り拒否されることを確認する
    #     2: NaNの座標を作り拒否されることを確認する
    #     3: bool値の座標を作り拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_positive_size_and_bad_numbers(self) -> None:
        with self.assertRaises(ValueError):
            PanelRect("a", 0.0, 0.0, 0.0, 0.5)
        with self.assertRaises(ValueError):
            PanelRect("a", float("nan"), 0.0, 0.5, 0.5)
        with self.assertRaises(ValueError):
            PanelRect("a", True, 0.0, 0.5, 0.5)

    # {
    #   責務: [test_rejects_overlapping_panels: 面積を持って重なるコマを拒否し、辺が接するだけなら許可することを確認する]
    #   処理: [
    #     1: 内側で重なる2コマのページ割りを作り、拒否されることを確認する
    #     2: 辺だけが接する2コマのページ割りは作れることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_overlapping_panels(self) -> None:
        with self.assertRaises(ValueError):
            PageLayout(
                page_id="p",
                reading_direction=READING_DIRECTION_RTL,
                panels=(
                    PanelRect("a", 0.0, 0.0, 0.6, 1.0),
                    PanelRect("b", 0.5, 0.0, 0.5, 1.0),
                ),
            )
        touching = PageLayout(
            page_id="p",
            reading_direction=READING_DIRECTION_RTL,
            panels=(
                PanelRect("a", 0.0, 0.0, 0.5, 1.0),
                PanelRect("b", 0.5, 0.0, 0.5, 1.0),
            ),
        )
        self.assertEqual(len(touching.panels), 2)

    # {
    #   責務: [test_rejects_duplicate_ids_empty_and_unknown_direction: ID重複・コマ0件・未知の読み方向を拒否することを確認する]
    #   処理: [
    #     1: 同じpanel_idを2回使うと拒否されることを確認する
    #     2: コマ0件だと拒否されることを確認する
    #     3: 未知の読み方向だと拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_duplicate_ids_empty_and_unknown_direction(self) -> None:
        with self.assertRaises(ValueError):
            PageLayout(
                page_id="p",
                reading_direction=READING_DIRECTION_LTR,
                panels=(
                    PanelRect("a", 0.0, 0.0, 0.5, 1.0),
                    PanelRect("a", 0.5, 0.0, 0.5, 1.0),
                ),
            )
        with self.assertRaises(ValueError):
            PageLayout(page_id="p", reading_direction=READING_DIRECTION_LTR, panels=())
        with self.assertRaises(ValueError):
            PageLayout(
                page_id="p",
                reading_direction="vertical",
                panels=(PanelRect("a", 0.0, 0.0, 1.0, 1.0),),
            )


# {
#   責務: [ReadingOrderTests: コマ順・4コマ順・セリフ順が決定的に並ぶことを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ReadingOrderTests(unittest.TestCase):
    # {
    #   責務: [test_rtl_grid_reads_right_column_first: 右から左の2x2で右の列から読むことを確認する]
    #   処理: [
    #     1: 2x2のページ割りを右から左で作る
    #     2: 読み順が 右上・左上・右下・左下 になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rtl_grid_reads_right_column_first(self) -> None:
        self.assertEqual(
            reading_order(_grid_layout(READING_DIRECTION_RTL)), ("tr", "tl", "br", "bl")
        )

    # {
    #   責務: [test_ltr_grid_reads_left_column_first: 左から右の2x2で左の列から読むことを確認する]
    #   処理: [
    #     1: 2x2のページ割りを左から右で作る
    #     2: 読み順が 左上・右上・左下・右下 になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ltr_grid_reads_left_column_first(self) -> None:
        self.assertEqual(
            reading_order(_grid_layout(READING_DIRECTION_LTR)), ("tl", "tr", "bl", "br")
        )

    # {
    #   責務: [test_tall_panel_is_read_with_its_row: 縦長コマを含む段でも段の中の読み順が保たれることを確認する]
    #   処理: [
    #     1: 右に縦長1コマ、左に上下2コマのページ割りを作る
    #     2: 右から左で読むと縦長コマが最初、その後に左の上・下が続くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tall_panel_is_read_with_its_row(self) -> None:
        layout = PageLayout(
            page_id="p",
            reading_direction=READING_DIRECTION_RTL,
            panels=(
                PanelRect("left-bottom", 0.0, 0.5, 0.5, 0.5),
                PanelRect("right-tall", 0.5, 0.0, 0.5, 1.0),
                PanelRect("left-top", 0.0, 0.0, 0.5, 0.5),
            ),
        )
        self.assertEqual(reading_order(layout), ("right-tall", "left-top", "left-bottom"))

    # {
    #   責務: [test_four_koma_stack_reads_top_to_bottom: 4コマ（横一列の段）が上から下へ読まれることを確認する]
    #   処理: [
    #     1: 同じ幅のコマを縦に4段並べる
    #     2: 読み方向に関係なく上から下の順になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_four_koma_stack_reads_top_to_bottom(self) -> None:
        panels = tuple(PanelRect(f"k{i}", 0.0, i * 0.25, 1.0, 0.25) for i in range(4))
        for direction in (READING_DIRECTION_RTL, READING_DIRECTION_LTR):
            layout = PageLayout(page_id="four", reading_direction=direction, panels=panels)
            self.assertEqual(reading_order(layout), ("k0", "k1", "k2", "k3"))

    # {
    #   責務: [test_dialogue_orders_by_panel_then_sequence: セリフがコマの読み順と発話順で並ぶことを確認する]
    #   処理: [
    #     1: 2x2のRTLページ割りと、順不同のセリフ4件を用意する
    #     2: 読み順でコマ順が決まり、同じコマ内はsequenceで並ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_dialogue_orders_by_panel_then_sequence(self) -> None:
        lines = (
            DialogueLine("l4", "bl", "B", "三", sequence=0),
            DialogueLine("l2", "tl", "A", "二", sequence=1),
            DialogueLine("l1", "tl", "A", "一", sequence=0),
            DialogueLine("l3", "tr", "B", "四", balloon_type="thought"),
        )
        ordered = order_dialogue_lines(_grid_layout(READING_DIRECTION_RTL), lines)
        self.assertEqual([line.line_id for line in ordered], ["l3", "l1", "l2", "l4"])

    # {
    #   責務: [test_dialogue_rejects_unknown_panel_and_duplicate_id: 存在しないコマ参照とセリフID重複を拒否することを確認する]
    #   処理: [
    #     1: ページ割りに無いpanel_idを参照するセリフで拒否されることを確認する
    #     2: 同じline_idのセリフで拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_dialogue_rejects_unknown_panel_and_duplicate_id(self) -> None:
        layout = _grid_layout(READING_DIRECTION_LTR)
        with self.assertRaises(ValueError):
            order_dialogue_lines(layout, (DialogueLine("x", "missing", "A", "やあ"),))
        with self.assertRaises(ValueError):
            order_dialogue_lines(
                layout,
                (DialogueLine("same", "tl", "A", "一"), DialogueLine("same", "tr", "A", "二")),
            )


# {
#   責務: [DialogueLineValidationTests: セリフ値の検証（種別・本文・発話順）を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class DialogueLineValidationTests(unittest.TestCase):
    # {
    #   責務: [test_rejects_bad_balloon_text_and_sequence: 未知のフキダシ種別、空本文、負の発話順を拒否することを確認する]
    #   処理: [
    #     1: 未知のballoon_typeで拒否されることを確認する
    #     2: 空白だけの本文で拒否されることを確認する
    #     3: 負のsequenceで拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_bad_balloon_text_and_sequence(self) -> None:
        with self.assertRaises(ValueError):
            DialogueLine("l", "p", "A", "やあ", balloon_type="comic_sans")
        with self.assertRaises(ValueError):
            DialogueLine("l", "p", "A", "   ")
        with self.assertRaises(ValueError):
            DialogueLine("l", "p", "A", "やあ", sequence=-1)


if __name__ == "__main__":
    unittest.main()
