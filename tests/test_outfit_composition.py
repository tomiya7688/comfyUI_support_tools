from __future__ import annotations

import unittest

from scripts.backend.outfit_composition import (
    build_composed_wildcard,
    compose_person_outfit,
    garment_slot,
    group_frames_by_identity,
)


# {
#   責務: [OutfitCompositionTests: 同じ人物の服装を部位ごとに集めて全身の服装にまとめる処理を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitCompositionTests(unittest.TestCase):
    # {
    #   責務: [test_garment_slot_maps_known_garments: 服の種類が部位へ分けられることを検証する]
    #   処理: [上・下・アウター・靴・語彙に無い服の部位を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_garment_slot_maps_known_garments(self):
        self.assertEqual(garment_slot("shirt"), "top")
        self.assertEqual(garment_slot("skirt"), "bottom")
        self.assertEqual(garment_slot("jacket"), "outer")
        self.assertEqual(garment_slot("boots"), "footwear")
        self.assertEqual(garment_slot("dress"), "other")

    # {
    #   責務: [test_group_by_identity_merges_same_person: identityが一致するフレームを同じ人物にまとめることを検証する]
    #   処理: [同じidentityで服の違う2フレームと、別identityの1フレームを渡し、2人に分かれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_group_by_identity_merges_same_person(self):
        frames = [
            ("long hair", "blue eyes", "shirt"),
            ("long hair", "blue eyes", "skirt"),
            ("short hair", "shirt"),
        ]
        groups = group_frames_by_identity(frames)
        self.assertEqual(len(groups), 2)
        self.assertEqual(len(groups[frozenset({"long hair", "blue eyes"})]), 2)

    # {
    #   責務: [test_compose_combines_top_and_bottom: 同じ人物の上と下を1つの全身の服装にまとめることを検証する]
    #   処理: [上と下が別のフレームに出る人物を渡し、色・柄・素材・種類の順で上下が並ぶことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compose_combines_top_and_bottom(self):
        frames = [
            ("long hair", "shirt", "white"),
            ("long hair", "shirt", "white"),
            ("long hair", "skirt", "blue"),
            ("long hair", "skirt", "blue"),
        ]
        self.assertEqual(
            compose_person_outfit(frames),
            ("white", "blue", "shirt", "skirt"),
        )

    # {
    #   責務: [test_compose_drops_single_frame_garment: 1枚だけに出た服を組み立てに使わないことを検証する]
    #   処理: [1フレームだけに出た服しかない人物を渡し、Noneになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compose_drops_single_frame_garment(self):
        frames = [("long hair", "shirt"), ("long hair", "standing")]
        self.assertIsNone(compose_person_outfit(frames))

    # {
    #   責務: [test_build_composed_keeps_people_separate: 人物ごとに1行の全身の服装が出て、別人の服が混ざらないことを検証する]
    #   処理: [2人分のタグ付け結果を渡し、人物ごとに1行ずつ、服が混ざらないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_composed_keeps_people_separate(self):
        text = (
            "long hair, blue eyes, shirt, white\n"
            "long hair, blue eyes, shirt, white\n"
            "long hair, blue eyes, skirt, blue\n"
            "long hair, blue eyes, skirt, blue\n"
            "short hair, jacket\n"
            "short hair, jacket\n"
        )
        self.assertEqual(
            build_composed_wildcard(text),
            "white, blue, shirt, skirt\njacket\n",
        )

    # {
    #   責務: [test_compound_garment_tags_keep_slot: 「white shirt」のような複合タグも服の部位に分けられることを検証する]
    #   処理: [複合タグだけの人物を渡し、上と下がそれぞれの部位に入って両方残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compound_garment_tags_keep_slot(self):
        frames = [("long hair", "white shirt", "blue skirt")] * 2
        self.assertEqual(compose_person_outfit(frames), ("white shirt", "blue skirt"))
        self.assertEqual(garment_slot("white shirt"), "top")

    # {
    #   責務: [test_equal_count_garment_uses_first_appearance: 同数の服が出た時、先に出た服を選ぶことを検証する]
    #   処理: [shirtとblouseを同数にした人物を渡し、先に出たshirtが選ばれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_equal_count_garment_uses_first_appearance(self):
        frames = [
            ("long hair", "shirt"),
            ("long hair", "blouse"),
            ("long hair", "shirt"),
            ("long hair", "blouse"),
        ]
        self.assertEqual(compose_person_outfit(frames), ("shirt",))

    # {
    #   責務: [test_color_change_does_not_merge_exclusive_colors: 色が途中で変わった時、両方の色を混ぜないことを検証する]
    #   処理: [白いシャツが6フレーム、赤いシャツが2フレームの人物を渡し、多い方の白だけが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_color_change_does_not_merge_exclusive_colors(self):
        frames = [("long hair", "shirt", "white")] * 6 + [("long hair", "shirt", "red")] * 2
        self.assertEqual(compose_person_outfit(frames), ("white", "shirt"))

    # {
    #   責務: [test_shared_modifier_not_replaced_by_runner_up: 複数の服で同じ最頻の修飾語を、次点で置き換えないことを検証する]
    #   処理: [シャツとスカートの両方で白が最頻の人物を渡し、次点の赤が混ざらず白が1つだけ残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_shared_modifier_not_replaced_by_runner_up(self):
        frames = [("long hair", "shirt", "skirt", "white")] * 6 + [
            ("long hair", "shirt", "skirt", "red")
        ] * 2
        self.assertEqual(compose_person_outfit(frames), ("white", "shirt", "skirt"))

    # {
    #   責務: [test_single_frame_still_composes: 1枚だけの人物でも服装が作られることを検証する]
    #   処理: [識別タグと服と色を含む1フレームを渡し、全身の服装が1行で出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_single_frame_still_composes(self):
        self.assertEqual(build_composed_wildcard("long hair, white, skirt\n"), "white, skirt\n")

    # {
    #   責務: [test_empty_or_no_outfit_input_returns_empty: 空の入力や服装タグの無い入力で、エラーにならず空の結果を返すことを検証する]
    #   処理: [空文字・空行だけ・人物と文脈のタグだけの入力を渡し、どれも空の文字列になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_or_no_outfit_input_returns_empty(self):
        self.assertEqual(build_composed_wildcard(""), "")
        self.assertEqual(build_composed_wildcard("\n\n"), "")
        self.assertEqual(build_composed_wildcard("long hair, blue eyes, standing\n"), "")


if __name__ == "__main__":
    unittest.main()
