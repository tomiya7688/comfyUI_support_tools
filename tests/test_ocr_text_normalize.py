"""OCR認識結果の正規化・信頼度フィルタ・結合順序のテスト。"""

from __future__ import annotations

import unittest

from comfyui_support_tools.shared.ocr_text_normalize import (
    OcrTextItem,
    build_ocr_text,
    filter_items_by_confidence,
    group_items_into_lines,
    join_items_text,
    normalize_recognized_text,
    normalize_word,
)


# {
#   責務: [
#     OcrTextNormalizeTest: OCR純粋関数の入出力契約を検証する
#   ]
#   フィールド: []
#   処理: [
#     1: 単語・テキストの正規化を検証する
#     2: 信頼度フィルタの境界値を検証する
#     3: 行の並び順と結合結果を検証する
#     4: 不正な引数の例外を検証する
#   ]
# }
class OcrTextNormalizeTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_normalize_word_applies_nfkc_and_collapses_whitespace: 単語のNFKCと空白統一を検証する
    #   ]
    #   処理: [
    #     1: 全角英数と全角空白を含む単語を正規化する
    #     2: 改行を含む単語が1行に収まることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_normalize_word_applies_nfkc_and_collapses_whitespace(self) -> None:
        self.assertEqual(normalize_word("ＡＢＣ　１２３"), "ABC 123")
        self.assertEqual(normalize_word("  foo\n bar\t"), "foo bar")

    # {
    #   責務: [
    #     test_normalize_word_returns_empty_for_blank_input: 空白だけの単語が空文字になることを検証する
    #   ]
    #   処理: [
    #     1: 空白のみの単語を正規化する
    #     2: 空文字列が返ることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_normalize_word_returns_empty_for_blank_input(self) -> None:
        self.assertEqual(normalize_word(" \t\n　"), "")

    # {
    #   責務: [
    #     test_normalize_recognized_text_unifies_newlines_and_blank_lines: 改行統一と空行圧縮を検証する
    #   ]
    #   処理: [
    #     1: CRLFとCRを含む複数行を整形する
    #     2: 連続空行の圧縮と先頭末尾の空行除去を確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_normalize_recognized_text_unifies_newlines_and_blank_lines(self) -> None:
        raw = "\r\n\r\nline one  \r\n\r\n\r\nline\ttwo\rline three\n\n"
        self.assertEqual(
            normalize_recognized_text(raw),
            "line one\n\nline two\nline three",
        )

    # {
    #   責務: [
    #     test_normalize_recognized_text_empty_input: 内容のないテキストが空文字になることを検証する
    #   ]
    #   処理: [
    #     1: 空文字列と空白のみの文字列を整形する
    #     2: どちらも空文字列になることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_normalize_recognized_text_empty_input(self) -> None:
        self.assertEqual(normalize_recognized_text(""), "")
        self.assertEqual(normalize_recognized_text(" \n \r\n "), "")

    # {
    #   責務: [
    #     test_filter_keeps_boundary_and_order: 下限ちょうどを残し入力順を保つことを検証する
    #   ]
    #   処理: [
    #     1: 下限ちょうど・上下の信頼度を含む列をフィルタする
    #     2: 残った項目の順序を確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_filter_keeps_boundary_and_order(self) -> None:
        items = (
            OcrTextItem("a", 0.5),
            OcrTextItem("b", 0.49),
            OcrTextItem("c", 0.9),
            OcrTextItem("d", 0.0),
        )
        kept = filter_items_by_confidence(items, 0.5)
        self.assertEqual([item.text for item in kept], ["a", "c"])

    # {
    #   責務: [
    #     test_group_items_into_lines_orders_rows_then_columns: 行の上下順と行内の左右順を検証する
    #   ]
    #   処理: [
    #     1: 入力順を崩した項目を行単位に並べる
    #     2: 許容差以内の上端Y座標が同じ行にまとまることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_group_items_into_lines_orders_rows_then_columns(self) -> None:
        items = (
            OcrTextItem("second-row", 0.9, top=50.0, left=0.0),
            OcrTextItem("right", 0.9, top=10.5, left=100.0),
            OcrTextItem("left", 0.9, top=10.0, left=0.0),
        )
        lines = group_items_into_lines(items, line_tolerance=1.0)
        self.assertEqual(
            [[item.text for item in line] for line in lines],
            [["left", "right"], ["second-row"]],
        )

    # {
    #   責務: [
    #     test_group_items_into_lines_splits_beyond_tolerance: 許容差を超える項目が別行になることを検証する
    #   ]
    #   処理: [
    #     1: 許容差ちょうどと超過の項目を並べる
    #     2: 許容差ちょうどは同じ行、超過は別行になることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_group_items_into_lines_splits_beyond_tolerance(self) -> None:
        items = (
            OcrTextItem("a", 0.9, top=0.0, left=0.0),
            OcrTextItem("b", 0.9, top=2.0, left=0.0),
            OcrTextItem("c", 0.9, top=2.5, left=0.0),
        )
        lines = group_items_into_lines(items, line_tolerance=2.0)
        self.assertEqual(
            [[item.text for item in line] for line in lines],
            [["a", "b"], ["c"]],
        )

    # {
    #   責務: [
    #     test_join_items_text_joins_words_and_lines: 読み順で単語と行が結合されることを検証する
    #   ]
    #   処理: [
    #     1: 空の単語と正規化が必要な単語を含む項目を結合する
    #     2: 空の項目が除かれ、行が改行で結ばれることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_join_items_text_joins_words_and_lines(self) -> None:
        items = (
            OcrTextItem("World", 0.9, top=0.0, left=50.0),
            OcrTextItem("  ", 0.9, top=0.0, left=60.0),
            OcrTextItem("Ｈｅｌｌｏ", 0.9, top=0.0, left=0.0),
            OcrTextItem("Next", 0.9, top=30.0, left=0.0),
        )
        self.assertEqual(join_items_text(items, line_tolerance=1.0), "Hello World\nNext")

    # {
    #   責務: [
    #     test_join_items_text_empty_items: 項目がない場合に空文字列を返すことを検証する
    #   ]
    #   処理: [
    #     1: 空の列を結合する
    #     2: 空文字列が返ることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_join_items_text_empty_items(self) -> None:
        self.assertEqual(join_items_text(()), "")

    # {
    #   責務: [
    #     test_build_ocr_text_filters_then_joins: 信頼度フィルタと結合を一度に行えることを検証する
    #   ]
    #   処理: [
    #     1: 低信頼度の項目を含む認識結果を組み立てる
    #     2: 低信頼度の項目が結果から除かれることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_build_ocr_text_filters_then_joins(self) -> None:
        items = (
            OcrTextItem("keep", 0.95, top=0.0, left=0.0),
            OcrTextItem("noise", 0.1, top=0.0, left=40.0),
            OcrTextItem("line2", 0.7, top=20.0, left=0.0),
        )
        self.assertEqual(build_ocr_text(items, min_confidence=0.5), "keep\nline2")

    # {
    #   責務: [
    #     test_item_rejects_invalid_confidence: 信頼度が範囲外の項目を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 範囲外・非有限・bool の信頼度で項目を作る
    #     2: いずれも ValueError になることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_item_rejects_invalid_confidence(self) -> None:
        for value in (-0.1, 1.1, float("nan"), float("inf"), True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    OcrTextItem("x", value)

    # {
    #   責務: [
    #     test_invalid_thresholds_raise: 不正な下限値と許容差を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 範囲外の min_confidence を渡す
    #     2: 負の line_tolerance を渡す
    #     3: いずれも ValueError になることを確認する
    #   引数: []
    #   戻り値: []
    #   ]
    # }
    def test_invalid_thresholds_raise(self) -> None:
        items = (OcrTextItem("x", 0.9),)
        with self.assertRaises(ValueError):
            filter_items_by_confidence(items, 1.5)
        with self.assertRaises(ValueError):
            join_items_text(items, line_tolerance=-1.0)
        with self.assertRaises(ValueError):
            build_ocr_text(items, min_confidence=float("nan"))


if __name__ == "__main__":
    unittest.main()
