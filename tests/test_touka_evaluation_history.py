from __future__ import annotations

import json
import unittest

from scripts.backend.touka_evaluation_history import (
    EvaluationHistory,
    EvaluationRecord,
    difficulty_band,
    mean_iteration_gains,
    summarize,
)


# {
#   責務: [make_record: テスト用の評価記録を作る]
#   処理: [1: 既定値の記録項目を用意する, 2: 指定された項目で上書きする, 3: EvaluationRecordを作る]
#   引数: [overrides: 上書きする項目のdict]
#   戻り値: [EvaluationRecord: テスト用の記録]
# }
def make_record(**overrides) -> EvaluationRecord:
    values = {
        "record_id": "r1",
        "input_key": "input-a",
        "input_difficulty": 0.2,
        "generator": "gen-a",
        "backend": "backend-a",
        "parameters": {"steps": 20, "cfg": 5.0},
        "candidate_count": 8,
        "iterations": 2,
        "top1_quality": 0.6,
        "top3_good_rate": 0.5,
        "top5_good_rate": 0.8,
        "best_of_n_quality": 0.9,
        "failed": False,
        "runtime_seconds": 10.0,
        "vram_mb": 4096.0,
        "iteration_gains": (0.1, 0.02),
    }
    values.update(overrides)
    return EvaluationRecord(**values)


# {
#   責務: [EvaluationHistoryTests: 評価履歴の記録・追記・保存・集計を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class EvaluationHistoryTests(unittest.TestCase):
    # {
    #   責務: [test_append_returns_new_history: 追記が元の履歴を変えず新しい履歴を返すことを検証する]
    #   処理: [1: 空の履歴に記録を追記する, 2: 元の履歴が空のままか確認する, 3: 新しい履歴の件数を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_append_returns_new_history(self):
        base = EvaluationHistory()
        updated = base.append(make_record())
        self.assertEqual(len(base), 0)
        self.assertEqual(len(updated), 1)

    # {
    #   責務: [test_append_rejects_duplicate_record_id: 同じrecord_idの追記を拒否することを検証する]
    #   処理: [1: 記録を1件追記する, 2: 同じrecord_idを追記してValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_append_rejects_duplicate_record_id(self):
        history = EvaluationHistory().append(make_record())
        with self.assertRaises(ValueError):
            history.append(make_record())

    # {
    #   責務: [test_parameters_are_normalized_and_readable: parametersが名前順に正規化され名前で読めることを検証する]
    #   処理: [1: dictで記録を作る, 2: parametersが名前順の組になるか確認する, 3: 名前で値を取り出す]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parameters_are_normalized_and_readable(self):
        record = make_record()
        self.assertEqual(record.parameters, (("cfg", 5.0), ("steps", 20)))
        self.assertEqual(record.parameter("steps"), 20)
        self.assertIsNone(record.parameter("missing"))

    # {
    #   責務: [test_invalid_values_are_rejected: 範囲外や空の値を拒否することを検証する]
    #   処理: [1: 入力難易度の範囲外を確認する, 2: 空の識別子を確認する, 3: 負の実行時間を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_invalid_values_are_rejected(self):
        with self.assertRaises(ValueError):
            make_record(input_difficulty=1.5)
        with self.assertRaises(ValueError):
            make_record(generator=" ")
        with self.assertRaises(ValueError):
            make_record(runtime_seconds=-1.0)
        with self.assertRaises(ValueError):
            make_record(top1_quality=float("nan"))

    # {
    #   責務: [test_mutable_parameter_values_are_rejected: 可変な探索パラメータ値を拒否し、保存済みの記録が外から変わらないことを検証する]
    #   処理: [1: list値を含むparametersで記録を作ろうとする, 2: ValueErrorになるか確認する, 3: tuple値は受け入れて変更不可のままか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_mutable_parameter_values_are_rejected(self):
        with self.assertRaises(ValueError):
            make_record(parameters={"tags": ["a"]})
        with self.assertRaises(ValueError):
            make_record(parameters={"opts": {"x": 1}})
        record = make_record(parameters={"sizes": (512, 768)})
        self.assertEqual(record.parameter("sizes"), (512, 768))

    # {
    #   責務: [test_non_finite_iteration_gains_are_rejected: 有限でない反復改善量を拒否することを検証する]
    #   処理: [1: NaN・正の無限大・負の無限大を含むiteration_gainsで記録を作ろうとする, 2: いずれもValueErrorになるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_non_finite_iteration_gains_are_rejected(self):
        for gain in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(gain=gain):
                with self.assertRaises(ValueError):
                    make_record(iteration_gains=(0.1, gain))

    # {
    #   責務: [test_non_finite_parameter_values_are_rejected: NaN・無限大の探索パラメータ（ネストしたtupleの中も含む）を生成時に拒否することを検証する]
    #   処理: [1: 直接の値とネストしたtupleの中にNaN・無限大を入れて記録を作ろうとする, 2: いずれもValueErrorになるか確認する, 3: 有限の数のtupleは受理され、JSON保存できることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_non_finite_parameter_values_are_rejected(self):
        bad_values = (
            float("nan"),
            float("inf"),
            float("-inf"),
            (1.0, float("nan")),
            ((float("-inf"),),),
        )
        for value in bad_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    make_record(parameters={"x": value})
        record = make_record(parameters={"x": ((1.0, 2.0),)})
        json.dumps(record.to_dict(), allow_nan=False)

    # {
    #   責務: [test_duplicate_tuple_parameter_names_are_rejected: タプルで名前が重複した探索パラメータを生成時に拒否することを検証する]
    #   処理: [1: 同じ名前を2回含むタプルのparametersで記録を作ろうとする, 2: ValueErrorになり、メッセージに重複した名前が含まれるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_duplicate_tuple_parameter_names_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "重複した名前.*steps"):
            make_record(parameters=(("steps", 20), ("steps", 40)))

    # {
    #   責務: [test_unique_tuple_parameter_names_are_accepted: 名前が重複しないタプルのparametersは従来どおり受理されることを検証する]
    #   処理: [1: 名前が異なるタプルのparametersで記録を作る, 2: 値が参照でき、辞書往復後も同じ記録になるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unique_tuple_parameter_names_are_accepted(self):
        record = make_record(parameters=(("cfg", 5.0), ("steps", 20)))
        self.assertEqual(record.parameter("steps"), 20)
        self.assertEqual(record.parameter("cfg"), 5.0)
        self.assertEqual(EvaluationRecord.from_dict(record.to_dict()), record)

    # {
    #   責務: [test_dict_round_trip_keeps_records: 保存用の辞書へ変換して復元しても記録が変わらないことを検証する]
    #   処理: [1: 記録を追記して辞書の列にする, 2: 辞書の列から履歴を復元する, 3: 復元前後の記録が等しいか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dict_round_trip_keeps_records(self):
        history = EvaluationHistory().append(make_record()).append(make_record(record_id="r2"))
        restored = EvaluationHistory.from_dicts(history.to_dicts())
        self.assertEqual(restored, history)

    # {
    #   責務: [test_tuple_parameter_survives_json_round_trip: tupleの探索パラメータがJSON往復後も復元できることを検証する]
    #   処理: [1: tupleを含む記録を追記する, 2: to_dicts・json.dumps・json.loadsを通す, 3: from_dictsで復元し記録と値が等しいか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_tuple_parameter_survives_json_round_trip(self):
        history = EvaluationHistory().append(
            make_record(parameters={"sizes": (512, 768), "steps": 20})
        )
        decoded = json.loads(json.dumps(history.to_dicts()))
        restored = EvaluationHistory.from_dicts(decoded)
        self.assertEqual(restored, history)
        self.assertEqual(restored.records[0].parameter("sizes"), (512, 768))

    # {
    #   責務: [test_nested_tuple_parameter_survives_json_round_trip: 入れ子のtupleもJSON往復後にtupleへ戻ることを検証する]
    #   処理: [1: 入れ子のtupleを含む記録を作る, 2: JSON往復で復元する, 3: 入れ子の値がtupleのまま等しいか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_tuple_parameter_survives_json_round_trip(self):
        record = make_record(parameters={"grid": ((1, 2), (3, (4, 5)))})
        restored = EvaluationRecord.from_dict(json.loads(json.dumps(record.to_dict())))
        self.assertEqual(restored, record)
        self.assertEqual(restored.parameter("grid"), ((1, 2), (3, (4, 5))))

    # {
    #   責務: [test_dict_parameter_still_rejected_after_json_round_trip: JSON往復後もdictの探索パラメータは拒否されたままであることを検証する]
    #   処理: [1: dictを含む保存データを作る, 2: JSON往復後にfrom_dictでValueErrorになるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dict_parameter_still_rejected_after_json_round_trip(self):
        row = json.loads(json.dumps(make_record().to_dict()))
        row["parameters"] = {"opts": {"x": 1}}
        with self.assertRaises(ValueError):
            EvaluationRecord.from_dict(row)

    # {
    #   責務: [test_from_dict_rejects_unknown_schema: 版が違う保存データを拒否することを検証する]
    #   処理: [1: 版の印を書き換えた辞書を作る, 2: 復元してValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_dict_rejects_unknown_schema(self):
        row = make_record().to_dict()
        row["schema"] = "unknown"
        with self.assertRaises(ValueError):
            EvaluationRecord.from_dict(row)

    # {
    #   責務: [test_summarize_groups_by_generator_and_excludes_failures: generator別の集計で失敗を平均から除くことを検証する]
    #   処理: [1: 成功と失敗の記録を追記する, 2: generator別に集計する, 3: 件数・失敗率・Top-1平均を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_summarize_groups_by_generator_and_excludes_failures(self):
        history = (
            EvaluationHistory()
            .append(make_record(record_id="a", top1_quality=0.4))
            .append(make_record(record_id="b", top1_quality=0.8))
            .append(make_record(record_id="c", top1_quality=0.0, failed=True))
            .append(make_record(record_id="d", generator="gen-b"))
        )
        stats = summarize(history, lambda record: record.generator)
        self.assertEqual(list(stats), ["gen-a", "gen-b"])
        self.assertEqual(stats["gen-a"].count, 3)
        self.assertEqual(stats["gen-a"].success_count, 2)
        self.assertAlmostEqual(stats["gen-a"].failure_rate, 1 / 3)
        self.assertAlmostEqual(stats["gen-a"].top1_quality_mean, 0.6)

    # {
    #   責務: [test_summarize_same_input_compares_settings: 同一入力の探索設定を比較できることを検証する]
    #   処理: [1: 別の入力の記録を混ぜる, 2: 同一入力だけに絞ってparameter別に集計する, 3: 別入力の記録が混ざらないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_summarize_same_input_compares_settings(self):
        history = (
            EvaluationHistory()
            .append(make_record(record_id="a", parameters={"steps": 20}, top1_quality=0.5))
            .append(make_record(record_id="b", parameters={"steps": 40}, top1_quality=0.9))
            .append(make_record(record_id="c", input_key="other", parameters={"steps": 20}))
        )
        stats = summarize(history, lambda r: r.parameter("steps"), input_key="input-a")
        self.assertEqual(stats[20].count, 1)
        self.assertEqual(stats[40].count, 1)
        self.assertAlmostEqual(stats[40].top1_quality_mean, 0.9)

    # {
    #   責務: [test_difficulty_band_splits_three_levels: 入力難易度が易・中・難に分かれることを検証する]
    #   処理: [1: 3つの難易度の記録を作る, 2: 各区分を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_difficulty_band_splits_three_levels(self):
        self.assertEqual(difficulty_band(make_record(input_difficulty=0.1)), "easy")
        self.assertEqual(difficulty_band(make_record(input_difficulty=0.5)), "medium")
        self.assertEqual(difficulty_band(make_record(input_difficulty=0.9)), "hard")

    # {
    #   責務: [test_mean_iteration_gains_per_index: 反復番号ごとの平均改善量を成功記録から求めることを検証する]
    #   処理: [1: 反復回数の違う成功記録と失敗記録を追記する, 2: 反復番号ごとの平均を求める, 3: 失敗記録が除かれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_mean_iteration_gains_per_index(self):
        history = (
            EvaluationHistory()
            .append(make_record(record_id="a", iteration_gains=(0.2, 0.1)))
            .append(make_record(record_id="b", iteration_gains=(0.4,)))
            .append(make_record(record_id="c", iteration_gains=(9.0,), failed=True))
        )
        gains = mean_iteration_gains(history)
        self.assertEqual(len(gains), 2)
        self.assertAlmostEqual(gains[0], 0.3)
        self.assertAlmostEqual(gains[1], 0.1)


if __name__ == "__main__":
    unittest.main()
