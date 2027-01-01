from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.model_identity import ModelFamily
from src.comfyui_support_tools.shared.training_profile_family import (
    BASE_PROFILE,
    FAMILY_PROFILES,
    UNKNOWN_PROFILE_FAMILY,
    TrainingProfile,
    apply_family_correction,
    apply_overrides,
    resolve_profile,
)


# {
#   責務: [
#     TrainingProfileFamilyTest: 系統別Training Profileの既定値・上書き・補正の振る舞いを確かめる
#   ]
#   処理: [
#     1: 系統ごとの既定値と基本値へのfallbackを確かめる
#     2: 手動選択・上書き・不正値の拒否・Strategy Resolver結果への補正を確かめる
#   ]
#   フィールド: [
#     なし（unittestのテストケースとして振る舞いだけを持つ）
#   ]
# }
class TrainingProfileFamilyTest(unittest.TestCase):
    """系統別Training Profileの既定値・上書き・補正を確かめる。"""

    # {
    #   責務: [
    #     test_detected_family_uses_its_profile: 判定系統の既定値が使われることを確かめる
    #   ]
    #   処理: [
    #     1: SDXL判定で系統・由来・解像度を確認する
    #     2: 上書きが無いことを確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_detected_family_uses_its_profile(self) -> None:
        selection = resolve_profile(ModelFamily.SDXL.value)
        self.assertEqual(selection.family, "sdxl")
        self.assertEqual(selection.source, "detected")
        self.assertEqual(selection.profile.resolution, 1024)
        self.assertEqual(selection.overridden_fields, frozenset())

    # {
    #   責務: [
    #     test_sd15_profile_matches_base_defaults: SD1.5の既定値が基本値と解像度で整合することを確かめる
    #   ]
    #   処理: [
    #     1: SD1.5判定の既定値を取り出す
    #     2: 定義済み既定値と解像度を確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_sd15_profile_matches_base_defaults(self) -> None:
        selection = resolve_profile(ModelFamily.SD_1_5.value)
        self.assertEqual(selection.profile, FAMILY_PROFILES["sd1.5"])
        self.assertEqual(selection.profile.resolution, BASE_PROFILE.resolution)

    # {
    #   責務: [
    #     test_unknown_family_falls_back_to_base: 判定なし・不明・未定義系統が基本値へ落ちることを確かめる
    #   ]
    #   処理: [
    #     1: 判定なし・unknown・flux・animaの各値を試す
    #     2: 系統がunknown、由来がfallback、既定値が基本値であることを確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_unknown_family_falls_back_to_base(self) -> None:
        for detected in (None, ModelFamily.UNKNOWN.value, "flux", "anima"):
            with self.subTest(detected=detected):
                selection = resolve_profile(detected)
                self.assertEqual(selection.family, UNKNOWN_PROFILE_FAMILY)
                self.assertEqual(selection.source, "fallback")
                self.assertEqual(selection.profile, BASE_PROFILE)

    # {
    #   責務: [
    #     test_manual_family_wins_over_detection: 手動選択が判定結果より優先されることを確かめる
    #   ]
    #   処理: [
    #     1: SD1.5判定に対してSDXLを手動選択する
    #     2: 系統・由来・既定値を確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_manual_family_wins_over_detection(self) -> None:
        selection = resolve_profile(ModelFamily.SD_1_5.value, manual_family="sdxl")
        self.assertEqual(selection.family, "sdxl")
        self.assertEqual(selection.source, "manual")
        self.assertEqual(selection.profile, FAMILY_PROFILES["sdxl"])

    # {
    #   責務: [
    #     test_manual_family_without_profile_uses_base: 既定値が無い手動系統が基本値を使い理由を残すことを確かめる
    #   ]
    #   処理: [
    #     1: fluxを手動選択する
    #     2: 基本値と理由文の注記を確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_manual_family_without_profile_uses_base(self) -> None:
        selection = resolve_profile(None, manual_family="flux")
        self.assertEqual(selection.family, "flux")
        self.assertEqual(selection.source, "manual")
        self.assertEqual(selection.profile, BASE_PROFILE)
        self.assertIn("未定義", selection.reason)

    # {
    #   責務: [
    #     test_overrides_replace_fields_and_are_recorded: 手動上書きが該当項目だけを置き換え記録されることを確かめる
    #   ]
    #   処理: [
    #     1: rankと学習率を上書きする
    #     2: 上書き値・他項目・上書きされた項目名を確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_overrides_replace_fields_and_are_recorded(self) -> None:
        selection = resolve_profile(
            ModelFamily.SDXL.value, overrides={"rank": 32, "learning_rate": 5e-5}
        )
        self.assertEqual(selection.profile.rank, 32)
        self.assertEqual(selection.profile.learning_rate, 5e-5)
        self.assertEqual(selection.profile.resolution, 1024)
        self.assertEqual(selection.overridden_fields, frozenset({"rank", "learning_rate"}))

    # {
    #   責務: [
    #     test_apply_overrides_does_not_mutate_input: 上書きが引数のprofileを変更しないことを確かめる
    #   ]
    #   処理: [
    #     1: precisionを上書きした新しいprofileを作る
    #     2: 元のprofileが変わらないことを確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_apply_overrides_does_not_mutate_input(self) -> None:
        base = TrainingProfile(rank=16, learning_rate=1e-4, resolution=512, precision="fp16")
        changed = apply_overrides(base, {"precision": "fp32"})
        self.assertEqual(base.precision, "fp16")
        self.assertEqual(changed.precision, "fp32")

    # {
    #   責務: [
    #     test_invalid_overrides_are_rejected: 未知の項目・型違い・範囲外の上書きがValueErrorになることを確かめる
    #   ]
    #   処理: [
    #     1: 不正な上書きの例を順に渡す
    #     2: 各例でValueErrorになることを確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_invalid_overrides_are_rejected(self) -> None:
        bad_cases = [
            {"unknown_field": 1},
            {"rank": 0},
            {"rank": True},
            {"rank": 1.5},
            {"learning_rate": 0},
            {"learning_rate": "1e-4"},
            {"resolution": 500},
            {"resolution": 0},
            {"precision": "bf16"},
        ]
        for overrides in bad_cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    resolve_profile(ModelFamily.SD_1_5.value, overrides=overrides)

    # {
    #   責務: [
    #     test_family_correction_fills_only_missing_values: 補正が欠損項目だけを系統の値で埋め、他を残すことを確かめる
    #   ]
    #   処理: [
    #     1: Strategy Resolverの結果の一部を欠損にする
    #     2: 欠損だけが埋まり、他の値と元の辞書が変わらないことを確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_family_correction_fills_only_missing_values(self) -> None:
        selection = resolve_profile(ModelFamily.SDXL.value)
        strategy = {"rank": 8, "learning_rate": None, "resolution": None, "extra": "kept"}
        corrected = apply_family_correction(strategy, selection)
        self.assertEqual(corrected["rank"], 8)
        self.assertEqual(corrected["learning_rate"], 1e-4)
        self.assertEqual(corrected["resolution"], 1024)
        self.assertEqual(corrected["precision"], "fp16")
        self.assertEqual(corrected["extra"], "kept")
        self.assertEqual(strategy["learning_rate"], None)

    # {
    #   責務: [
    #     test_manual_override_wins_over_strategy_value: 手動上書きがStrategy Resolverの決めた値より優先されることを確かめる
    #   ]
    #   処理: [
    #     1: 学習率を手動上書きする
    #     2: Strategy Resolverの学習率より手動値が残ることを確認する
    #   ]
    #   引数: [
    #     self: unittestのテストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_manual_override_wins_over_strategy_value(self) -> None:
        selection = resolve_profile(ModelFamily.SDXL.value, overrides={"learning_rate": 5e-5})
        corrected = apply_family_correction({"learning_rate": 2e-4}, selection)
        self.assertEqual(corrected["learning_rate"], 5e-5)


if __name__ == "__main__":
    unittest.main()
