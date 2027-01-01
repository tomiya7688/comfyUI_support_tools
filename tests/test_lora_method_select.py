"""用途・系統・枚数・VRAM量から学習方式候補を決める select_lora_method の規則と入力検証を確認するテスト。"""

from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.lora_method_select import (
    STATUS_SELECTED,
    STATUS_UNDETERMINED,
    select_lora_method,
)


# {
#   責務: [
#     LoraMethodSelectTests: 学習方式候補の規則・判定不能・入力検証を確認する
#   ]
#   処理: [
#     1: LoRA基準候補と追加規則を確認する, 2: 対応外の方式の除外を確認する, 3: 判定不能と入力検証を確認する
#   ]
#   フィールド: [ なし ]
# }
class LoraMethodSelectTests(unittest.TestCase):
    # {
    #   責務: [ test_lora_is_baseline_for_supported_family: 対応系統ではLoRAだけが基準候補になることを確認する ]
    #   処理: [ 1: sd15・character・30枚で選定する, 2: 候補がLoRAだけであることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_lora_is_baseline_for_supported_family(self):
        result = select_lora_method("character", "sd15", 30)
        self.assertEqual(result.status, STATUS_SELECTED)
        self.assertEqual(result.method_candidates, ("LoRA",))
        self.assertIn("基準候補", result.reasons[0])

    # {
    #   責務: [ test_multi_concept_adds_loha_when_supported: multi_conceptで対応系統ならLoHaが追加されることを確認する ]
    #   処理: [ 1: sdxl・multi_concept・50枚で選定する, 2: LoRAとLoHaの候補を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_multi_concept_adds_loha_when_supported(self):
        result = select_lora_method("multi_concept", "sdxl", 50)
        self.assertEqual(result.method_candidates, ("LoRA", "LoHa"))

    # {
    #   責務: [ test_low_vram_adds_lokr_when_supported: 低VRAMで対応系統ならLoKrが追加されることを確認する ]
    #   処理: [ 1: sd15・style・100枚・6GBで選定する, 2: LoRAとLoKrの候補を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_low_vram_adds_lokr_when_supported(self):
        result = select_lora_method("style", "sd15", 100, vram_gb=6)
        self.assertEqual(result.method_candidates, ("LoRA", "LoKr"))

    # {
    #   責務: [ test_vram_exactly_threshold_is_not_low: 閾値ちょうどのVRAMは低VRAMに含めないことを確認する ]
    #   処理: [ 1: sd15・style・100枚・8GBで選定する, 2: LoKrが候補に無いことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_vram_exactly_threshold_is_not_low(self):
        result = select_lora_method("style", "sd15", 100, vram_gb=8)
        self.assertEqual(result.method_candidates, ("LoRA",))

    # {
    #   責務: [ test_multi_concept_and_low_vram_keep_fixed_order: 複数規則が同時に当たっても候補順が固定されることを確認する ]
    #   処理: [ 1: sd15・multi_concept・10枚・4GBで選定する, 2: LoRA, LoHa, LoKrの順になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_multi_concept_and_low_vram_keep_fixed_order(self):
        result = select_lora_method("multi_concept", "sd15", 10, vram_gb=4)
        self.assertEqual(result.method_candidates, ("LoRA", "LoHa", "LoKr"))

    # {
    #   責務: [ test_unsupported_methods_are_excluded_with_reason: 系統で対応しない方式が除外され理由が残ることを確認する ]
    #   処理: [ 1: flux・multi_concept・50枚・4GBで選定する, 2: 候補がLoRAだけであることと除外理由を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_unsupported_methods_are_excluded_with_reason(self):
        result = select_lora_method("multi_concept", "flux", 50, vram_gb=4)
        self.assertEqual(result.method_candidates, ("LoRA",))
        joined = "\n".join(result.reasons)
        self.assertIn("LoHa は系統 'flux' で対応しない", joined)
        self.assertIn("LoKr は系統 'flux' で対応しない", joined)

    # {
    #   責務: [ test_missing_vram_is_recorded_not_guessed: VRAM未指定を推測せず理由に残すことを確認する ]
    #   処理: [ 1: sdxl・character・30枚・VRAM未指定で選定する, 2: 未指定の理由があり、LoKrが無いことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_missing_vram_is_recorded_not_guessed(self):
        result = select_lora_method("character", "sdxl", 30)
        self.assertTrue(any("VRAM量が未指定" in reason for reason in result.reasons))
        self.assertNotIn("LoKr", result.method_candidates)

    # {
    #   責務: [ test_small_dataset_is_noted_without_changing_candidates: 少枚数は理由の追加のみで候補を変えないことを確認する ]
    #   処理: [ 1: 20枚と21枚で選定する, 2: 候補が同じで、少枚数の理由は20枚側だけにあることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_small_dataset_is_noted_without_changing_candidates(self):
        small = select_lora_method("character", "sd15", 20)
        large = select_lora_method("character", "sd15", 21)
        self.assertEqual(small.method_candidates, large.method_candidates)
        self.assertTrue(any("少枚数" in reason for reason in small.reasons))
        self.assertFalse(any("少枚数" in reason for reason in large.reasons))

    # {
    #   責務: [ test_same_input_gives_same_result: 同じ入力で同じ結果になることを確認する ]
    #   処理: [ 1: 同じ引数で2回選定する, 2: 結果が等しいことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_same_input_gives_same_result(self):
        first = select_lora_method("multi_concept", "sdxl", 12, vram_gb=6.5)
        second = select_lora_method("multi_concept", "sdxl", 12, vram_gb=6.5)
        self.assertEqual(first, second)

    # {
    #   責務: [ test_unknown_purpose_is_undetermined: 対応表に無い用途が判定不能になることを確認する ]
    #   処理: [ 1: 未知の用途で選定する, 2: 判定不能・候補なし・理由1件を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_unknown_purpose_is_undetermined(self):
        result = select_lora_method("unknown_purpose", "sd15", 30)
        self.assertEqual(result.status, STATUS_UNDETERMINED)
        self.assertEqual(result.method_candidates, ())
        self.assertEqual(len(result.reasons), 1)

    # {
    #   責務: [ test_unknown_family_is_undetermined: 対応表に無いモデル系統が判定不能になることを確認する ]
    #   処理: [ 1: 未対応の系統 other で選定する, 2: 判定不能と候補なしを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_unknown_family_is_undetermined(self):
        result = select_lora_method("character", "other", 30)
        self.assertEqual(result.status, STATUS_UNDETERMINED)
        self.assertEqual(result.method_candidates, ())

    # {
    #   責務: [ test_invalid_types_raise_type_error: 型が不正な引数がTypeErrorになることを確認する ]
    #   処理: [ 1: 不正な型の組を順に渡す, 2: TypeErrorが出ることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_invalid_types_raise_type_error(self):
        cases = (
            (1, "sd15", 30, None),
            ("character", None, 30, None),
            ("character", "sd15", True, None),
            ("character", "sd15", 30.0, None),
            ("character", "sd15", 30, "8"),
            ("character", "sd15", 30, True),
        )
        for purpose, family, count, vram in cases:
            with self.subTest(purpose=purpose, family=family, count=count, vram=vram):
                with self.assertRaises(TypeError):
                    select_lora_method(purpose, family, count, vram_gb=vram)

    # {
    #   責務: [ test_invalid_values_raise_value_error: 値域外の引数がValueErrorになることを確認する ]
    #   処理: [ 1: 枚数0、VRAM 0、VRAM 負値を渡す, 2: ValueErrorが出ることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_invalid_values_raise_value_error(self):
        with self.assertRaises(ValueError):
            select_lora_method("character", "sd15", 0)
        with self.assertRaises(ValueError):
            select_lora_method("character", "sd15", 30, vram_gb=0)
        with self.assertRaises(ValueError):
            select_lora_method("character", "sd15", 30, vram_gb=-1)


if __name__ == "__main__":
    unittest.main()
