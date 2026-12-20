from __future__ import annotations

import unittest

from comfyui_support_tools.shared.body_retouch_intent_parser import parse_body_retouch_instruction
from comfyui_support_tools.shared.contracts.body_retouch_intent import (
    DEFAULT_PRESERVE_TARGETS,
    BodyRetouchOperation,
    BodyRetouchStrength,
    BodyRetouchTarget,
)


# {
#   責務: [BodyRetouchIntentParserTests: 日本語の体型・手の編集指示を構造化意図へ変換する解析を検証する]
#   フィールド: [なし: 各testで指示文を作る]
# }
class BodyRetouchIntentParserTests(unittest.TestCase):
    # {
    #   責務: [assert_single_intent: 指示文が1つの意図へ解析されることを確認する]
    #   処理: [1: 解析を実行する, 2: 未解決・確認要否が無いことを確認する, 3: 意図が1つであることを確認する, 4: 対象・操作を比較する]
    #   引数: [self: テストcase, text: 指示文, target: 期待する対象部位, operation: 期待する操作]
    #   戻り値: [BodyRetouchIntent: 解析された唯一の意図]
    # }
    def assert_single_intent(self, text, target, operation):
        result = parse_body_retouch_instruction(text)
        self.assertEqual(result.unresolved_clauses, ())
        self.assertFalse(result.needs_confirmation)
        self.assertEqual(len(result.intents), 1)
        intent = result.intents[0]
        self.assertEqual(intent.target, target)
        self.assertEqual(intent.operation, operation)
        return intent

    # {
    #   責務: [test_height_and_shoulder_examples: 身長と肩幅の日本語例を対象と方向へ対応付けることを検証する]
    #   処理: [1: 背を高く・低く、肩幅を広く・狭くを解析する, 2: 対象と操作を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_height_and_shoulder_examples(self):
        self.assert_single_intent(
            "背を高く", BodyRetouchTarget.HEIGHT, BodyRetouchOperation.INCREASE
        )
        self.assert_single_intent(
            "背を低く", BodyRetouchTarget.HEIGHT, BodyRetouchOperation.DECREASE
        )
        self.assert_single_intent(
            "肩幅を広く", BodyRetouchTarget.SHOULDER_WIDTH, BodyRetouchOperation.INCREASE
        )
        self.assert_single_intent(
            "肩幅を狭く", BodyRetouchTarget.SHOULDER_WIDTH, BodyRetouchOperation.DECREASE
        )

    # {
    #   責務: [test_frame_chest_and_waist_examples: 骨格・胸・ウエストの日本語例を対応付けることを検証する]
    #   処理: [1: 骨格を大小、胸を大小、ウエストを細くを解析する, 2: 対象と操作を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_frame_chest_and_waist_examples(self):
        self.assert_single_intent(
            "骨格を大きく", BodyRetouchTarget.BODY_FRAME, BodyRetouchOperation.INCREASE
        )
        self.assert_single_intent(
            "骨格を小さく", BodyRetouchTarget.BODY_FRAME, BodyRetouchOperation.DECREASE
        )
        self.assert_single_intent(
            "胸を大きく", BodyRetouchTarget.CHEST_VOLUME, BodyRetouchOperation.INCREASE
        )
        self.assert_single_intent(
            "胸を小さく", BodyRetouchTarget.CHEST_VOLUME, BodyRetouchOperation.DECREASE
        )
        self.assert_single_intent(
            "ウエストを細く", BodyRetouchTarget.WAIST_WIDTH, BodyRetouchOperation.DECREASE
        )

    # {
    #   責務: [test_leg_and_arm_length_or_width: 脚と腕は操作により長さか太さの対象へ分かれることを検証する]
    #   処理: [1: 足を長く・短く・太く・細くを解析する, 2: 腕を長く・細くを解析する, 3: 対象と操作を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_leg_and_arm_length_or_width(self):
        self.assert_single_intent(
            "足を長く", BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.LENGTHEN
        )
        self.assert_single_intent(
            "足を短く", BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.SHORTEN
        )
        self.assert_single_intent(
            "足を太く", BodyRetouchTarget.LEG_WIDTH, BodyRetouchOperation.INCREASE
        )
        self.assert_single_intent(
            "足を細く", BodyRetouchTarget.LEG_WIDTH, BodyRetouchOperation.DECREASE
        )
        self.assert_single_intent(
            "腕を長く", BodyRetouchTarget.ARM_LENGTH, BodyRetouchOperation.LENGTHEN
        )
        self.assert_single_intent(
            "腕を細く", BodyRetouchTarget.ARM_WIDTH, BodyRetouchOperation.DECREASE
        )

    # {
    #   責務: [test_hand_repair_examples: 手の修復指示が修復操作の手として解析されることを検証する]
    #   処理: [1: 手を書き直す・手を自然に修復するを解析する, 2: 対象と操作を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_hand_repair_examples(self):
        self.assert_single_intent(
            "手を書き直す", BodyRetouchTarget.HAND, BodyRetouchOperation.REPAIR
        )
        self.assert_single_intent(
            "手を自然に修復する", BodyRetouchTarget.HAND, BodyRetouchOperation.REPAIR
        )

    # {
    #   責務: [test_strength_defaults_to_subtle: 強さの指定が無い場合は控えめになり、指定語で段階が変わることを検証する]
    #   処理: [1: 指定なしを解析して既定値を確認する, 2: 大幅・少しを解析して段階を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_strength_defaults_to_subtle(self):
        self.assertEqual(
            parse_body_retouch_instruction("背を高く").intents[0].strength,
            BodyRetouchStrength.SUBTLE,
        )
        self.assertEqual(
            parse_body_retouch_instruction("大幅に背を高く").intents[0].strength,
            BodyRetouchStrength.STRONG,
        )
        self.assertEqual(
            parse_body_retouch_instruction("少し腕を細く").intents[0].strength,
            BodyRetouchStrength.SUBTLE,
        )

    # {
    #   責務: [test_default_preserve_targets_cover_non_target_regions: 既定の保持対象に顔・同一性・背景などが含まれることを検証する]
    #   処理: [1: 解析された意図の保持対象を取り出す, 2: 必須の保持領域が含まれるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_default_preserve_targets_cover_non_target_regions(self):
        intent = parse_body_retouch_instruction("胸を大きく").intents[0]
        self.assertEqual(intent.preserve, DEFAULT_PRESERVE_TARGETS)
        for region in ("identity", "face", "outfit", "pose", "background"):
            self.assertIn(region, intent.preserve)

    # {
    #   責務: [test_multiple_independent_clauses_are_all_kept: 異なる部位の複数指示が確認不要のまま両方解析されることを検証する]
    #   処理: [1: 背を高く、足を長くを解析する, 2: 意図が2つで確認不要であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_multiple_independent_clauses_are_all_kept(self):
        result = parse_body_retouch_instruction("背を高く、足を長く")
        self.assertEqual(
            [intent.target for intent in result.intents],
            [BodyRetouchTarget.HEIGHT, BodyRetouchTarget.LEG_LENGTH],
        )
        self.assertFalse(result.needs_confirmation)
        self.assertEqual(result.warnings, ())

    # {
    #   責務: [test_opposite_directions_on_same_target_need_confirmation: 同じ胸に大小の逆指示がある場合は自動決定せず確認を求めることを検証する]
    #   処理: [1: 胸を大きく、胸を小さくを解析する, 2: 確認要否と逆方向の注意文を確認する, 3: 両方の意図が残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_opposite_directions_on_same_target_need_confirmation(self):
        result = parse_body_retouch_instruction("胸を大きく、胸を小さく")
        self.assertTrue(result.needs_confirmation)
        self.assertTrue(any("逆方向" in warning for warning in result.warnings))
        self.assertEqual(len(result.intents), 2)

    # {
    #   責務: [test_unknown_target_is_unresolved: 部位が特定できない指示を推測せず未解決として返すことを検証する]
    #   処理: [1: 顔を大きくを解析する, 2: 未解決節と確認要否を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unknown_target_is_unresolved(self):
        result = parse_body_retouch_instruction("顔を大きく")
        self.assertEqual(result.intents, ())
        self.assertEqual(result.unresolved_clauses, ("顔を大きく",))
        self.assertTrue(result.needs_confirmation)

    # {
    #   責務: [test_ambiguous_operation_is_unresolved: 操作が定まらない指示を未解決として返すことを検証する]
    #   処理: [1: ウエストをなんとかしてを解析する, 2: 未解決として返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_ambiguous_operation_is_unresolved(self):
        result = parse_body_retouch_instruction("ウエストをなんとかして")
        self.assertEqual(result.intents, ())
        self.assertTrue(result.needs_confirmation)
        self.assertEqual(len(result.unresolved_clauses), 1)

    # {
    #   責務: [test_two_targets_in_one_clause_are_unresolved: 1つの節に複数部位がある場合は推測せず未解決にすることを検証する]
    #   処理: [1: 肩幅と胸を広くを解析する, 2: 未解決として返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_two_targets_in_one_clause_are_unresolved(self):
        result = parse_body_retouch_instruction("肩幅と胸を広く")
        self.assertEqual(result.intents, ())
        self.assertTrue(result.needs_confirmation)

    # {
    #   責務: [test_unsupported_operation_for_target_is_unresolved: 部位に対応しない操作（手を大きく等）を未解決にすることを検証する]
    #   処理: [1: 手を大きくと背を長くを解析する, 2: 両方が未解決になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unsupported_operation_for_target_is_unresolved(self):
        hand_result = parse_body_retouch_instruction("手を大きく")
        self.assertEqual(hand_result.intents, ())
        self.assertTrue(hand_result.needs_confirmation)
        height_result = parse_body_retouch_instruction("背を長く")
        self.assertEqual(height_result.intents, ())
        self.assertTrue(height_result.needs_confirmation)

    # {
    #   責務: [test_unsupported_compound_parts_are_unresolved: 背中・足首・手首が背・足・手の部分一致で誤変換されず未解決になることを検証する]
    #   処理: [1: 背中を広くを解析する, 2: 足首を細くを解析する, 3: 手首を自然に修復するを解析する, 4: 各指示が意図なしの未解決になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unsupported_compound_parts_are_unresolved(self):
        for text in ("背中を広く", "足首を細く", "手首を自然に修復する"):
            with self.subTest(text=text):
                result = parse_body_retouch_instruction(text)
                self.assertEqual(result.intents, ())
                self.assertEqual(result.unresolved_clauses, (text,))
                self.assertTrue(result.needs_confirmation)

    # {
    #   責務: [test_unsupported_compound_part_does_not_block_other_clauses: 未対応部位の節だけが未解決になり、他の節は解析されることを検証する]
    #   処理: [1: 背中を広く、胸を大きくを解析する, 2: 胸の意図だけが残り背中の節が未解決になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unsupported_compound_part_does_not_block_other_clauses(self):
        result = parse_body_retouch_instruction("背中を広く、胸を大きく")
        self.assertEqual(
            [intent.target for intent in result.intents], [BodyRetouchTarget.CHEST_VOLUME]
        )
        self.assertEqual(result.unresolved_clauses, ("背中を広く",))
        self.assertTrue(result.needs_confirmation)

    # {
    #   責務: [test_empty_instruction_needs_confirmation: 空の指示は確認が必要な空結果として返ることを検証する]
    #   処理: [1: 空文字と空白のみを解析する, 2: 確認要否と注意文を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_instruction_needs_confirmation(self):
        for text in ("", "   "):
            result = parse_body_retouch_instruction(text)
            self.assertEqual(result.intents, ())
            self.assertTrue(result.needs_confirmation)
            self.assertEqual(len(result.warnings), 1)

    # {
    #   責務: [test_parse_is_deterministic: 同じ指示を2回解析しても同じ結果になることを検証する]
    #   処理: [1: 同じ指示を2回解析する, 2: 結果が等しいことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_is_deterministic(self):
        text = "背を高く、胸を大きく、手を自然に修復する"
        self.assertEqual(parse_body_retouch_instruction(text), parse_body_retouch_instruction(text))


if __name__ == "__main__":
    unittest.main()
