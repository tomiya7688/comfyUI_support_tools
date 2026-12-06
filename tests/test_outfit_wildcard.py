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

    # {
    #   責務: [test_color_and_material_kept_with_garment: 服の種類と同じ行の色・素材を残すことを検証する]
    #   処理: [色と素材を含む行を抽出し、修飾語が残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_color_and_material_kept_with_garment(self):
        tags = ("1girl", "white", "denim", "skirt")
        self.assertEqual(extract_outfit_tags(tags), ("white", "denim", "skirt"))

    # {
    #   責務: [test_color_without_garment_is_dropped: 服の種類が無い行の色を残さないことを検証する]
    #   処理: [色だけの行を抽出し、空になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_color_without_garment_is_dropped(self):
        self.assertEqual(extract_outfit_tags(("1girl", "white")), ())

    # {
    #   責務: [test_identity_color_phrase_is_not_outfit: 人物の特徴に使われる色（目の色など）を服装として残さないことを検証する]
    #   処理: [服の種類と一緒に「blue eyes」を入れ、目の色が残らないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_identity_color_phrase_is_not_outfit(self):
        self.assertEqual(extract_outfit_tags(("blue eyes", "shirt")), ("shirt",))

    # {
    #   責務: [test_build_orders_color_pattern_material_garment: 色・柄・素材・服の種類の順に並べることを検証する]
    #   処理: [服の種類を先頭にした行を渡し、色→素材→種類の順で出力されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_orders_color_pattern_material_garment(self):
        text = "skirt, denim, white\n"
        self.assertEqual(build_outfit_wildcard(text), "white, denim, skirt\n")

    # {
    #   責務: [test_build_dedupes_same_outfit_with_modifiers: 修飾語つきの同じ服装を1つにまとめることを検証する]
    #   処理: [同じ色・種類の組み合わせを順序違いで2行入れ、1行だけ出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_dedupes_same_outfit_with_modifiers(self):
        text = "white, skirt\nskirt, white\n"
        self.assertEqual(build_outfit_wildcard(text), "white, skirt\n")

    # {
    #   責務: [test_scene_and_appearance_color_phrases_are_dropped: 背景や外見の色つき語句を服装として残さないことを検証する]
    #   処理: [服の種類と一緒に background・sky・lips の色つき語句を入れ、残らないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_scene_and_appearance_color_phrases_are_dropped(self):
        tags = ("shirt", "white background", "blue sky", "red lips")
        self.assertEqual(extract_outfit_tags(tags), ("shirt",))

    # {
    #   責務: [test_underscore_modifier_is_normalized: アンダースコア区切りの柄を正規化して残すことを検証する]
    #   処理: [polka_dot を含む行を抽出し、柄が元の表記のまま残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_underscore_modifier_is_normalized(self):
        self.assertEqual(extract_outfit_tags(("skirt", "polka_dot")), ("skirt", "polka_dot"))


if __name__ == "__main__":
    unittest.main()
