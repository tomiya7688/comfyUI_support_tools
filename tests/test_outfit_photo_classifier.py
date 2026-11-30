from __future__ import annotations

import unittest
from pathlib import Path

from scripts.backend.outfit_composition import build_composed_wildcard
from scripts.backend.outfit_photo_classifier import (
    GARMENT_LABEL_TAGS,
    make_photo_tag_image,
    photo_tag_line,
    select_tags,
)
from src.comfyui_support_tools.applications.character_registry.api import classify_caption_tag


# {
#   責務: [OutfitPhotoClassifierTests: 実写の服の判定結果をタグ行へ変える処理を検証する]
#   フィールド: [なし: 各testで判定結果を作る]
# }
class OutfitPhotoClassifierTests(unittest.TestCase):
    # {
    #   責務: [test_select_tags_uses_threshold_and_order: 閾値以上のタグを確率の高い順に選ぶことを検証する]
    #   処理: [閾値未満のラベルを混ぜ、残ったタグが確率順になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_select_tags_uses_threshold_and_order(self):
        probs = {"shirt": 0.5, "skirt": 0.4, "boots": 0.1}
        self.assertEqual(select_tags(probs, GARMENT_LABEL_TAGS, 0.3), ["shirt", "skirt"])

    # {
    #   責務: [test_select_tags_merges_labels_to_same_tag: 同じタグへ写像されるラベルは最も高い確率で1つにすることを検証する]
    #   処理: [sneakers と heels（どちらも shoes）を入れ、shoes が1つだけ残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_select_tags_merges_labels_to_same_tag(self):
        probs = {"sneakers": 0.4, "heels": 0.35}
        self.assertEqual(select_tags(probs, GARMENT_LABEL_TAGS, 0.3), ["shoes"])

    # {
    #   責務: [test_mapped_garment_tags_are_outfit: 判定ラベルから作るタグが服として分類されることを検証する]
    #   処理: [対応表の全タグを分類表に通し、outfitになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_mapped_garment_tags_are_outfit(self):
        for tag in set(GARMENT_LABEL_TAGS.values()):
            with self.subTest(tag=tag):
                self.assertEqual(classify_caption_tag(tag), "outfit")

    # {
    #   責務: [test_photo_line_puts_color_before_garment: タグ行が色→服の順になることを検証する]
    #   処理: [白と赤の確率、服の確率を渡し、閾値以上の色と服だけが並ぶことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_photo_line_puts_color_before_garment(self):
        line = photo_tag_line({"skirt": 0.7, "shirt": 0.5}, {"white": 0.6, "red": 0.1}, 0.3)
        self.assertEqual(line, "white, skirt, shirt")

    # {
    #   責務: [test_photo_line_empty_without_garment: 服が閾値未満の画像で空行になることを検証する]
    #   処理: [服の確率がすべて閾値未満の入力を渡し、空文字になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_photo_line_empty_without_garment(self):
        self.assertEqual(photo_tag_line({"shirt": 0.1}, {"white": 0.9}, 0.3), "")

    # {
    #   責務: [test_photo_tags_compose_to_full_outfit: 実写の判定結果を全身の服装にまとめられることを検証する]
    #   処理: [上と下が別の画像に出る判定結果を偽物で渡し、組み立て結果に上と下が両方入ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_photo_tags_compose_to_full_outfit(self):
        results = {
            "a.png": ({"shirt": 0.8}, {"white": 0.7}),
            "b.png": ({"shirt": 0.8}, {"white": 0.7}),
            "c.png": ({"skirt": 0.8}, {"blue": 0.6}),
            "d.png": ({"skirt": 0.8}, {"blue": 0.6}),
        }

        # {
        #   責務: [fake_score: 画像名に対応する偽の判定結果を返す]
        #   処理: [画像名で結果を引いて返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [tuple[dict[str, float], dict[str, float]]: 服と色の確率]
        # }
        def fake_score(path: Path):
            return results[path.name]

        tag_image = make_photo_tag_image(fake_score)
        # 人物の識別タグはWDなど別のタグ付けから来るため、テストでは同じ人物として補う
        text = "".join(f"long hair, {tag_image(Path(name))}\n" for name in results)
        # 白いシャツと青いスカートは、それぞれの服と同じ画像で出た色を使う
        self.assertEqual(build_composed_wildcard(text), "white, blue, shirt, skirt\n")


if __name__ == "__main__":
    unittest.main()
