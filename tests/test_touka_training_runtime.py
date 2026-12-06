import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "nuno" / "_touka"))

from touka_training_runtime import (  # noqa: E402
    MAX_AUTO_WORKERS,
    group_weight,
    loader_kwargs,
    resolve_runtime,
    should_step,
)


# {
# 責務: [ ResolveRuntimeTests: 設定ロジックの単体テストをまとめる ]
# フィールド: []
# }
class ResolveRuntimeTests(unittest.TestCase):
    # {
    # 責務: [ test_cuda_enables_amp_pin_memory_and_workers: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_cuda_enables_amp_pin_memory_and_workers(self):
        config = resolve_runtime(True, "auto", -1, cpu_count=8)
        self.assertEqual(config.device_type, "cuda")
        self.assertTrue(config.use_amp)
        self.assertTrue(config.pin_memory)
        self.assertTrue(config.non_blocking)
        self.assertEqual(config.num_workers, MAX_AUTO_WORKERS)

    # {
    # 責務: [ test_cpu_disables_amp_even_when_on: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_cpu_disables_amp_even_when_on(self):
        config = resolve_runtime(False, "on", -1, cpu_count=8)
        self.assertEqual(config.device_type, "cpu")
        self.assertFalse(config.use_amp)
        self.assertFalse(config.pin_memory)
        self.assertFalse(config.non_blocking)
        self.assertEqual(config.num_workers, 0)

    # {
    # 責務: [ test_amp_off_on_cuda: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_amp_off_on_cuda(self):
        config = resolve_runtime(True, "off")
        self.assertEqual(config.device_type, "cuda")
        self.assertFalse(config.use_amp)

    # {
    # 責務: [ test_explicit_workers_and_single_cpu: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_explicit_workers_and_single_cpu(self):
        self.assertEqual(resolve_runtime(True, "auto", 3).num_workers, 3)
        self.assertEqual(resolve_runtime(True, "auto", -1, cpu_count=1).num_workers, 0)

    # {
    # 責務: [ test_invalid_values_rejected: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_invalid_values_rejected(self):
        with self.assertRaises(ValueError):
            resolve_runtime(True, "bf16")
        with self.assertRaises(ValueError):
            resolve_runtime(True, "auto", -2)


# {
# 責務: [ LoaderAndAccumulationTests: 設定ロジックの単体テストをまとめる ]
# フィールド: []
# }
class LoaderAndAccumulationTests(unittest.TestCase):
    # {
    # 責務: [ test_loader_kwargs_prefetch_only_with_workers: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_loader_kwargs_prefetch_only_with_workers(self):
        self.assertNotIn("prefetch_factor", loader_kwargs(resolve_runtime(False)))
        kwargs = loader_kwargs(resolve_runtime(True, "auto", 2))
        self.assertEqual(
            (kwargs["num_workers"], kwargs["pin_memory"], kwargs["prefetch_factor"]), (2, True, 2)
        )

    # {
    # 責務: [ test_should_step_accumulates_and_flushes_tail: 該当ケースの期待動作を検証する ]
    # 処理: [ 1: 入力を用意する, 2: 関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_should_step_accumulates_and_flushes_tail(self):
        steps = [i for i in range(7) if should_step(i, 7, 3)]
        self.assertEqual(steps, [2, 5, 6])
        self.assertEqual([i for i in range(3) if should_step(i, 3, 1)], [0, 1, 2])

    # {
    # 責務: [ test_group_weight_is_per_sample: 端数バッチを含むグループでも画像1枚の重みが一定になることを検証する ]
    # 処理: [ 1: 画像3枚・batch2・累積2のケースを用意する, 2: 各バッチの重みを求める, 3: 画像1枚あたりの重みを比べる ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_group_weight_is_per_sample(self):
        weights = [group_weight(i, 2, 2, 3, 2) for i in range(2)]
        self.assertAlmostEqual(weights[0], 2 / 3)
        self.assertAlmostEqual(weights[1], 1 / 3)
        # 1枚あたりの重み: 先頭グループの各画像は1/3ずつになる
        self.assertAlmostEqual(weights[0] / 2, weights[1] / 1)

    # {
    # 責務: [ test_group_weight_sums_to_one_per_group: グループ内の重みの合計が1になることを検証する ]
    # 処理: [ 1: 画像7枚・batch3・累積2のケースを用意する, 2: グループごとに重みを合計する, 3: 合計が1になるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: []
    # }
    def test_group_weight_sums_to_one_per_group(self):
        batch_count = 3  # 7枚を3枚・3枚・1枚に分ける
        weights = [group_weight(i, batch_count, 3, 7, 2) for i in range(batch_count)]
        self.assertAlmostEqual(weights[0] + weights[1], 1.0)
        self.assertAlmostEqual(weights[2], 1.0)


if __name__ == "__main__":
    unittest.main()
