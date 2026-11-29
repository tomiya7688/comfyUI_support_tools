"""pr_safety_offline の入力照合と mergeable 導出を検証する。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "completion"))

from pr_safety_offline import verify_heads, with_mergeable  # noqa: E402

SHA = "a" * 40
OTHER = "b" * 40


# {
#   責務: [PrSafetyOfflineTests: オフライン判定の入力照合と導出規則を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class PrSafetyOfflineTests(unittest.TestCase):
    # {
    #   責務: [test_verify_heads_accepts_matching_shas: 3つのSHAが一致すれば通すことを検証する]
    #   処理: [同じSHAを持つ入力で例外にならないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_verify_heads_accepts_matching_shas(self):
        verify_heads({"head": {"sha": SHA}}, {"sha": SHA}, {"head_sha": SHA})

    # {
    #   責務: [test_verify_heads_rejects_mismatch_and_missing: ステータス・チェックランのSHA不一致と欠落を拒否することを検証する]
    #   処理: [ステータスが別SHA、チェックランのhead_shaが無い場合にそれぞれValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    # {
    #   責務: [test_verify_heads_checks_each_run_sha: チェックランごとのhead_shaを照合することを検証する]
    #   処理: [全ランが一致すれば通り、1つでも違えば拒否されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_verify_heads_checks_each_run_sha(self):
        verify_heads({"head": {"sha": SHA}}, {"sha": SHA}, {"check_runs": [{"head_sha": SHA}]})
        with self.assertRaises(ValueError):
            verify_heads(
                {"head": {"sha": SHA}},
                {"sha": SHA},
                {"check_runs": [{"head_sha": SHA}, {"head_sha": OTHER}]},
            )

    # {
    #   責務: [test_verify_heads_rejects_mismatch_and_missing: ステータス・チェックランのSHA不一致と欠落を拒否することを検証する]
    #   処理: [ステータスが別SHA、チェックランのhead_shaが無い場合にそれぞれValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_verify_heads_rejects_mismatch_and_missing(self):
        with self.assertRaises(ValueError):
            verify_heads({"head": {"sha": SHA}}, {"sha": OTHER}, {"head_sha": SHA})
        with self.assertRaises(ValueError):
            verify_heads({"head": {"sha": SHA}}, {"sha": SHA}, {})
        with self.assertRaises(ValueError):
            verify_heads({}, {"sha": SHA}, {"head_sha": SHA})

    # {
    #   責務: [test_with_mergeable_derives_only_from_clean: mergeableの導出はclean時だけTrueになることを検証する]
    #   処理: [cleanでは補い、既存の値とそれ以外の状態では変えないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_with_mergeable_derives_only_from_clean(self):
        self.assertTrue(with_mergeable({"mergeable_state": "clean"})["mergeable"])
        self.assertNotIn("mergeable", with_mergeable({"mergeable_state": "dirty"}))
        self.assertFalse(
            with_mergeable({"mergeable": False, "mergeable_state": "clean"})["mergeable"]
        )


if __name__ == "__main__":
    unittest.main()
