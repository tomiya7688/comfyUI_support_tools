from __future__ import annotations

import unittest
from pathlib import Path

from scripts.backend.outfit_agreement import agree_outfit_line, agreed_garments, canonical_garment
from scripts.backend.outfit_frame_tags import make_frame_tag_image


# {
#   責務: [OutfitAgreementTests: 2つの判定器が一致した服だけを残す処理を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitAgreementTests(unittest.TestCase):
    # {
    #   責務: [test_canonical_maps_wd_synonyms: WDの語（jeans・sneakers）を判定結果の語へ寄せることを検証する]
    #   処理: [jeans→pants、long_hair→long hair（服ではない）、sneakers→shoes を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_canonical_maps_wd_synonyms(self):
        self.assertEqual(canonical_garment("jeans"), "pants")
        self.assertEqual(canonical_garment("sneakers"), "shoes")
        self.assertEqual(canonical_garment("long_hair"), "long hair")

    # {
    #   責務: [test_agreed_garments_only_garments: WDのタグから服の語だけが集まることを検証する]
    #   処理: [服・識別・文脈のタグを混ぜ、服の語だけの集合になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_agreed_garments_only_garments(self):
        self.assertEqual(
            agreed_garments(["long_hair", "jeans", "standing", "shirt"]),
            frozenset({"pants", "shirt"}),
        )

    # {
    #   責務: [test_agree_drops_garment_wd_does_not_see: 領域判定だけが見た服（WDに無い服）を捨てることを検証する]
    #   処理: [WDが上の服だけを見ている時、下の服は捨てられ、上の服と色だけが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_agree_drops_garment_wd_does_not_see(self):
        self.assertEqual(
            agree_outfit_line("white, shirt, blue, skirt", ["shirt", "long_hair"]),
            "white, shirt, blue",
        )

    # {
    #   責務: [test_agree_drops_modifiers_without_garment: 一致する服が無い時、色だけの行を出さないことを検証する]
    #   処理: [WDが服を1つも見ていない時、空文字になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_agree_drops_modifiers_without_garment(self):
        self.assertEqual(agree_outfit_line("white, shirt", ["long_hair", "standing"]), "")

    # {
    #   責務: [test_agree_accepts_synonym_from_wd: WDの同義語（jeans）で判定結果の服（pants）が一致することを検証する]
    #   処理: [WDがjeansだけを見ている時、pantsの行が残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_agree_accepts_synonym_from_wd(self):
        self.assertEqual(agree_outfit_line("black, pants", ["jeans"]), "black, pants")

    # {
    #   責務: [test_frame_tag_image_applies_agreement: フレームのタグ付けで、WDが見ていない服が出ないことを検証する]
    #   処理: [偽のWDと偽の領域判定で、WDが見ていない服を含むフレームを処理し、識別タグと一致した服だけになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_frame_tag_image_applies_agreement(self):
        # {
        #   責務: [fake_identity: 偽のWDの全体タグを返す]
        #   処理: [識別タグと上の服だけを返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [list[str]: タグ]
        # }
        def fake_identity(path: Path) -> list[str]:
            return ["long_hair", "shirt"]

        # {
        #   責務: [fake_outfit: 偽の領域判定の服装タグ行を返す]
        #   処理: [上の服と下の服を返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [str: タグ行]
        # }
        def fake_outfit(path: Path) -> str:
            return "white, shirt, skirt"

        tag_image = make_frame_tag_image(fake_identity, fake_outfit)
        self.assertEqual(tag_image(Path("a.png")), "long hair, white, shirt")


if __name__ == "__main__":
    unittest.main()
