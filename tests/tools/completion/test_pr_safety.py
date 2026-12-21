from pathlib import Path
import sys
import unittest

MODULE_DIR = Path(__file__).parents[3] / "tools" / "completion"
sys.path.insert(0, str(MODULE_DIR))

import pr_safety  # noqa: E402


REPO = pr_safety.DEFAULT_REPOSITORY


# {
# 責務: [ pr_payload: テスト用の PR 情報を既定値に上書き値を反映して組み立てる ]
# 処理: [ 1: 既定の PR 情報を用意する, 2: 上書き値を反映する ]
# 引数: [ overrides: 既定値を上書きするキーワード値 ]
# 戻り値: [ payload: 組み立てた PR 情報 ]
# }
def pr_payload(**overrides):
    payload = {
        "state": "open",
        "draft": False,
        "mergeable": True,
        "mergeable_state": "clean",
        "base": {"ref": "main", "repo": {"full_name": REPO}},
        "head": {"ref": "feature/example", "repo": {"full_name": REPO}},
    }
    payload.update(overrides)
    return payload


# {
# 責務: [ PrSafetyTests: PR の安全判定で、許可される条件と止める条件を検証する ]
# フィールド: [ ]
# }
class PrSafetyTests(unittest.TestCase):
    # {
    # 責務: [ test_clean_feature_branch_is_allowed: 問題のない機能ブランチの PR が許可されることを確認する ]
    # 処理: [ 1: 正常な PR 情報を用意する, 2: 判定を実行する, 3: 許可されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_clean_feature_branch_is_allowed(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(),
            {"state": "success"},
            {"check_runs": [{"name": "build", "status": "completed", "conclusion": "success"}]},
            ["tools/completion/pr_safety.py"],
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.reasons, ())

    # {
    # 責務: [ test_main_branch_is_blocked: main ブランチ上の作業が止められることを確認する ]
    # 処理: [ 1: main の PR 情報を用意する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_main_branch_is_blocked(self):
        result = pr_safety.evaluate(
            "main",
            pr_payload(head={"ref": "main", "repo": {"full_name": REPO}}),
            {"state": "success"},
            {"check_runs": []},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("default branch" in reason for reason in result.reasons))

    # {
    # 責務: [ test_unknown_mergeability_is_blocked: マージ可否が不明な PR が止められることを確認する ]
    # 処理: [ 1: マージ可否を不明にする, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unknown_mergeability_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(mergeable=None, mergeable_state="unknown"),
            {"state": "pending"},
            {"check_runs": []},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("unknown" in reason for reason in result.reasons))

    # {
    # 責務: [ test_failed_status_is_blocked: 失敗したステータスの PR が止められることを確認する ]
    # 処理: [ 1: 失敗したステータスを設定する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_failed_status_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(),
            {"state": "failure"},
            {"check_runs": []},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("failure" in reason for reason in result.reasons))

    # {
    # 責務: [ test_incomplete_check_run_is_blocked: 完了していないチェック実行が止められることを確認する ]
    # 処理: [ 1: 未完了のチェック実行を設定する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_incomplete_check_run_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(),
            {"state": "success"},
            {"check_runs": [{"name": "build", "status": "in_progress", "conclusion": None}]},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("not complete" in reason for reason in result.reasons))

    # {
    # 責務: [ test_failed_check_run_is_blocked: 失敗したチェック実行が止められることを確認する ]
    # 処理: [ 1: 失敗したチェック実行を設定する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_failed_check_run_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(),
            {"state": "success"},
            {"check_runs": [{"name": "build", "status": "completed", "conclusion": "failure"}]},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("did not pass" in reason for reason in result.reasons))

    # {
    # 責務: [ test_wrong_repository_is_blocked: 想定と異なるリポジトリの PR が止められることを確認する ]
    # 処理: [ 1: 別のリポジトリの PR 情報を用意する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_wrong_repository_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(head={"ref": "feature/example", "repo": {"full_name": "tomiya7688/other-project"}}),
            {"state": "success"},
            {"check_runs": []},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("head repository" in reason for reason in result.reasons))

    # {
    # 責務: [ test_wrong_base_is_blocked: 想定と異なるベースブランチの PR が止められることを確認する ]
    # 処理: [ 1: 別のベースの PR 情報を用意する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_wrong_base_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(base={"ref": "develop", "repo": {"full_name": REPO}}),
            {"state": "success"},
            {"check_runs": []},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("expected main" in reason for reason in result.reasons))

    # {
    # 責務: [ test_branch_mismatch_is_blocked: ブランチの不一致が止められることを確認する ]
    # 処理: [ 1: 不一致のブランチ情報を用意する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_branch_mismatch_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/other",
            pr_payload(),
            {"state": "success"},
            {"check_runs": []},
            [],
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("does not match PR head" in reason for reason in result.reasons))

    # {
    # 責務: [ test_unexpected_diff_is_blocked: 想定外の差分が止められることを確認する ]
    # 処理: [ 1: 想定外の差分を含む情報を用意する, 2: 判定を実行する, 3: 止められることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unexpected_diff_is_blocked(self):
        result = pr_safety.evaluate(
            "feature/example",
            pr_payload(),
            {"state": "success"},
            {"check_runs": []},
            ["tools/completion/pr_safety.py", "tabbed_tools_gui.py"],
            ("tools/", "tests/"),
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("tabbed_tools_gui.py" in reason for reason in result.reasons))


if __name__ == "__main__":
    unittest.main()
