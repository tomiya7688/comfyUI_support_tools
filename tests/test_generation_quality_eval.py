from __future__ import annotations

import math
import unittest

from comfyui_support_tools.shared.generation_quality_eval import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    DEFAULT_THRESHOLDS,
    METRIC_ARTIFACT_FREE,
    METRIC_COLOR_GAMUT,
    METRIC_SHARPNESS,
    UNSET_CONDITION_LABEL,
    VERDICT_FAIL,
    VERDICT_PASS,
    VERDICT_WARN,
    GenerationRecord,
    classify_metric,
    classify_record,
    confidence_level,
    find_high_risk_conditions,
    summarize_by_condition,
)


# {
# 責務: [ make_record: テスト用の生成記録を作る ]
# 処理: [ 1: 既定の指標と条件を用意する, 2: 指定された指標で上書きする, 3: GenerationRecordを作る ]
# 引数: [ image_id: 画像ID, metrics: 指標値の上書き（Noneなら既定のまま）, conditions: 生成条件 ]
# 戻り値: [ GenerationRecord: テスト用の生成記録 ]
# }
def make_record(
    image_id: str, metrics: dict[str, float] | None = None, **conditions
) -> GenerationRecord:
    base_metrics = {
        METRIC_SHARPNESS: 0.9,
        METRIC_COLOR_GAMUT: 0.9,
        METRIC_ARTIFACT_FREE: 0.9,
    }
    if metrics:
        base_metrics.update(metrics)
    return GenerationRecord(image_id=image_id, conditions=conditions, metrics=base_metrics)


# {
# 責務: [ ClassifyMetricTest: classify_metricの分類規則を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 既定閾値での分類を確認する, 2: 境界値と例外を確認する ]
# }
class ClassifyMetricTest(unittest.TestCase):
    # {
    # 責務: [ test_default_thresholds_split_pass_warn_fail: 既定閾値でpass・warn・failに分かれることを確認する ]
    # 処理: [ 1: 高い値がpassになることを確認する, 2: 中程度がwarnになることを確認する, 3: 低い値がfailになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_default_thresholds_split_pass_warn_fail(self) -> None:
        self.assertEqual(classify_metric(METRIC_SHARPNESS, 0.8), VERDICT_PASS)
        self.assertEqual(classify_metric(METRIC_SHARPNESS, 0.4), VERDICT_WARN)
        self.assertEqual(classify_metric(METRIC_SHARPNESS, 0.1), VERDICT_FAIL)

    # {
    # 責務: [ test_boundary_values_belong_to_the_better_verdict: 境界値が上位の判定になることを確認する ]
    # 処理: [ 1: warn_belowちょうどがpassになることを確認する, 2: fail_belowちょうどがwarnになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_boundary_values_belong_to_the_better_verdict(self) -> None:
        # warn_below ちょうどは pass、fail_below ちょうどは warn
        self.assertEqual(classify_metric(METRIC_COLOR_GAMUT, 0.6), VERDICT_PASS)
        self.assertEqual(classify_metric(METRIC_COLOR_GAMUT, 0.4), VERDICT_WARN)

    # {
    # 責務: [ test_custom_thresholds_override_defaults: 指定した閾値表が既定値より優先されることを確認する ]
    # 処理: [ 1: 独自閾値でwarnになることを確認する, 2: 独自閾値でfailになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_custom_thresholds_override_defaults(self) -> None:
        custom = {"custom": (0.9, 0.8)}
        self.assertEqual(classify_metric("custom", 0.85, custom), VERDICT_WARN)
        self.assertEqual(classify_metric("custom", 0.7, custom), VERDICT_FAIL)

    # {
    # 責務: [ test_missing_threshold_raises: 閾値が無い指標で例外になることを確認する ]
    # 処理: [ 1: 閾値表に無い指標で分類を呼ぶ, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_missing_threshold_raises(self) -> None:
        with self.assertRaises(ValueError):
            classify_metric("unknown", 0.5)

    # {
    # 責務: [ test_invalid_threshold_pair_raises: 不正な閾値組で例外になることを確認する ]
    # 処理: [ 1: fail_belowがwarn_belowより大きい場合を確認する, 2: 範囲外の閾値を確認する, 3: NaNの閾値を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_threshold_pair_raises(self) -> None:
        with self.assertRaises(ValueError):
            classify_metric("custom", 0.5, {"custom": (0.3, 0.6)})
        with self.assertRaises(ValueError):
            classify_metric("custom", 0.5, {"custom": (1.5, 0.2)})
        with self.assertRaises(ValueError):
            classify_metric("custom", 0.5, {"custom": (math.nan, 0.2)})

    # {
    # 責務: [ test_invalid_value_raises: 不正な指標値で例外になることを確認する ]
    # 処理: [ 1: bool・文字列・None・非有限値・範囲外の値を順に渡す, 2: 各値でValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_value_raises(self) -> None:
        for bad in (True, "0.5", None, math.nan, math.inf, -0.1, 1.1):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    classify_metric(METRIC_SHARPNESS, bad)


# {
# 責務: [ GenerationRecordTest: GenerationRecordの入力検証を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 空のimage_idと空の指標を拒否することを確認する, 2: 不正な指標値を拒否することを確認する, 3: 入力のコピーが保持されることを確認する ]
# }
class GenerationRecordTest(unittest.TestCase):
    # {
    # 責務: [ test_empty_image_id_raises: 空のimage_idで例外になることを確認する ]
    # 処理: [ 1: 空文字のimage_idで生成する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_image_id_raises(self) -> None:
        with self.assertRaises(ValueError):
            GenerationRecord(image_id="", conditions={}, metrics={METRIC_SHARPNESS: 0.5})

    # {
    # 責務: [ test_empty_metrics_raises: 指標が無い記録で例外になることを確認する ]
    # 処理: [ 1: 空の指標で生成する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_metrics_raises(self) -> None:
        with self.assertRaises(ValueError):
            GenerationRecord(image_id="a", conditions={}, metrics={})

    # {
    # 責務: [ test_invalid_metric_value_raises: 範囲外の指標値で例外になることを確認する ]
    # 処理: [ 1: 1を超える指標値で生成する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_metric_value_raises(self) -> None:
        with self.assertRaises(ValueError):
            GenerationRecord(image_id="a", conditions={}, metrics={METRIC_SHARPNESS: 2.0})

    # {
    # 責務: [ test_input_mapping_is_copied: 生成後に入力の辞書を変更しても記録が変わらないことを確認する ]
    # 処理: [ 1: 条件辞書で記録を作る, 2: 元の辞書を書き換える, 3: 記録の値が変わらないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_input_mapping_is_copied(self) -> None:
        conditions = {"seed": 1}
        record = GenerationRecord(
            image_id="a", conditions=conditions, metrics={METRIC_SHARPNESS: 0.5}
        )
        conditions["seed"] = 2
        self.assertEqual(record.conditions["seed"], 1)


# {
# 責務: [ ClassifyRecordTest: classify_recordの画像単位の総合判定を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 最も重い指標が総合判定になることを確認する, 2: 1件のfailで画像全体がfailになることを確認する, 3: 閾値が無い指標で例外になることを確認する ]
# }
class ClassifyRecordTest(unittest.TestCase):
    # {
    # 責務: [ test_worst_metric_decides_image_verdict: 最も重い指標判定が画像全体の判定になることを確認する ]
    # 処理: [ 1: 1指標だけwarnの記録を分類する, 2: 総合判定がwarnになることを確認する, 3: 指標ごとの判定を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_worst_metric_decides_image_verdict(self) -> None:
        record = make_record("img-1", {METRIC_ARTIFACT_FREE: 0.6})
        result = classify_record(record)
        self.assertEqual(result.image_id, "img-1")
        self.assertEqual(result.verdict, VERDICT_WARN)
        self.assertEqual(result.metric_verdicts[METRIC_ARTIFACT_FREE], VERDICT_WARN)
        self.assertEqual(result.metric_verdicts[METRIC_SHARPNESS], VERDICT_PASS)

    # {
    # 責務: [ test_any_fail_makes_image_fail: 1指標でもfailなら画像全体がfailになることを確認する ]
    # 処理: [ 1: failとwarnが混在する記録を分類する, 2: 総合判定がfailになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_any_fail_makes_image_fail(self) -> None:
        record = make_record("img-2", {METRIC_SHARPNESS: 0.1, METRIC_ARTIFACT_FREE: 0.6})
        self.assertEqual(classify_record(record).verdict, VERDICT_FAIL)

    # {
    # 責務: [ test_missing_threshold_for_metric_raises: 閾値表に無い指標を含む記録で例外になることを確認する ]
    # 処理: [ 1: 既定閾値に無い指標の記録を分類する, 2: ValueErrorになることを確認する, 3: 閾値表に追加すると分類できることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_missing_threshold_for_metric_raises(self) -> None:
        record = make_record("img-3", {"novel_metric": 0.5})
        # 既定の閾値表には novel_metric が無いので例外になる
        with self.assertRaises(ValueError):
            classify_record(record)
        # 閾値表に追加すれば分類できる
        custom = {**DEFAULT_THRESHOLDS, "novel_metric": (0.6, 0.4)}
        self.assertEqual(classify_record(record, custom).verdict, VERDICT_WARN)


# {
# 責務: [ ConfidenceTest: サンプル数から信頼度ラベルが決まることを検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 境界前後のサンプル数で信頼度を確認する ]
# }
class ConfidenceTest(unittest.TestCase):
    # {
    # 責務: [ test_confidence_levels_by_sample_count: サンプル数ごとの信頼度ラベルを確認する ]
    # 処理: [ 1: 少数・中程度・十分の境界値で信頼度を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_confidence_levels_by_sample_count(self) -> None:
        self.assertEqual(confidence_level(1), CONFIDENCE_LOW)
        self.assertEqual(confidence_level(9), CONFIDENCE_LOW)
        self.assertEqual(confidence_level(10), CONFIDENCE_MEDIUM)
        self.assertEqual(confidence_level(29), CONFIDENCE_MEDIUM)
        self.assertEqual(confidence_level(30), CONFIDENCE_HIGH)


# {
# 責務: [ SummarizeByConditionTest: 生成条件ごとの集計を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 件数と破綻率を確認する, 2: Wilson区間の範囲を確認する, 3: 全passと空入力を確認する ]
# }
class SummarizeByConditionTest(unittest.TestCase):
    # {
    # 責務: [ setUp: 集計用の判定結果を用意する ]
    # 処理: [ 1: steps=20・30・未設定の生成記録を作る, 2: 画像ごとに分類して保持する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def setUp(self) -> None:
        records = [
            make_record("a", {METRIC_SHARPNESS: 0.1}, steps=20),
            make_record("b", steps=20),
            make_record("c", {METRIC_COLOR_GAMUT: 0.5}, steps=20),
            make_record("d", {METRIC_SHARPNESS: 0.4}, steps=30),
            make_record("e"),
        ]
        self.results = [classify_record(record) for record in records]

    # {
    # 責務: [ test_counts_and_rates_per_condition_value: 条件値ごとの件数と破綻率を確認する ]
    # 処理: [ 1: 条件値の一覧を確認する, 2: steps=20の件数と破綻率を確認する, 3: steps=30の件数を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_counts_and_rates_per_condition_value(self) -> None:
        summaries = {s.condition_label: s for s in summarize_by_condition(self.results, "steps")}
        self.assertEqual(set(summaries), {"20", "30", UNSET_CONDITION_LABEL})

        steps20 = summaries["20"]
        self.assertEqual(steps20.sample_count, 3)
        self.assertEqual(steps20.pass_count, 1)
        self.assertEqual(steps20.warn_count, 1)
        self.assertEqual(steps20.fail_count, 1)
        self.assertAlmostEqual(steps20.fail_rate, 1 / 3)
        self.assertEqual(steps20.confidence, CONFIDENCE_LOW)
        self.assertEqual(steps20.condition_key, "steps")

        steps30 = summaries["30"]
        self.assertEqual(steps30.warn_count, 1)
        self.assertEqual(steps30.fail_count, 0)

    # {
    # 責務: [ test_wilson_interval_contains_rate_and_stays_in_range: Wilson区間が破綻率を含み0〜1に収まることを確認する ]
    # 処理: [ 1: 先頭の条件の区間を取得する, 2: 下限と上限が破綻率を挟むことを確認する, 3: 区間が0〜1に収まることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_wilson_interval_contains_rate_and_stays_in_range(self) -> None:
        summary = summarize_by_condition(self.results, "steps")[0]
        self.assertLessEqual(summary.fail_rate_low, summary.fail_rate)
        self.assertGreaterEqual(summary.fail_rate_high, summary.fail_rate)
        self.assertGreaterEqual(summary.fail_rate_low, 0.0)
        self.assertLessEqual(summary.fail_rate_high, 1.0)

    # {
    # 責務: [ test_all_pass_gives_zero_failure_rate: 全件passの条件で破綻率が0になることを確認する ]
    # 処理: [ 1: 全件passの記録を分類して集計する, 2: 破綻率と区間下限が0になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_all_pass_gives_zero_failure_rate(self) -> None:
        results = [classify_record(make_record(f"x{i}", seed=i)) for i in range(3)]
        summary = summarize_by_condition(results, "seed")[0]
        self.assertEqual(summary.fail_rate, 0.0)
        self.assertEqual(summary.fail_rate_low, 0.0)

    # {
    # 責務: [ test_empty_results_return_empty_tuple: 判定結果が空なら空の集計を返すことを確認する ]
    # 処理: [ 1: 空の判定結果を集計する, 2: 空のtupleが返ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_results_return_empty_tuple(self) -> None:
        self.assertEqual(summarize_by_condition([], "steps"), ())


# {
# 責務: [ FindHighRiskConditionsTest: 高リスク条件の抽出規則を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: サンプル数と破綻率の条件で抽出と並び順を確認する, 2: 該当なしを確認する, 3: 不正な引数を確認する ]
# }
class FindHighRiskConditionsTest(unittest.TestCase):
    # {
    # 責務: [ test_selects_enough_samples_and_high_fail_rate_sorted: 十分なサンプルと高い破綻率の条件だけを高い順に抽出することを確認する ]
    # 処理: [ 1: 破綻率0.4と0.3の条件とサンプル不足の条件を作る, 2: 集計して高リスク条件を抽出する, 3: 破綻率の高い順になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_selects_enough_samples_and_high_fail_rate_sorted(self) -> None:
        records = []
        # steps=20: 10件中4件fail（破綻率0.4）
        for i in range(10):
            metrics = {METRIC_SHARPNESS: 0.1} if i < 4 else {}
            records.append(make_record(f"s20-{i}", metrics, steps=20))
        # steps=30: 10件中3件fail（破綻率0.3）
        for i in range(10):
            metrics = {METRIC_SHARPNESS: 0.1} if i < 3 else {}
            records.append(make_record(f"s30-{i}", metrics, steps=30))
        # steps=40: 破綻率は高いがサンプルが不足
        records.append(make_record("s40", {METRIC_SHARPNESS: 0.1}, steps=40))

        results = [classify_record(record) for record in records]
        summaries = summarize_by_condition(results, "steps")
        risky = find_high_risk_conditions(summaries)
        self.assertEqual([s.condition_label for s in risky], ["20", "30"])

    # {
    # 責務: [ test_no_risky_condition_returns_empty: 高リスク条件が無ければ空を返すことを確認する ]
    # 処理: [ 1: 全件passの条件を集計する, 2: 高リスク抽出が空になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_no_risky_condition_returns_empty(self) -> None:
        results = [classify_record(make_record(f"p{i}", seed=1)) for i in range(12)]
        summaries = summarize_by_condition(results, "seed")
        self.assertEqual(find_high_risk_conditions(summaries), ())

    # {
    # 責務: [ test_invalid_arguments_raise: 不正な抽出条件で例外になることを確認する ]
    # 処理: [ 1: 最小サンプル数が0の場合を確認する, 2: boolの最小サンプル数を確認する, 3: 破綻率閾値が範囲外の場合を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_arguments_raise(self) -> None:
        with self.assertRaises(ValueError):
            find_high_risk_conditions((), min_samples=0)
        with self.assertRaises(ValueError):
            find_high_risk_conditions((), min_samples=True)
        with self.assertRaises(ValueError):
            find_high_risk_conditions((), fail_rate_threshold=1.5)


if __name__ == "__main__":
    unittest.main()
