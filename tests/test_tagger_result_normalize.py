from __future__ import annotations

import unittest

from comfyui_support_tools.shared.animetimm_tag_normalizer import (
    CATEGORY_CHARACTER,
    CATEGORY_GENERAL,
    CATEGORY_RATING,
)
from comfyui_support_tools.shared.tagger_result_normalize import (
    ANIMETIMM_REGISTRATION,
    OUTPUT_FORMAT_SCORED_TAGS_V1,
    SETTING_CHARACTER_THRESHOLD,
    SETTING_GENERAL_THRESHOLD,
    SETTING_MODEL_ID,
    SETTING_RATING_THRESHOLD,
    TaggerBackendRegistration,
    normalize_backend_result,
    validate_settings,
)


# {
#   責務: [TaggerResultNormalizeTest: AnimeTimm backend登録検証と設定からの結果正規化の単体テストを束ねる]
#   フィールド: []
#   引数: []
#   戻り値: []
# }
class TaggerResultNormalizeTest(unittest.TestCase):
    # {
    #   責務: [_valid_settings: 有効な設定の対応表を作る]
    #   処理: [ 1: 必須キーをすべて含む設定を返す ]
    #   引数: []
    #   戻り値: [設定の対応表]
    # }
    def _valid_settings(self) -> dict[str, object]:
        return {
            SETTING_MODEL_ID: "animetimm/sample",
            SETTING_GENERAL_THRESHOLD: 0.35,
            SETTING_CHARACTER_THRESHOLD: 0.85,
            SETTING_RATING_THRESHOLD: 0.0,
        }

    # {
    #   責務: [test_animetimm_registration_has_expected_name_format_and_keys: 登録情報の名前・出力形式・必須キーを確認する]
    #   処理: [ 1: 登録定数の各項目を期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_animetimm_registration_has_expected_name_format_and_keys(self) -> None:
        self.assertEqual(ANIMETIMM_REGISTRATION.name, "animetimm")
        self.assertEqual(ANIMETIMM_REGISTRATION.output_format, OUTPUT_FORMAT_SCORED_TAGS_V1)
        self.assertEqual(
            ANIMETIMM_REGISTRATION.required_setting_keys,
            (
                SETTING_MODEL_ID,
                SETTING_GENERAL_THRESHOLD,
                SETTING_CHARACTER_THRESHOLD,
                SETTING_RATING_THRESHOLD,
            ),
        )

    # {
    #   責務: [test_registration_rejects_invalid_name_format_and_keys: 登録情報の不正な名前・形式・キーを拒否することを確認する]
    #   処理: [ 1: 不正な組み合わせを生成し、ValueErrorになることを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_registration_rejects_invalid_name_format_and_keys(self) -> None:
        keys = ("model_id",)
        with self.assertRaises(ValueError):
            TaggerBackendRegistration("", OUTPUT_FORMAT_SCORED_TAGS_V1, keys)
        with self.assertRaises(ValueError):
            TaggerBackendRegistration("AnimeTimm", OUTPUT_FORMAT_SCORED_TAGS_V1, keys)
        with self.assertRaises(ValueError):
            TaggerBackendRegistration("animetimm", "unknown_format", keys)
        with self.assertRaises(ValueError):
            TaggerBackendRegistration("animetimm", OUTPUT_FORMAT_SCORED_TAGS_V1, ())
        with self.assertRaises(ValueError):
            TaggerBackendRegistration("animetimm", OUTPUT_FORMAT_SCORED_TAGS_V1, ("a", "a"))
        with self.assertRaises(ValueError):
            TaggerBackendRegistration("animetimm", OUTPUT_FORMAT_SCORED_TAGS_V1, ("",))

    # {
    #   責務: [test_validate_settings_returns_thresholds_for_valid_settings: 有効な設定から3カテゴリの閾値を得られることを確認する]
    #   処理: [ 1: 有効な設定で閾値を取得し、各値を期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_settings_returns_thresholds_for_valid_settings(self) -> None:
        thresholds = validate_settings(self._valid_settings())
        self.assertEqual(thresholds.general, 0.35)
        self.assertEqual(thresholds.character, 0.85)
        self.assertEqual(thresholds.rating, 0.0)

    # {
    #   責務: [test_validate_settings_rejects_missing_keys_and_bad_model_id: 必須キーの欠落と不正なmodel_idを拒否することを確認する]
    #   処理: [ 1: 各必須キーを1つずつ除いた設定と空のmodel_idで例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_settings_rejects_missing_keys_and_bad_model_id(self) -> None:
        for key in ANIMETIMM_REGISTRATION.required_setting_keys:
            settings = self._valid_settings()
            del settings[key]
            with self.assertRaises(ValueError):
                validate_settings(settings)
        blank = self._valid_settings()
        blank[SETTING_MODEL_ID] = "   "
        with self.assertRaises(ValueError):
            validate_settings(blank)
        not_text = self._valid_settings()
        not_text[SETTING_MODEL_ID] = 3
        with self.assertRaises(ValueError):
            validate_settings(not_text)

    # {
    #   責務: [test_validate_settings_rejects_out_of_range_or_non_numeric_thresholds: 範囲外・非数値の閾値を拒否することを確認する]
    #   処理: [ 1: 負値・1超過・NaN・bool・文字列の閾値で例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_settings_rejects_out_of_range_or_non_numeric_thresholds(self) -> None:
        for bad in (-0.1, 1.5, float("nan"), True, "0.5"):
            settings = self._valid_settings()
            settings[SETTING_CHARACTER_THRESHOLD] = bad
            with self.assertRaises(ValueError):
                validate_settings(settings)

    # {
    #   責務: [test_normalize_backend_result_applies_settings_thresholds_per_category: 設定の閾値で3カテゴリを絞り正規化することを確認する]
    #   処理: [ 1: 生の出力と設定を渡し、カテゴリ順・正規化名・閾値適用の結果を期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_backend_result_applies_settings_thresholds_per_category(self) -> None:
        tags = normalize_backend_result(
            {
                CATEGORY_RATING: [("safe", 0.9), ("explicit", 0.01)],
                CATEGORY_CHARACTER: [("sample_character", 0.9), ("weak", 0.5)],
                CATEGORY_GENERAL: [("blue_sky", 0.4), ("1girl", 0.95), ("low", 0.1)],
            },
            self._valid_settings(),
        )
        self.assertEqual(
            [(tag.category, tag.name) for tag in tags],
            [
                (CATEGORY_GENERAL, "1girl"),
                (CATEGORY_GENERAL, "blue sky"),
                (CATEGORY_CHARACTER, "sample character"),
                (CATEGORY_RATING, "safe"),
                (CATEGORY_RATING, "explicit"),
            ],
        )

    # {
    #   責務: [test_normalize_backend_result_propagates_settings_errors: 設定の不備が結果正規化でも拒否されることを確認する]
    #   処理: [ 1: 必須キーを欠いた設定で正規化を呼び、ValueErrorになることを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_backend_result_propagates_settings_errors(self) -> None:
        settings = self._valid_settings()
        del settings[SETTING_RATING_THRESHOLD]
        with self.assertRaises(ValueError):
            normalize_backend_result({CATEGORY_GENERAL: [("1girl", 0.9)]}, settings)


if __name__ == "__main__":
    unittest.main()
