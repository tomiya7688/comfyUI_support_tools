from __future__ import annotations

import unittest

from comfyui_support_tools.shared.lora_training_advice.advice import (
    build_resolved_profile,
    build_training_advice,
)
from comfyui_support_tools.shared.lora_training_advice.dataset_risk import (
    DatasetSummary,
    RiskKind,
    assess_dataset,
)
from comfyui_support_tools.shared.lora_training_advice.strategy_resolver import (
    STRATEGY_LARGE_SET,
    STRATEGY_SMALL_SET,
    STRATEGY_STANDARD,
    TrainingMode,
    TrainingOptions,
    recommend_strategy,
    resolve_training_profile,
)


# {
#   責務: [_clean_summary: リスクが1件も出ない基準のデータセット集計値を作る]
#   処理: [
#     1: 基準の集計値を作る
#     2: 引数で指定された項目を上書きする
#     3: DatasetSummary を組み立てて返す
#   ]
#   引数: [changes: 基準の集計値から上書きする項目名と値]
#   戻り値: [DatasetSummary]
# }
def _clean_summary(**changes: object) -> DatasetSummary:
    base: dict[str, object] = {
        "image_count": 100,
        "duplicate_count": 0,
        "target_type": "character",
        "model_family": "sdxl",
        "median_short_side": 1024,
        "caption_missing_count": 0,
        "background_leak_ratio": 0.0,
        "diversity_score": 0.9,
        "class_counts": {"a": 50, "b": 50},
    }
    base.update(changes)
    return DatasetSummary(**base)  # type: ignore[arg-type]


# {
#   責務: [DatasetRiskTests: データ検査の阻止エラーと各リスクの閾値判定を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class DatasetRiskTests(unittest.TestCase):
    # {
    #   責務: [test_clean_dataset_has_no_risk: 閾値を超える項目が無ければリスクが出ないことを確認する]
    #   処理: [
    #     1: 基準のデータセットを検査する
    #     2: 阻止エラーもリスクも無いことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_clean_dataset_has_no_risk(self) -> None:
        assessment = assess_dataset(_clean_summary())
        self.assertFalse(assessment.is_blocked)
        self.assertEqual(assessment.risks, ())

    # {
    #   責務: [test_effective_count_excludes_duplicates: 有効枚数が重複を除いた値になることを確認する]
    #   処理: [
    #     1: 画像20枚のうち重複5枚のデータを作る
    #     2: 有効枚数が15枚であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_effective_count_excludes_duplicates(self) -> None:
        self.assertEqual(
            _clean_summary(image_count=20, duplicate_count=5).effective_sample_count, 15
        )

    # {
    #   責務: [test_zero_images_is_blocking_error: 画像が0枚なら阻止エラーになりリスク判定を行わないことを確認する]
    #   処理: [
    #     1: 画像0枚のデータを検査する
    #     2: 阻止エラーが1件で、リスクが空であることを確認する
    #     3: 推奨戦略が作られず、学習設定の確定が ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_zero_images_is_blocking_error(self) -> None:
        summary = DatasetSummary(image_count=0)
        assessment = assess_dataset(summary)
        self.assertTrue(assessment.is_blocked)
        self.assertEqual(len(assessment.blocking_errors), 1)
        self.assertEqual(assessment.risks, ())
        advice = build_training_advice(summary)
        self.assertIsNone(advice.recommendation)
        with self.assertRaises(ValueError):
            build_resolved_profile(advice, TrainingMode.AUTO)

    # {
    #   責務: [test_each_risk_triggers_at_threshold: 8種のリスクが閾値の境界で正しく出ることを確認する]
    #   処理: [
    #     1: 各リスクを発生させる入力を作る
    #     2: 該当するリスクが含まれることを確認する
    #     3: 閾値に届かない値では該当リスクが出ず、閾値に達した値では出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_each_risk_triggers_at_threshold(self) -> None:
        cases = {
            RiskKind.OVERFITTING: (_clean_summary(image_count=20), _clean_summary(image_count=19)),
            RiskKind.UNDERFITTING: (
                _clean_summary(image_count=1000),
                _clean_summary(image_count=1001),
            ),
            RiskKind.BACKGROUND_LEAKAGE: (
                _clean_summary(background_leak_ratio=0.29),
                _clean_summary(background_leak_ratio=0.3),
            ),
            RiskKind.INSUFFICIENT_DIVERSITY: (
                _clean_summary(diversity_score=0.4),
                _clean_summary(diversity_score=0.39),
            ),
            RiskKind.DUPLICATE_DOMINANCE: (
                _clean_summary(duplicate_count=29),
                _clean_summary(duplicate_count=30),
            ),
            RiskKind.CAPTION_QUALITY: (
                _clean_summary(caption_missing_count=9),
                _clean_summary(caption_missing_count=10),
            ),
            RiskKind.INSUFFICIENT_RESOLUTION: (
                _clean_summary(model_family="sdxl", median_short_side=1024),
                _clean_summary(model_family="sdxl", median_short_side=1023),
            ),
            RiskKind.CLASS_IMBALANCE: (
                _clean_summary(class_counts={"a": 79, "b": 21}),
                _clean_summary(class_counts={"a": 80, "b": 20}),
            ),
        }
        for kind, (safe, risky) in cases.items():
            with self.subTest(kind=kind):
                self.assertNotIn(kind, {r.kind for r in assess_dataset(safe).risks})
                self.assertIn(kind, {r.kind for r in assess_dataset(risky).risks})

    # {
    #   責務: [test_unknown_family_uses_default_resolution: 系統が不明な時に既定解像度の不足を判定することを確認する]
    #   処理: [
    #     1: 系統不明で短辺500pxのデータを検査する
    #     2: 既定の512pxに届かないとして解像度リスクが出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_family_uses_default_resolution(self) -> None:
        assessment = assess_dataset(_clean_summary(model_family="unknown", median_short_side=500))
        self.assertIn(RiskKind.INSUFFICIENT_RESOLUTION, {r.kind for r in assessment.risks})

    # {
    #   責務: [test_invalid_values_are_rejected: 範囲外や整合しない集計値を ValueError にすることを確認する]
    #   処理: [
    #     1: 負の枚数、重複の超過、範囲外の比率、bool の枚数を順に作る
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_values_are_rejected(self) -> None:
        invalid = (
            {"image_count": -1},
            {"image_count": True},
            {"image_count": 5, "duplicate_count": 6},
            {"image_count": 5, "background_leak_ratio": 1.5},
            {"image_count": 5, "diversity_score": float("nan")},
            {"image_count": 5, "median_short_side": 0},
        )
        for changes in invalid:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    DatasetSummary(**changes)  # type: ignore[arg-type]


# {
#   責務: [StrategyResolverTests: 戦略推奨と Auto / Manual / Advanced の上書き解決を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class StrategyResolverTests(unittest.TestCase):
    # {
    #   責務: [test_strategy_follows_effective_count: 有効枚数の区分ごとに推奨戦略が決まることを確認する]
    #   処理: [
    #     1: 少数・標準・多数の各枚数で推奨を作る
    #     2: 戦略名が区分ごとに一致することを確認する
    #     3: 推奨理由が空でないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_strategy_follows_effective_count(self) -> None:
        self.assertEqual(
            recommend_strategy(_clean_summary(image_count=19)).strategy, STRATEGY_SMALL_SET
        )
        self.assertEqual(
            recommend_strategy(_clean_summary(image_count=20)).strategy, STRATEGY_STANDARD
        )
        self.assertEqual(
            recommend_strategy(_clean_summary(image_count=1000)).strategy, STRATEGY_STANDARD
        )
        recommendation = recommend_strategy(_clean_summary(image_count=1001))
        self.assertEqual(recommendation.strategy, STRATEGY_LARGE_SET)
        self.assertTrue(recommendation.reasons)

    # {
    #   責務: [test_resolution_from_family: 系統ごとの推奨解像度と既定値を確認する]
    #   処理: [
    #     1: sd1.5 の推奨解像度が512pxであることを確認する
    #     2: sdxl の推奨解像度が1024pxであることを確認する
    #     3: 未知の系統が既定の512pxになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resolution_from_family(self) -> None:
        self.assertEqual(
            recommend_strategy(_clean_summary(model_family="sd1.5")).options.resolution, 512
        )
        self.assertEqual(
            recommend_strategy(_clean_summary(model_family="sdxl")).options.resolution, 1024
        )
        self.assertEqual(
            recommend_strategy(_clean_summary(model_family="unknown")).options.resolution, 512
        )

    # {
    #   責務: [test_auto_adopts_recommendation_without_override: Auto が推奨設定をそのまま採用することを確認する]
    #   処理: [
    #     1: 推奨を作り Auto で解決する
    #     2: 設定が推奨と一致し、全項目の由来が auto であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_auto_adopts_recommendation_without_override(self) -> None:
        recommendation = recommend_strategy(_clean_summary())
        profile = resolve_training_profile(recommendation, TrainingMode.AUTO)
        self.assertEqual(profile.options, recommendation.options)
        self.assertTrue(all(source == "auto" for source in profile.sources.values()))

    # {
    #   責務: [test_auto_rejects_overrides: Auto で上書きを指定すると拒否されることを確認する]
    #   処理: [
    #     1: Auto で repeats を上書きする
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_auto_rejects_overrides(self) -> None:
        recommendation = recommend_strategy(_clean_summary())
        with self.assertRaises(ValueError):
            resolve_training_profile(recommendation, TrainingMode.AUTO, {"repeats": 3})

    # {
    #   責務: [test_manual_overrides_only_counts: Manual は回数だけを上書きでき、由来が manual になることを確認する]
    #   処理: [
    #     1: Manual で repeats を変更する
    #     2: repeats の由来が manual、他の項目が auto であることを確認する
    #     3: network_rank の上書きは拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_manual_overrides_only_counts(self) -> None:
        recommendation = recommend_strategy(_clean_summary())
        profile = resolve_training_profile(recommendation, "manual", {"repeats": 7})
        self.assertEqual(profile.options.repeats, 7)
        self.assertEqual(profile.sources["repeats"], "manual")
        self.assertEqual(profile.sources["network_rank"], "auto")
        with self.assertRaises(ValueError):
            resolve_training_profile(recommendation, TrainingMode.MANUAL, {"network_rank": 8})

    # {
    #   責務: [test_advanced_allows_all_fields: Advanced が全項目を上書きでき、範囲外の値を拒否することを確認する]
    #   処理: [
    #     1: Advanced で network_rank と resolution を変更する
    #     2: 変更後の値と由来 advanced を確認する
    #     3: 解像度が64の倍数でない値を ValueError にすることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_advanced_allows_all_fields(self) -> None:
        recommendation = recommend_strategy(_clean_summary())
        profile = resolve_training_profile(
            recommendation, TrainingMode.ADVANCED, {"network_rank": 8, "resolution": 768}
        )
        self.assertEqual(profile.options.network_rank, 8)
        self.assertEqual(profile.sources["resolution"], "advanced")
        with self.assertRaises(ValueError):
            resolve_training_profile(recommendation, TrainingMode.ADVANCED, {"resolution": 500})

    # {
    #   責務: [test_training_options_range_check: 学習設定の範囲外の値を ValueError にすることを確認する]
    #   処理: [
    #     1: 回数0、学習率0、学習率1超を順に作る
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_training_options_range_check(self) -> None:
        base = {
            "repeats": 1,
            "epochs": 1,
            "network_rank": 1,
            "learning_rate": 1e-4,
            "resolution": 512,
        }
        for changes in ({"repeats": 0}, {"learning_rate": 0.0}, {"learning_rate": 1.5}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    TrainingOptions(**{**base, **changes})  # type: ignore[arg-type]

    # {
    #   責務: [test_preview_rows_show_source_per_field: プレビュー行が項目順に値と由来を並べることを確認する]
    #   処理: [
    #     1: Manual で epochs を変更してプレビュー行を作る
    #     2: 行の項目名が OPTION_FIELDS の順であることを確認する
    #     3: epochs の行が変更後の値と manual の由来を持つことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_preview_rows_show_source_per_field(self) -> None:
        recommendation = recommend_strategy(_clean_summary())
        profile = resolve_training_profile(recommendation, TrainingMode.MANUAL, {"epochs": 12})
        rows = profile.preview_rows()
        self.assertEqual(
            [row[0] for row in rows],
            ["repeats", "epochs", "network_rank", "learning_rate", "resolution"],
        )
        self.assertEqual(rows[1], ("epochs", "12", "manual"))
        self.assertEqual(rows[3][1], "0.0001")


# {
#   責務: [TrainingAdviceFacadeTests: GUI が使う facade の結果（阻止エラー・リスク・推奨）を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class TrainingAdviceFacadeTests(unittest.TestCase):
    # {
    #   責務: [test_advice_separates_warning_and_blocking: 阻止エラーとリスク（warning）が別の一覧で返ることを確認する]
    #   処理: [
    #     1: 過学習の危険がある少数データを facade で検査する
    #     2: 阻止エラーが無く、推奨が作られることを確認する
    #     3: リスクに過学習が含まれ、阻止エラーには含まれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_advice_separates_warning_and_blocking(self) -> None:
        advice = build_training_advice(_clean_summary(image_count=10))
        self.assertFalse(advice.is_blocked)
        self.assertIsNotNone(advice.recommendation)
        self.assertIn(RiskKind.OVERFITTING, {r.kind for r in advice.risks})
        self.assertEqual(advice.blocking_errors, ())
        profile = build_resolved_profile(advice, TrainingMode.AUTO)
        self.assertEqual(profile.options, advice.recommendation.options)


if __name__ == "__main__":
    unittest.main()
