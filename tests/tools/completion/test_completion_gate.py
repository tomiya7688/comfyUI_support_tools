from pathlib import Path
import sys
import unittest
from unittest import mock

MODULE_DIR = Path(__file__).parents[3] / "tools" / "completion"
sys.path.insert(0, str(MODULE_DIR))

import completion_gate  # noqa: E402

PASS = 0
FAIL = 1


def _patch_all(results: dict[str, int]):
    """全検査を指定の戻り値でモック化する。結果が未指定の検査は0（PASS）にする。"""
    names = {
        "compile_check": "compile",
        "quality_check": "quality",
        "test_check": "tests",
        "generated_docs_check": "docs",
        "architecture_check": "architecture",
        "upd_architecture_check": "upd",
        "diff_check": "diff",
    }
    patches = {}
    for attr, label in names.items():
        returncode = results.get(attr, PASS)
        patches[attr] = mock.patch.object(
            completion_gate, attr, return_value=completion_gate.CheckResult(label, returncode)
        )
    return patches


class CompletionGateTests(unittest.TestCase):
    def _run_main(self, argv, results=None):
        patches = _patch_all(results or {})
        mocks = {}
        started = []
        try:
            for attr, patch in patches.items():
                mocks[attr] = patch.start()
                started.append(patch)
            exit_code = completion_gate.main(argv)
        finally:
            for patch in started:
                patch.stop()
        return exit_code, mocks

    def test_runs_all_checks_even_after_a_failure(self):
        exit_code, mocks = self._run_main([], {"compile_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        for attr in ("quality_check", "test_check", "generated_docs_check",
                     "architecture_check", "upd_architecture_check", "diff_check"):
            mocks[attr].assert_called_once()

    def test_fails_when_generated_docs_are_stale(self):
        exit_code, mocks = self._run_main([], {"generated_docs_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        mocks["architecture_check"].assert_called_once()
        mocks["diff_check"].assert_called_once()

    def test_fails_on_architecture_violation(self):
        exit_code, mocks = self._run_main([], {"architecture_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        mocks["upd_architecture_check"].assert_called_once()

    def test_fails_on_upd_architecture_violation(self):
        exit_code, mocks = self._run_main([], {"upd_architecture_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        mocks["diff_check"].assert_called_once()

    def test_passes_when_every_check_passes(self):
        exit_code, mocks = self._run_main([])
        self.assertEqual(exit_code, PASS)
        mocks["test_check"].assert_called_once()

    def test_skip_tests_does_not_run_test_check(self):
        exit_code, mocks = self._run_main(["--skip-tests"])
        self.assertEqual(exit_code, PASS)
        mocks["test_check"].assert_not_called()
        mocks["quality_check"].assert_called_once()
        mocks["generated_docs_check"].assert_called_once()

    def test_exception_in_a_check_is_counted_as_failure(self):
        patches = _patch_all({})
        patches["quality_check"] = mock.patch.object(
            completion_gate, "quality_check", side_effect=OSError("missing interpreter")
        )
        started = []
        try:
            for patch in patches.values():
                patch.start()
                started.append(patch)
            exit_code = completion_gate.main([])
        finally:
            for patch in started:
                patch.stop()
        self.assertEqual(exit_code, FAIL)

    def test_zero_tracked_python_files_is_a_failure_not_a_pass(self):
        with mock.patch.object(completion_gate, "tracked_python_files", return_value=[]), \
             mock.patch.object(completion_gate, "run") as run:
            result = completion_gate.compile_check()
        self.assertNotEqual(result.returncode, 0)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
