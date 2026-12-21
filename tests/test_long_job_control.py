import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.long_job_control import (  # noqa: E402
    CancelToken,
    JobCancelled,
    run_with_checkpoints,
)


# {
# 責務: [ LongJobControlTests: 協調キャンセルとチェックポイント再開の振る舞いを検証する ]
# 処理: [ 1: 全ステップの順次実行を確認する, 2: 途中キャンセル時の完了済み接頭辞の保存を確認する, 3: 再開時に完了済みステップを再実行しないことを確認する, 4: 開始前キャンセルで即座に中断することを確認する, 5: JobCancelledがExceptionであることを確認する, 6: 最後のステップ内のキャンセルで完了済み結果が残ることを確認する ]
# フィールド: []
# }
class LongJobControlTests(unittest.TestCase):
    # {
    # 責務: [ test_runs_all_steps_in_order: 全ステップが順に実行され結果が返ることを検証する ]
    # 処理: [ 1: 呼び出し順を記録するステップを作る, 2: 実行して結果と呼び出し順を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_runs_all_steps_in_order(self) -> None:
        calls: list[int] = []
        steps = [self._recording_step(calls, i) for i in range(3)]
        store: dict = {}
        results = run_with_checkpoints(steps, store, "job", CancelToken())
        self.assertEqual(results, [0, 1, 2])
        self.assertEqual(calls, [0, 1, 2])
        self.assertEqual(store["job"], [0, 1, 2])

    # {
    # 責務: [ test_cancel_mid_run_raises_and_keeps_completed_prefix: 途中キャンセルで例外になり完了済み結果が残ることを検証する ]
    # 処理: [ 1: 2番目のステップでキャンセルを要求する, 2: JobCancelledが送出されることを確認する, 3: 完了済みの接頭辞だけが保存されることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_cancel_mid_run_raises_and_keeps_completed_prefix(self) -> None:
        token = CancelToken()
        calls: list[int] = []

        # {
        # 責務: [ cancelling_step: 呼び出しを記録してキャンセルを要求し、値を返す ]
        # 処理: [ 1: 呼び出しを記録する, 2: トークンをキャンセルする, 3: 値を返す ]
        # 引数: []
        # 戻り値: [ value: 固定値1 ]
        # }
        def cancelling_step() -> int:
            calls.append(1)
            token.cancel()
            return 1

        steps = [self._recording_step(calls, 0), cancelling_step, self._recording_step(calls, 2)]
        store: dict = {}
        with self.assertRaises(JobCancelled):
            run_with_checkpoints(steps, store, "job", token)
        self.assertEqual(calls, [0, 1])
        self.assertEqual(store["job"], [0, 1])

    # {
    # 責務: [ test_cancel_during_last_step_raises_and_keeps_checkpoint: 最後のステップ内のキャンセルで例外になり完了済み結果が残ることを検証する ]
    # 処理: [ 1: 最後のステップでキャンセルを要求する, 2: JobCancelledが送出されることを確認する, 3: 全ステップの完了結果がチェックポイントに残ることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_cancel_during_last_step_raises_and_keeps_checkpoint(self) -> None:
        token = CancelToken()
        calls: list[int] = []

        # {
        # 責務: [ cancelling_last_step: 呼び出しを記録してキャンセルを要求し、値を返す ]
        # 処理: [ 1: 呼び出しを記録する, 2: トークンをキャンセルする, 3: 値を返す ]
        # 引数: []
        # 戻り値: [ value: 固定値2 ]
        # }
        def cancelling_last_step() -> int:
            calls.append(2)
            token.cancel()
            return 2

        steps = [
            self._recording_step(calls, 0),
            self._recording_step(calls, 1),
            cancelling_last_step,
        ]
        store: dict = {}
        with self.assertRaises(JobCancelled):
            run_with_checkpoints(steps, store, "job", token)
        self.assertEqual(calls, [0, 1, 2])
        # 最後のステップは完了しているため、結果はチェックポイントに残る
        self.assertEqual(store["job"], [0, 1, 2])

    # {
    # 責務: [ test_resume_skips_completed_steps: 同じストアで再開すると完了済みステップを再実行しないことを検証する ]
    # 処理: [ 1: 途中キャンセルで一部を完了させる, 2: キャンセルを解除せず新しいトークンで再実行する, 3: 呼び出し回数と結果を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_resume_skips_completed_steps(self) -> None:
        token = CancelToken()
        calls: list[int] = []

        # {
        # 責務: [ cancelling_step: 呼び出しを記録してキャンセルを要求し、値を返す ]
        # 処理: [ 1: 呼び出しを記録する, 2: トークンをキャンセルする, 3: 値を返す ]
        # 引数: []
        # 戻り値: [ value: 固定値1 ]
        # }
        def cancelling_step() -> int:
            calls.append(1)
            token.cancel()
            return 1

        store: dict = {}
        first_steps = [
            self._recording_step(calls, 0),
            cancelling_step,
            self._recording_step(calls, 2),
        ]
        with self.assertRaises(JobCancelled):
            run_with_checkpoints(first_steps, store, "job", token)

        resume_calls: list[int] = []
        resume_steps = [self._recording_step(resume_calls, i) for i in range(3)]
        results = run_with_checkpoints(resume_steps, store, "job", CancelToken())
        self.assertEqual(results, [0, 1, 2])
        # 完了済みの0と1は再実行されず、未完了の2だけが実行される
        self.assertEqual(resume_calls, [2])
        self.assertEqual(store["job"], [0, 1, 2])

    # {
    # 責務: [ test_cancel_before_start_raises_immediately: 開始前にキャンセル済みなら1つも実行せず即座に中断することを検証する ]
    # 処理: [ 1: キャンセル済みのトークンを用意する, 2: JobCancelledが送出されることを確認する, 3: ステップが1つも呼ばれないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_cancel_before_start_raises_immediately(self) -> None:
        token = CancelToken()
        token.cancel()
        calls: list[int] = []
        steps = [self._recording_step(calls, 0)]
        store: dict = {}
        with self.assertRaises(JobCancelled):
            run_with_checkpoints(steps, store, "job", token)
        self.assertEqual(calls, [])

    # {
    # 責務: [ test_job_cancelled_is_exception: JobCancelledがExceptionのサブクラスであることを検証する ]
    # 処理: [ 1: 継承関係を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_job_cancelled_is_exception(self) -> None:
        self.assertTrue(issubclass(JobCancelled, Exception))

    # {
    # 責務: [ _recording_step: 呼び出されたことを記録して値を返すステップを作る ]
    # 処理: [ 1: 値を閉じ込めたステップを作る, 2: 呼び出し時に記録リストへ追加して値を返す ]
    # 引数: [ calls: 呼び出し記録を追加するリスト, value: ステップが返す値 ]
    # 戻り値: [ step: 引数なしで呼び出せるステップ ]
    # }
    @staticmethod
    def _recording_step(calls: list, value: int):
        # {
        # 責務: [ step: 呼び出しを記録して固定値を返す ]
        # 処理: [ 1: 呼び出しを記録する, 2: 固定値を返す ]
        # 引数: []
        # 戻り値: [ value: 固定値 ]
        # }
        def step() -> int:
            calls.append(value)
            return value

        return step


if __name__ == "__main__":
    unittest.main()
