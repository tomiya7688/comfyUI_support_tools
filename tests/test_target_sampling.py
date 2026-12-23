"""sample_target_frames の決定性・長さ・エラー条件を検証するテスト。"""

import sys
import unittest
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from comfyui_support_tools.shared.target_sampling import sample_target_frames  # noqa: E402


# {
#   責務: [SampleTargetFramesTest: sample_target_frames の選択規則とエラー条件を検証する]
#   処理: [十分な候補・不足候補・重複候補・決定性・不正入力の各ケースを実行する]
#   フィールド: [なし]
# }
class SampleTargetFramesTest(unittest.TestCase):
    # {
    #   責務: [test_returns_exact_target_length_when_enough_candidates: 候補が足りる場合に目標枚数ちょうどを返すことを検証する]
    #   処理: [偶数フレームの候補から7枚選び、長さと候補の部分集合であることを確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_returns_exact_target_length_when_enough_candidates(self) -> None:
        candidates = list(range(0, 100, 2))
        result = sample_target_frames(candidates, 7, seed=1)
        self.assertEqual(len(result), 7)
        self.assertTrue(set(result).issubset(set(candidates)))

    # {
    #   責務: [test_evenly_spread_and_strictly_increasing: 等間隔で抽出され狭義単調増加になることを検証する]
    #   処理: [0〜49の候補から5枚選び、期待値と単調増加を確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_evenly_spread_and_strictly_increasing(self) -> None:
        candidates = list(range(50))
        result = sample_target_frames(candidates, 5, seed=0)
        self.assertEqual(result, (0, 10, 20, 30, 40))
        self.assertTrue(all(a < b for a, b in zip(result, result[1:], strict=False)))

    # {
    #   責務: [test_fewer_candidates_still_yields_target_length: 候補が不足しても目標枚数を返すことを検証する]
    #   処理: [3件の候補から8枚を選び、全候補を含み昇順で長さが8になることを確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_fewer_candidates_still_yields_target_length(self) -> None:
        candidates = [3, 9, 12]
        result = sample_target_frames(candidates, 8, seed=5)
        self.assertEqual(len(result), 8)
        self.assertEqual(list(result), sorted(result))
        self.assertTrue(set(candidates).issubset(set(result)))
        self.assertTrue(set(result).issubset(set(candidates)))

    # {
    #   責務: [test_unsorted_duplicate_candidates_are_normalized: 未整列・重複候補が正規化されることを検証する]
    #   処理: [重複を含む未整列の候補から4枚選び、長さと昇順、元の候補の包含を確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_unsorted_duplicate_candidates_are_normalized(self) -> None:
        result = sample_target_frames([9, 3, 3, 12], 4, seed=0)
        self.assertEqual(len(result), 4)
        self.assertEqual(list(result), sorted(result))
        self.assertTrue({3, 9, 12}.issubset(set(result)))

    # {
    #   責務: [test_same_seed_gives_same_output: 同じ種から同じ結果が得られることを検証する]
    #   処理: [同一の入力と種で2回呼び出し、結果が一致することを確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_same_seed_gives_same_output(self) -> None:
        candidates = [1, 4, 6]
        first = sample_target_frames(candidates, 10, seed=42)
        second = sample_target_frames(candidates, 10, seed=42)
        self.assertEqual(first, second)

    # {
    #   責務: [test_different_seed_is_deterministic_per_seed: 種ごとに決定的であることを検証する]
    #   処理: [複数の種それぞれで2回呼び出し、種ごとの結果が一致することを確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_different_seed_is_deterministic_per_seed(self) -> None:
        candidates = [1, 4, 6]
        for seed in (0, 1, 2):
            self.assertEqual(
                sample_target_frames(candidates, 10, seed=seed),
                sample_target_frames(candidates, 10, seed=seed),
            )

    # {
    #   責務: [test_empty_candidates_raise: 空の候補でValueErrorになることを検証する]
    #   処理: [空の候補で呼び出し、ValueErrorが送出されることを確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_empty_candidates_raise(self) -> None:
        with self.assertRaises(ValueError):
            sample_target_frames([], 3, seed=0)

    # {
    #   責務: [test_target_zero_raises: 目標枚数0でValueErrorになることを検証する]
    #   処理: [target=0で呼び出し、ValueErrorが送出されることを確認する]
    #   引数: [self: テストケースのインスタンス]
    #   戻り値: [None: 検証のみで値を返さない]
    # }
    def test_target_zero_raises(self) -> None:
        with self.assertRaises(ValueError):
            sample_target_frames([1, 2, 3], 0, seed=0)


if __name__ == "__main__":
    unittest.main()
