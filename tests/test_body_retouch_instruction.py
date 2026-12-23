from __future__ import annotations

import unittest

from comfyui_support_tools.shared.body_retouch_instruction import (
    build_free_instruction,
    build_structured_instruction,
    describe_intent_ja,
)
from comfyui_support_tools.shared.contracts.body_retouch_intent import (
    DEFAULT_PRESERVE_TARGETS,
    BodyRetouchIntent,
    BodyRetouchOperation,
    BodyRetouchStrength,
    BodyRetouchTarget,
)


# {
#   責務: [BodyRetouchInstructionTests: 指示文の組み立てと日本語の説明が決定的に行われることを検証する]
#   フィールド: [なし: 各testで意図と指示文を作る]
# }
class BodyRetouchInstructionTests(unittest.TestCase):
    # {
    #   責務: [test_structured_instruction_uses_default_preserve_list: 構造化意図の指示文に既定の保持文が付くことを確認する]
    #   処理: [1: 身長を控えめに大きくする意図から指示文を組み立てる, 2: 操作・部位・強さの文と保持の文を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_structured_instruction_uses_default_preserve_list(self):
        intent = BodyRetouchIntent(
            target=BodyRetouchTarget.HEIGHT,
            operation=BodyRetouchOperation.INCREASE,
        )
        self.assertEqual(
            build_structured_instruction(intent),
            "Increase the character's height slightly.\n"
            "Keep unchanged: identity, face, hair, outfit, pose, background.",
        )

    # {
    #   責務: [test_strength_is_reflected: 強さが指示文の副詞へ反映されることを確認する]
    #   処理: [1: 強めの肩幅の縮小意図から指示文を組み立てる, 2: 副詞が強めの表現になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_strength_is_reflected(self):
        intent = BodyRetouchIntent(
            target=BodyRetouchTarget.SHOULDER_WIDTH,
            operation=BodyRetouchOperation.DECREASE,
            strength=BodyRetouchStrength.STRONG,
        )
        self.assertTrue(
            build_structured_instruction(intent).startswith(
                "Decrease the character's shoulder width noticeably."
            )
        )

    # {
    #   責務: [test_repair_instruction_has_no_strength: 手の修復の指示文が強さを含まない書き直しの文になることを確認する]
    #   処理: [1: 手の修復の意図から指示文を組み立てる, 2: 書き直しの文で強さの副詞を含まないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_repair_instruction_has_no_strength(self):
        intent = BodyRetouchIntent(
            target=BodyRetouchTarget.HAND,
            operation=BodyRetouchOperation.REPAIR,
            strength=BodyRetouchStrength.STRONG,
        )
        text = build_structured_instruction(intent)
        self.assertTrue(text.startswith("Naturally repair and redraw the character's hand.\n"))
        self.assertNotIn("noticeably", text)

    # {
    #   責務: [test_preserve_is_deduplicated_and_ordered: 保持領域が初出順で重複なしに並ぶことを確認する]
    #   処理: [1: 重複を含む保持領域で自由文の指示文を組み立てる, 2: 初出順で重複が除かれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_preserve_is_deduplicated_and_ordered(self):
        text = build_free_instruction("この部分を大きく", preserve=("face", "hair", "face"))
        self.assertEqual(text, "この部分を大きく\nKeep unchanged: face, hair.")

    # {
    #   責務: [test_empty_preserve_omits_keep_line: 保持領域が空なら保持の文を付けないことを確認する]
    #   処理: [1: 保持領域を空にして自由文の指示文を組み立てる, 2: 指示文が本体だけになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_empty_preserve_omits_keep_line(self):
        self.assertEqual(
            build_free_instruction("この形を自然に整える", preserve=()), "この形を自然に整える"
        )

    # {
    #   責務: [test_unknown_preserve_is_rejected: 既知でない保持領域名を拒否することを確認する]
    #   処理: [1: 未対応の保持領域名で指示文を組み立て、例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_unknown_preserve_is_rejected(self):
        with self.assertRaises(ValueError):
            build_free_instruction("ここを小さく", preserve=("unknown_part",))

    # {
    #   責務: [test_free_instruction_whitespace_is_normalized: 自由文の空白が整えられ、空の指示が拒否されることを確認する]
    #   処理: [1: 余分な空白を含む自由文を組み立てる, 2: 空白が1つにまとめられることを確認する, 3: 空白だけの自由文で例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_free_instruction_whitespace_is_normalized(self):
        text = build_free_instruction("  ここを   大きく\n\n  ", preserve=())
        self.assertEqual(text, "ここを 大きく")
        with self.assertRaises(ValueError):
            build_free_instruction(" \n\t ")
        with self.assertRaises(TypeError):
            build_free_instruction(None)  # type: ignore[arg-type]

    # {
    #   責務: [test_free_instruction_default_preserve: 自由文の既定の保持領域が構造化意図と同じ既定値になることを確認する]
    #   処理: [1: 既定の保持領域で自由文の指示文を組み立てる, 2: 既定の保持領域の名称がすべて含まれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_free_instruction_default_preserve(self):
        text = build_free_instruction("この部分を大きく")
        for name in DEFAULT_PRESERVE_TARGETS:
            self.assertIn(name, text)

    # {
    #   責務: [test_describe_intent_ja: 構造化意図の日本語説明が操作と強さを表すことを確認する]
    #   処理: [1: 通常の操作の意図を説明する, 2: 修復の意図を説明する, 3: 説明文の内容を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_describe_intent_ja(self):
        leg = BodyRetouchIntent(
            target=BodyRetouchTarget.LEG_LENGTH,
            operation=BodyRetouchOperation.LENGTHEN,
            strength=BodyRetouchStrength.MODERATE,
        )
        self.assertEqual(describe_intent_ja(leg), "脚の長さを長く（強さ: 中程度）")
        hand = BodyRetouchIntent(
            target=BodyRetouchTarget.HAND,
            operation=BodyRetouchOperation.REPAIR,
        )
        self.assertEqual(describe_intent_ja(hand), "手を自然に修復（書き直し）")

    # {
    #   責務: [test_instruction_is_deterministic: 同じ入力から毎回同じ指示文が得られることを確認する]
    #   処理: [1: 同じ意図を2回組み立てる, 2: 結果が等しいことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_instruction_is_deterministic(self):
        intent = BodyRetouchIntent(
            target=BodyRetouchTarget.WAIST_WIDTH,
            operation=BodyRetouchOperation.DECREASE,
        )
        self.assertEqual(build_structured_instruction(intent), build_structured_instruction(intent))


if __name__ == "__main__":
    unittest.main()
