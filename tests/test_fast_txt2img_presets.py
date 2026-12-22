from __future__ import annotations

import unittest

from comfyui_support_tools.shared.fast_txt2img.presets import (
    BACKEND_SANA,
    BENCHMARK_UNVERIFIED,
    FAST_PRESET_CATALOG,
    PRIORITY_QUALITY,
    PRIORITY_SPEED,
    QUANTIZATION_BF16,
    STATUS_NO_FIT,
    STATUS_SELECTED,
    USE_CASE_BATCH_DRAFT,
    USE_CASE_INSTANT_PREVIEW,
    USE_CASE_LARGE_RESOLUTION_DRAFT,
    USE_CASE_PROMPT_ITERATION,
    VRAM_TIER_8_12GB,
    VRAM_TIER_12_16GB,
    VRAM_TIER_GT_16GB,
    VRAM_TIER_LE_8GB,
    FastPresetRequest,
    FastPresetVariant,
    classify_vram_tier,
    get_fast_preset,
    list_fast_presets,
    select_fast_preset,
)


# {
#   責務: [FastTxt2ImgPresetTests: Fast / Low-VRAM プリセットの検証と自動選択規則を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class FastTxt2ImgPresetTests(unittest.TestCase):
    # {
    #   責務: [test_catalog_entries_are_unique_and_unverified: 初期カタログのIDが一意で、計測前の目安であることを確認する]
    #   処理: [
    #     1: カタログの preset_id を集める
    #     2: 件数と一意性を確認する
    #     3: 各候補の benchmark_status が未計測であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_catalog_entries_are_unique_and_unverified(self) -> None:
        ids = [preset.preset_id for preset in list_fast_presets()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), len(FAST_PRESET_CATALOG))
        self.assertTrue(
            all(p.benchmark_status == BENCHMARK_UNVERIFIED for p in FAST_PRESET_CATALOG)
        )

    # {
    #   責務: [test_get_fast_preset_returns_known_and_rejects_unknown: preset_id による取り出しと未知IDの拒否を確認する]
    #   処理: [
    #     1: 既知のIDで候補を取り出し、IDが一致することを確認する
    #     2: 未知のIDで ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_get_fast_preset_returns_known_and_rejects_unknown(self) -> None:
        self.assertEqual(get_fast_preset("sana_sprint_4bit").backend_family, BACKEND_SANA)
        with self.assertRaises(ValueError):
            get_fast_preset("missing_preset")

    # {
    #   責務: [test_classify_vram_tier_boundaries: VRAM区分の境界値（8/12/16GB は下の区分に含む）を確認する]
    #   処理: [
    #     1: 8GB が le_8gb に含まれることを確認する
    #     2: 8.5GB と 12GB が 8_12gb に含まれることを確認する
    #     3: 16GB が 12_16gb、16.5GB が gt_16gb に含まれることを確認する
    #     4: 0 以下の予算が ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_classify_vram_tier_boundaries(self) -> None:
        self.assertEqual(classify_vram_tier(8), VRAM_TIER_LE_8GB)
        self.assertEqual(classify_vram_tier(8.5), VRAM_TIER_8_12GB)
        self.assertEqual(classify_vram_tier(12), VRAM_TIER_8_12GB)
        self.assertEqual(classify_vram_tier(16), VRAM_TIER_12_16GB)
        self.assertEqual(classify_vram_tier(16.5), VRAM_TIER_GT_16GB)
        with self.assertRaises(ValueError):
            classify_vram_tier(0)

    # {
    #   責務: [test_auto_selects_candidate_for_8_to_12gb_budget: 8〜12GB級の予算で Auto 選択が候補を返すことを確認する]
    #   処理: [
    #     1: 10GB・バッチ下書き・速度優先で選択する
    #     2: 選ばれた候補の必要VRAMが予算以内で、区分が 8_12gb であることを確認する
    #     3: 理由が1件以上あることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_auto_selects_candidate_for_8_to_12gb_budget(self) -> None:
        selection = select_fast_preset(
            FastPresetRequest(use_case=USE_CASE_BATCH_DRAFT, vram_budget_gb=10.0)
        )
        self.assertEqual(selection.status, STATUS_SELECTED)
        self.assertIsNotNone(selection.preset)
        self.assertLessEqual(selection.preset.min_vram_gb, 10.0)
        self.assertEqual(selection.vram_tier, VRAM_TIER_8_12GB)
        self.assertTrue(selection.reasons)

    # {
    #   責務: [test_speed_priority_picks_fewest_steps: 速度優先が steps の最も少ない候補を選ぶことを確認する]
    #   処理: [
    #     1: 16GBでバッチ下書き・速度優先の候補を選ぶ
    #     2: 選ばれた候補の steps が対象候補中の最小値であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_speed_priority_picks_fewest_steps(self) -> None:
        selection = select_fast_preset(
            FastPresetRequest(
                use_case=USE_CASE_BATCH_DRAFT, vram_budget_gb=16.0, priority=PRIORITY_SPEED
            )
        )
        self.assertEqual(selection.preset.preset_id, "sana_sprint_4bit")
        self.assertEqual(selection.preset.steps, 2)

    # {
    #   責務: [test_quality_priority_picks_highest_rank_within_budget: 品質優先が予算内で品質評価の最も高い候補を選ぶことを確認する]
    #   処理: [
    #     1: 16GBでプロンプト反復・品質優先の候補を選ぶ
    #     2: 選ばれた候補の quality_rank が予算内の最大値であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_quality_priority_picks_highest_rank_within_budget(self) -> None:
        selection = select_fast_preset(
            FastPresetRequest(
                use_case=USE_CASE_PROMPT_ITERATION,
                vram_budget_gb=16.0,
                priority=PRIORITY_QUALITY,
            )
        )
        fitting = [
            p
            for p in FAST_PRESET_CATALOG
            if USE_CASE_PROMPT_ITERATION in p.use_cases and p.min_vram_gb <= 16.0
        ]
        self.assertEqual(selection.preset.quality_rank, max(p.quality_rank for p in fitting))

    # {
    #   責務: [test_budget_excludes_bf16_below_its_requirement: 8GB 予算では必要VRAMの大きい bf16 版が選ばれないことを確認する]
    #   処理: [
    #     1: 8GBで即時プレビュー・品質優先の候補を選ぶ
    #     2: 選ばれた候補が bf16 ではなく必要VRAMが8GB以下であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_budget_excludes_bf16_below_its_requirement(self) -> None:
        selection = select_fast_preset(
            FastPresetRequest(
                use_case=USE_CASE_INSTANT_PREVIEW,
                vram_budget_gb=8.0,
                priority=PRIORITY_QUALITY,
            )
        )
        self.assertTrue(selection.is_selected)
        self.assertNotEqual(selection.preset.quantization, QUANTIZATION_BF16)
        self.assertLessEqual(selection.preset.min_vram_gb, 8.0)
        self.assertEqual(selection.vram_tier, VRAM_TIER_LE_8GB)

    # {
    #   責務: [test_no_fit_reports_reason_when_budget_too_small: VRAM予算が全候補より小さい時に no_fit と理由を返すことを確認する]
    #   処理: [
    #     1: 4GBでバッチ下書きの選択を行う
    #     2: status が no_fit で preset が None であることを確認する
    #     3: 理由に最小必要VRAMが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_fit_reports_reason_when_budget_too_small(self) -> None:
        selection = select_fast_preset(
            FastPresetRequest(use_case=USE_CASE_BATCH_DRAFT, vram_budget_gb=4.0)
        )
        self.assertEqual(selection.status, STATUS_NO_FIT)
        self.assertIsNone(selection.preset)
        self.assertFalse(selection.is_selected)
        self.assertTrue(any("最小 6.0GB" in reason for reason in selection.reasons))

    # {
    #   責務: [test_no_fit_when_use_case_has_no_candidate: 用途に対応する候補が無い時に no_fit になることを確認する]
    #   処理: [
    #     1: 即時プレビューだけを持つ小さなカタログを作る
    #     2: 大解像度下書きで選択し、no_fit と用途の理由を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_fit_when_use_case_has_no_candidate(self) -> None:
        only_preview = (
            FastPresetVariant(
                preset_id="preview_only",
                backend_family=BACKEND_SANA,
                display_name="Preview only",
                steps=2,
                quantization="4bit",
                min_vram_gb=4.0,
                use_cases=frozenset({USE_CASE_INSTANT_PREVIEW}),
                quality_rank=1,
                distilled=True,
            ),
        )
        selection = select_fast_preset(
            FastPresetRequest(use_case=USE_CASE_LARGE_RESOLUTION_DRAFT, vram_budget_gb=24.0),
            catalog=only_preview,
        )
        self.assertEqual(selection.status, STATUS_NO_FIT)
        self.assertTrue(any("対応する候補がありません" in reason for reason in selection.reasons))

    # {
    #   責務: [test_selection_is_deterministic: 同じ入力と同じ候補列なら同じ結果になることを確認する]
    #   処理: [
    #     1: 同じ要求で2回選択する
    #     2: 2回の選ばれた preset_id と理由が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_selection_is_deterministic(self) -> None:
        request = FastPresetRequest(
            use_case=USE_CASE_BATCH_DRAFT, vram_budget_gb=12.0, priority=PRIORITY_QUALITY
        )
        first = select_fast_preset(request)
        second = select_fast_preset(request)
        self.assertEqual(first.preset.preset_id, second.preset.preset_id)
        self.assertEqual(first.reasons, second.reasons)

    # {
    #   責務: [test_request_rejects_invalid_inputs: 不正な用途・予算・優先度を入力時点で拒否することを確認する]
    #   処理: [
    #     1: 未知の用途を拒否することを確認する
    #     2: bool・NaN・0以下の予算を拒否することを確認する
    #     3: 未知の優先度を拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_request_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            FastPresetRequest(use_case="unknown", vram_budget_gb=8.0)
        for bad_budget in (True, float("nan"), 0.0, -1.0):
            with self.assertRaises(ValueError):
                FastPresetRequest(use_case=USE_CASE_BATCH_DRAFT, vram_budget_gb=bad_budget)
        with self.assertRaises(ValueError):
            FastPresetRequest(use_case=USE_CASE_BATCH_DRAFT, vram_budget_gb=8.0, priority="fast")

    # {
    #   責務: [test_variant_rejects_invalid_settings: 不正なプリセット設定（steps・量子化・評価値など）を拒否することを確認する]
    #   処理: [
    #     1: steps が 0 の候補を拒否することを確認する
    #     2: 未知の量子化を拒否することを確認する
    #     3: quality_rank が範囲外の候補を拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_variant_rejects_invalid_settings(self) -> None:
        base = {
            "preset_id": "x",
            "backend_family": BACKEND_SANA,
            "display_name": "x",
            "steps": 4,
            "quantization": "fp8",
            "min_vram_gb": 8.0,
            "use_cases": frozenset({USE_CASE_BATCH_DRAFT}),
            "quality_rank": 3,
            "distilled": True,
        }
        with self.assertRaises(ValueError):
            FastPresetVariant(**{**base, "steps": 0})
        with self.assertRaises(ValueError):
            FastPresetVariant(**{**base, "quantization": "fp32"})
        with self.assertRaises(ValueError):
            FastPresetVariant(**{**base, "quality_rank": 6})

    # {
    #   責務: [test_catalog_is_immutable_tuple: 初期カタログが変更できない tuple であることを確認する]
    #   処理: [1: 初期カタログの型が tuple であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_catalog_is_immutable_tuple(self) -> None:
        self.assertIsInstance(FAST_PRESET_CATALOG, tuple)
        self.assertIs(list_fast_presets(), FAST_PRESET_CATALOG)


if __name__ == "__main__":
    unittest.main()
