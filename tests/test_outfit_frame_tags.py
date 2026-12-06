from __future__ import annotations

import unittest
from pathlib import Path

from scripts.backend.outfit_composition import build_composed_wildcard
from scripts.backend.outfit_frame_tags import (
    identity_tags,
    join_frame_line,
    make_frame_tag_image,
)


# {
#   責務: [OutfitFrameTagsTests: 識別タグと服装のタグ行を1フレーム分のタグ行にまとめる処理を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitFrameTagsTests(unittest.TestCase):
    # {
    #   責務: [test_identity_tags_keep_only_identity: 識別タグだけを残し、アンダースコアを含む表記も判定することを検証する]
    #   処理: [WD形式（アンダースコア）の識別タグと服・文脈のタグを混ぜ、識別タグだけが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_identity_tags_keep_only_identity(self):
        tags = ["long_hair", "shirt", "standing", "blue_eyes", "long_hair"]
        self.assertEqual(identity_tags(tags), ["long_hair", "blue_eyes"])

    # {
    #   責務: [test_join_puts_identity_first: 識別タグを先頭にし、服装のタグ行を後ろにつなぐことを検証する]
    #   処理: [識別タグと服装のタグ行を渡し、順序と空の部分の扱いを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_join_puts_identity_first(self):
        self.assertEqual(join_frame_line(["long_hair"], "white, skirt"), "long hair, white, skirt")
        self.assertEqual(join_frame_line(["long_hair"], ""), "long hair")

    # {
    #   責務: [test_frame_tags_compose_to_outfit: 識別タグと服装を合わせたフレームが、人物ごとの全身の服装にまとまることを検証する]
    #   処理: [同じ人物の上と下が別フレームに出る判定を偽物で渡し、識別タグ付きの行から全身の服装が出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_frame_tags_compose_to_outfit(self):
        identity = {"a.png": ["long_hair"], "b.png": ["long_hair"]}
        outfit = {"a.png": "white, shirt", "b.png": "white, shirt"}

        # {
        #   責務: [fake_identity: 画像名に対応する偽の識別タグを返す]
        #   処理: [画像名で引いて返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [list[str]: 判定されたタグ]
        # }
        def fake_identity(path: Path) -> list[str]:
            return identity[path.name] + ["shirt"]

        # {
        #   責務: [fake_outfit: 画像名に対応する偽の服装のタグ行を返す]
        #   処理: [画像名で引いて返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [str: 服装のタグ行]
        # }
        def fake_outfit(path: Path) -> str:
            return outfit[path.name]

        tag_image = make_frame_tag_image(fake_identity, fake_outfit)
        text = "".join(f"{tag_image(Path(name))}\n" for name in ["a.png", "b.png"])
        self.assertEqual(build_composed_wildcard(text), "white, shirt\n")


if __name__ == "__main__":
    unittest.main()
