"""枚数から学習戦略名を決める resolve_strategy_name の境界値と入力検証を確認するテスト。"""

import unittest

from comfyui_support_tools.shared.dataset_strategy import (
    STRATEGY_BANDS,
    resolve_strategy_name,
)


# {
#   責務: [
#     DatasetStrategyResolverTest: 枚数から戦略名への対応と境界値を検証する
#   ]
#   処理: [
#     1: 各区間の下限・上限・隣接値を確認する, 2: 不正な入力の例外を確認する, 3: 同じ入力で同じ結果になることを確認する
#   ]
#   フィールド: [ なし ]
# }
class DatasetStrategyResolverTest(unittest.TestCase):
    # {
    #   責務: [ test_band_boundaries: 各区間の下限・上限・隣の値で戦略名が正しいことを確認する ]
    #   処理: [ 1: 境界値の組を順に resolve_strategy_name へ渡す, 2: 期待する戦略名と比較する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_band_boundaries(self) -> None:
        cases = {
            1: "one_shot",
            2: "low_shot",
            5: "low_shot",
            6: "few_shot",
            20: "few_shot",
            21: "standard",
            100: "standard",
            101: "large",
            1000: "large",
            1001: "very_large",
            10000: "very_large",
            10001: "very_large",
        }
        for image_count, expected in cases.items():
            with self.subTest(image_count=image_count):
                self.assertEqual(resolve_strategy_name(image_count), expected)

    # {
    #   責務: [ test_bands_are_contiguous: 区間表が1から隙間なく重なりなく並んでいることを確認する ]
    #   処理: [ 1: 先頭の下限が1であることを確認する, 2: 各区間の下限が前区間の上限の次であることを確認する, 3: 最後の区間の上限がNoneであることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_bands_are_contiguous(self) -> None:
        self.assertEqual(STRATEGY_BANDS[0][0], 1)
        for previous, current in zip(STRATEGY_BANDS, STRATEGY_BANDS[1:], strict=False):
            self.assertEqual(current[0], previous[1] + 1)
        self.assertIsNone(STRATEGY_BANDS[-1][1])

    # {
    #   責務: [ test_rejects_zero_and_negative: 0以下の枚数がValueErrorになることを確認する ]
    #   処理: [ 1: 0と負の値を渡す, 2: ValueErrorが出ることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_rejects_zero_and_negative(self) -> None:
        for image_count in (0, -1):
            with self.subTest(image_count=image_count):
                with self.assertRaises(ValueError):
                    resolve_strategy_name(image_count)

    # {
    #   責務: [ test_rejects_non_int: int以外（bool・float・str）がTypeErrorになることを確認する ]
    #   処理: [ 1: bool, float, strを渡す, 2: TypeErrorが出ることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_rejects_non_int(self) -> None:
        for value in (True, 5.0, "5"):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    resolve_strategy_name(value)

    # {
    #   責務: [ test_same_input_same_output: 同じ入力を繰り返しても同じ戦略名になることを確認する ]
    #   処理: [ 1: 同じ枚数を複数回渡す, 2: 結果が一致することを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_same_input_same_output(self) -> None:
        results = {resolve_strategy_name(37) for _ in range(100)}
        self.assertEqual(results, {"standard"})


if __name__ == "__main__":
    unittest.main()
