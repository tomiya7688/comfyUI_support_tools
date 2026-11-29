from __future__ import annotations

import unittest

from scripts.backend.outfit_wildcard import (
    build_outfit_wildcard,
    extract_outfit_tags,
    parse_tag_line,
)


# {
#   責務: [OutfitWildcardTests: タグ付け結果から服装タグだけを取り出す処理を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitWildcardTests(unittest.TestCase):
    # {
    #   責務: [test_parse_tag_line_drops_blank_tags: 空白と空のタグを除いて分けることを検証する]
    #   処理: [余分な空白と空要素を含む行を分け、残ったタグだけになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_tag_line_drops_blank_tags(self):
        self.assertEqual(parse_tag_line(" 1girl , , white shirt ,"), ("1girl", "white shirt"))

    # {
    #   責務: [test_extract_keeps_only_outfit_tags: 服装以外のタグが出力に含まれないことを検証する]
    #   処理: [人物・文脈・服装を混ぜたタグから服装だけが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_extract_keeps_only_outfit_tags(self):
        tags = ("1girl", "long hair", "standing", "white shirt", "blue skirt")
        self.assertEqual(extract_outfit_tags(tags), ("white shirt", "blue skirt"))

    # {
    #   責務: [test_extract_removes_duplicates_within_line: 同じ行の重複した服装タグを1つにすることを検証する]
    #   処理: [同じ服装タグが2つ並ぶ行で、1つだけ残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_extract_removes_duplicates_within_line(self):
        self.assertEqual(extract_outfit_tags(("shirt", "shirt")), ("shirt",))

    # {
    #   責務: [test_build_skips_lines_without_outfit: 服装タグが無い行を出力しないことを検証する]
    #   処理: [服装タグの無い行と有る行を混ぜ、有る行だけが出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_skips_lines_without_outfit(self):
        text = "1girl, long hair\n1girl, shirt, standing\n"
        self.assertEqual(build_outfit_wildcard(text), "shirt\n")

    # {
    #   責務: [test_build_dedupes_same_outfit_in_any_order: 順序が違うだけの同じ服装を1つにすることを検証する]
    #   処理: [同じ服装の組み合わせを順序違いで2行入れ、1行だけ出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_dedupes_same_outfit_in_any_order(self):
        text = "shirt, skirt\nskirt, shirt\n"
        self.assertEqual(build_outfit_wildcard(text), "shirt, skirt\n")

    # {
    #   責務: [test_build_empty_inputs_return_empty: 空の入力や服装が無い入力で空文字を返すことを検証する]
    #   処理: [空文字と服装の無い行を渡し、どちらも空文字になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_empty_inputs_return_empty(self):
        self.assertEqual(build_outfit_wildcard(""), "")
        self.assertEqual(build_outfit_wildcard("1girl, long hair\n"), "")


if __name__ == "__main__":
    unittest.main()
