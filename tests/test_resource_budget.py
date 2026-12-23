import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.resource_budget import ResourceBudget  # noqa: E402


# {
# 責務: [ ResourceBudgetTests: ResourceBudget の取得・返却・検証・並行実行時の上限遵守を検証する ]
# 処理: [ 上限内の取得と超過の拒否を確認する, 返却と不正な返却を確認する, 未知の資源と不正な上限を確認する, 8スレッドで並行に取得と返却を行い上限超過がないことを確認する ]
# フィールド: []
# 補足: [ 並行テストは実際のスレッドを使う ]
# }
class ResourceBudgetTests(unittest.TestCase):
    # {
    # 責務: [ test_acquire_within_capacity: 上限内の取得が True になることを検証する ]
    # 処理: [ 2 の上限に対して 1 と 1 を取得し、両方 True になることを確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_acquire_within_capacity(self) -> None:
        budget = ResourceBudget({"gpu": 2})
        self.assertTrue(budget.try_acquire("gpu"))
        self.assertTrue(budget.try_acquire("gpu"))
        self.assertEqual(budget.available("gpu"), 0)

    # {
    # 責務: [ test_acquire_over_capacity_is_refused: 上限超過の取得が False になり、状態が変わらないことを検証する ]
    # 処理: [ 上限まで取得後に超過分を要求し False を確認する, 空き量が変わらないことを確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_acquire_over_capacity_is_refused(self) -> None:
        budget = ResourceBudget({"vram_mb": 100})
        self.assertTrue(budget.try_acquire("vram_mb", 80))
        self.assertFalse(budget.try_acquire("vram_mb", 30))
        self.assertEqual(budget.available("vram_mb"), 20)

    # {
    # 責務: [ test_release_restores_capacity: 返却で空き量が戻ることを検証する ]
    # 処理: [ 上限まで取得し、返却後に再取得できることを確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_release_restores_capacity(self) -> None:
        budget = ResourceBudget({"cpu": 1})
        self.assertTrue(budget.try_acquire("cpu"))
        self.assertFalse(budget.try_acquire("cpu"))
        budget.release("cpu")
        self.assertEqual(budget.available("cpu"), 1)
        self.assertTrue(budget.try_acquire("cpu"))

    # {
    # 責務: [ test_release_below_zero_raises: 使用量より多く返却すると ValueError になることを検証する ]
    # 処理: [ 未使用の資源を返却して ValueError を確認する, 取得後に使用量を超える返却で ValueError を確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_release_below_zero_raises(self) -> None:
        budget = ResourceBudget({"gpu": 3})
        with self.assertRaises(ValueError):
            budget.release("gpu")
        self.assertTrue(budget.try_acquire("gpu", 2))
        with self.assertRaises(ValueError):
            budget.release("gpu", 3)
        self.assertEqual(budget.available("gpu"), 1)

    # {
    # 責務: [ test_unknown_resource_raises_key_error: 未知の資源名で KeyError になることを検証する ]
    # 処理: [ try_acquire, release, available のそれぞれで KeyError を確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_unknown_resource_raises_key_error(self) -> None:
        budget = ResourceBudget({"gpu": 1})
        with self.assertRaises(KeyError):
            budget.try_acquire("disk")
        with self.assertRaises(KeyError):
            budget.release("disk")
        with self.assertRaises(KeyError):
            budget.available("disk")

    # {
    # 責務: [ test_invalid_capacity_raises_value_error: 正の整数でない上限で ValueError になることを検証する ]
    # 処理: [ 0、負数、小数、文字列、bool を上限にして ValueError を確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_invalid_capacity_raises_value_error(self) -> None:
        for bad in (0, -1, 1.5, "2", True):
            with self.subTest(capacity=bad):
                with self.assertRaises(ValueError):
                    ResourceBudget({"gpu": bad})

    # {
    # 責務: [ test_concurrent_acquire_release_never_exceeds_capacity: 8スレッドの並行取得・返却でも使用量が上限を超えないことを検証する ]
    # 処理: [ 8スレッドがそれぞれ取得と返却を繰り返し、取得成功時の使用量を記録する, 記録した最大使用量が上限以下であることを確認する ]
    # 引数: []
    # 戻り値: [ なし ]
    # }
    def test_concurrent_acquire_release_never_exceeds_capacity(self) -> None:
        capacity = 3
        budget = ResourceBudget({"gpu": capacity})
        # 観測した使用量の最大値（ロックで保護する）
        observed = {"max": 0}
        observed_lock = threading.Lock()
        errors: list[BaseException] = []

        # {
        # 責務: [ worker: 取得と返却を繰り返し、取得成功時の使用量を観測最大値に反映する ]
        # 処理: [ 1: 200回取得を試す, 2: 成功時に使用量を計算して最大値を更新する, 3: 返却する ]
        # 引数: []
        # 戻り値: [ なし ]
        # エラー: [ 例外は errors に積んで親スレッドへ渡す ]
        # }
        def worker() -> None:
            try:
                for _ in range(200):
                    if budget.try_acquire("gpu"):
                        # 取得後の使用量は上限から空き量を引いた値
                        in_use = capacity - budget.available("gpu")
                        with observed_lock:
                            observed["max"] = max(observed["max"], in_use)
                        budget.release("gpu")
            except BaseException as exc:  # テストスレッドの例外を親へ伝える
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])
        self.assertLessEqual(observed["max"], capacity)
        self.assertEqual(budget.available("gpu"), capacity)


if __name__ == "__main__":
    unittest.main()
