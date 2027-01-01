"""LoRA 学習設定の既定値提案と、組み合わせの矛盾検査を確かめる。学習・GPU・ファイル入出力は使わない。"""

import unittest

from comfyui_support_tools.shared.lora_training_defaults import (
    EPOCH_STEP_TOLERANCE_RATIO,
    HIGH_LEARNING_RATE_LORA,
    LOW_STEPS_THRESHOLD,
    check_cross_settings,
    propose_training_settings,
)
from scripts.backend.model_training_memory import required_training_bytes
from scripts.backend.model_training_plan import TrainingInputs, validate_inputs

GIB = 1024**3


# {
#   責務: [ProposeTrainingSettingsTest: propose_training_settings の既定値補完を確かめる]
#   フィールド: [なし（テストの入れ物で、状態を持たない）]
# }
class ProposeTrainingSettingsTest(unittest.TestCase):
    # {
    #   責務: [test_fills_missing_and_none_with_training_inputs_defaults: 欠けた項目と None に既定値が入ることを確かめる]
    #   処理: [1: steps を None・他を欠けたままで提案する, 2: 既定値が入ったことを確かめる, 3: 与えた値が残ることを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_fills_missing_and_none_with_training_inputs_defaults(self):
        proposal = propose_training_settings({"base_model": "m.safetensors", "steps": None})

        self.assertEqual(proposal["steps"], TrainingInputs.__dataclass_fields__["steps"].default)
        self.assertEqual(proposal["rank"], 16)
        self.assertEqual(proposal["learning_rate"], 1e-4)
        self.assertEqual(proposal["method"], "lora")
        self.assertTrue(proposal["use_8bit_optimizer"])
        self.assertEqual(proposal["base_model"], "m.safetensors")

    # {
    #   責務: [test_keeps_given_values_and_leaves_required_paths_absent: 与えた値を残し、既定値の無い保存先などは補わないことを確かめる]
    #   処理: [1: rank と learning_rate を与えて提案する, 2: 与えた値が残ることを確かめる, 3: base_model と data_dir が補われないことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_keeps_given_values_and_leaves_required_paths_absent(self):
        proposal = propose_training_settings({"rank": 4, "learning_rate": 5e-4})

        self.assertEqual(proposal["rank"], 4)
        self.assertEqual(proposal["learning_rate"], 5e-4)
        self.assertNotIn("base_model", proposal)
        self.assertNotIn("data_dir", proposal)

    # {
    #   責務: [test_does_not_mutate_input: 提案が元の辞書を変えないことを確かめる]
    #   処理: [1: 元の辞書を用意する, 2: 提案を作る, 3: 元の辞書が変わらないことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_does_not_mutate_input(self):
        source = {"rank": 8}
        propose_training_settings(source)

        self.assertEqual(source, {"rank": 8})


# {
#   責務: [CheckCrossSettingsTest: check_cross_settings の組み合わせ検査を確かめる]
#   フィールド: [なし（テストの入れ物で、状態を持たない）]
# }
class CheckCrossSettingsTest(unittest.TestCase):
    # {
    #   責務: [test_returns_validation_errors_unchanged_when_no_conflict: 矛盾が無ければ validate_inputs の結果をそのまま返すことを確かめる]
    #   処理: [1: 矛盾の無い設定と既存のエラーを渡す, 2: 結果がエラーと同じ一覧であることを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_returns_validation_errors_unchanged_when_no_conflict(self):
        errors = ["ステップ数は1以上にしてください"]

        self.assertEqual(
            check_cross_settings({"steps": 1000, "learning_rate": 1e-4}, errors), errors
        )

    # {
    #   責務: [test_flags_high_learning_rate_with_few_steps: 学習率が大きくステップ数が少ない矛盾を指摘することを確かめる]
    #   処理: [1: 閾値の学習率と閾値未満のステップ数を渡す, 2: 指摘が1件で学習率に触れることを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_flags_high_learning_rate_with_few_steps(self):
        issues = check_cross_settings(
            {
                "method": "lora",
                "learning_rate": HIGH_LEARNING_RATE_LORA,
                "steps": LOW_STEPS_THRESHOLD - 1,
            },
            [],
        )

        self.assertEqual(len(issues), 1)
        self.assertIn("学習率", issues[0])

    # {
    #   責務: [test_high_rate_with_enough_steps_is_fine: 学習率が大きくても閾値以上のステップ数なら指摘しないことを確かめる]
    #   処理: [1: 閾値の学習率と閾値のステップ数を渡す, 2: 指摘が無いことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_high_rate_with_enough_steps_is_fine(self):
        self.assertEqual(
            check_cross_settings(
                {"learning_rate": HIGH_LEARNING_RATE_LORA, "steps": LOW_STEPS_THRESHOLD}, []
            ),
            [],
        )

    # {
    #   責務: [test_rate_and_steps_rule_skipped_for_full_method: 全重みの学習では学習率とステップ数の検査を飛ばすことを確かめる]
    #   処理: [1: method を full にして大きい学習率と少ないステップ数を渡す, 2: 指摘が無いことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_rate_and_steps_rule_skipped_for_full_method(self):
        self.assertEqual(
            check_cross_settings({"method": "full", "learning_rate": 1e-2, "steps": 10}, []),
            [],
        )

    # {
    #   責務: [test_flags_epoch_and_steps_mismatch: エポック・画像数・batch_size から見込むステップ数と合わない時に指摘することを確かめる]
    #   処理: [1: 画像100枚・エポック10・batch 1 で steps を 500 にする, 2: 指摘が1件で見込みの 1000 を含むことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_flags_epoch_and_steps_mismatch(self):
        # 画像 100 枚・エポック 10・batch 1 なら見込みは 1000 ステップ
        issues = check_cross_settings(
            {"epochs": 10, "image_count": 100, "batch_size": 1, "steps": 500}, []
        )

        self.assertEqual(len(issues), 1)
        self.assertIn("1000", issues[0])

    # {
    #   責務: [test_epoch_and_steps_within_tolerance_is_fine: 許容割合以内のずれなら指摘しないことを確かめる]
    #   処理: [1: 見込みの許容割合の半分だけ多い steps を渡す, 2: 指摘が無いことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_epoch_and_steps_within_tolerance_is_fine(self):
        steps = round(1000 * (1 + EPOCH_STEP_TOLERANCE_RATIO / 2))

        self.assertEqual(
            check_cross_settings(
                {"epochs": 10, "image_count": 100, "batch_size": 1, "steps": steps}, []
            ),
            [],
        )

    # {
    #   責務: [test_epoch_check_skipped_without_image_count: 画像数が無ければエポックの検査を飛ばすことを確かめる]
    #   処理: [1: エポック数と steps だけを渡す, 2: 指摘が無いことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_epoch_check_skipped_without_image_count(self):
        self.assertEqual(check_cross_settings({"epochs": 10, "steps": 3}, []), [])

    # {
    #   責務: [test_flags_memory_over_budget: batch_size と解像度の見込みメモリが指定を超える時に指摘することを確かめる]
    #   処理: [1: 見込みより1バイト少ない指定メモリを渡す, 2: 指摘が1件でメモリに触れることを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_flags_memory_over_budget(self):
        total = 4 * GIB
        trainable = GIB // 8
        required = required_training_bytes(total, trainable, 1024, 8, True)
        issues = check_cross_settings(
            {
                "total_fp32_bytes": total,
                "trainable_fp32_bytes": trainable,
                "resolution": 1024,
                "batch_size": 8,
                "memory_budget_bytes": required - 1,
            },
            [],
        )

        self.assertEqual(len(issues), 1)
        self.assertIn("メモリ", issues[0])

    # {
    #   責務: [test_memory_within_budget_is_fine: 見込みが指定以内ならメモリの指摘をしないことを確かめる]
    #   処理: [1: 見込みちょうどの指定メモリを渡す, 2: 指摘が無いことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_memory_within_budget_is_fine(self):
        total = 4 * GIB
        trainable = GIB // 8
        required = required_training_bytes(total, trainable, 512, 1, True)

        self.assertEqual(
            check_cross_settings(
                {
                    "total_fp32_bytes": total,
                    "trainable_fp32_bytes": trainable,
                    "resolution": 512,
                    "batch_size": 1,
                    "memory_budget_bytes": required,
                },
                [],
            ),
            [],
        )

    # {
    #   責務: [test_non_positive_values_skip_cross_checks_without_crashing: 正でない値の項目は組み合わせ検査を飛ばし、例外にもしないことを確かめる]
    #   処理: [1: 負の学習率・0のステップ数・bool のエポック数などを渡す, 2: validate_inputs 側のエラーだけが返ることを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_non_positive_values_skip_cross_checks_without_crashing(self):
        issues = check_cross_settings(
            {"learning_rate": -1, "steps": 0, "epochs": True, "image_count": 10, "batch_size": 0},
            ["学習率は0より大きい数にしてください"],
        )

        self.assertEqual(issues, ["学習率は0より大きい数にしてください"])

    # {
    #   責務: [test_merges_validate_inputs_result: validate_inputs の結果に組み合わせの指摘を足して返すことを確かめる]
    #   処理: [1: 存在しない元モデルと高い学習率・少ないステップの入力を作る, 2: validate_inputs の結果を渡す, 3: 既存エラーが先頭に残り、学習率の指摘が後ろに付くことを確かめる]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def test_merges_validate_inputs_result(self):
        inputs = TrainingInputs(
            base_model="missing/model.safetensors",
            data_dir="/nonexistent/lora-defaults-test",
            output_dir="/nonexistent/lora-defaults-out",
            steps=100,
            learning_rate=1e-2,
        )
        errors = validate_inputs(inputs)
        settings = {
            "steps": inputs.steps,
            "learning_rate": inputs.learning_rate,
            "method": inputs.method,
        }

        issues = check_cross_settings(settings, errors)

        self.assertEqual(issues[: len(errors)], errors)
        self.assertTrue(any("学習率" in issue for issue in issues[len(errors) :]))


if __name__ == "__main__":
    unittest.main()
