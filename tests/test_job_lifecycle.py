from __future__ import annotations

import unittest

from comfyui_support_tools.shared.job_lifecycle import (
    ALLOWED_JOB_TRANSITIONS,
    InvalidJobTransitionError,
    JobState,
    is_terminal_job_state,
    transition_job_state,
)


# {
#   責務: [JobLifecycleTests: ジョブ状態機械の許可遷移・不正遷移・終端状態を確認する]
#   フィールド: [なし: 各testが必要な状態を直接指定する]
# }
class JobLifecycleTests(unittest.TestCase):
    # {
    #   責務: [test_allowed_transitions_are_accepted: 遷移表に定義された遷移が受理され遷移先を返すことを確認する]
    #   処理: [
    #     1: 遷移表の全ての (遷移元, 遷移先) の組を列挙する
    #     2: 各組について transition_job_state が遷移先を返すことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_allowed_transitions_are_accepted(self) -> None:
        for current, targets in ALLOWED_JOB_TRANSITIONS.items():
            for target in targets:
                with self.subTest(current=current.value, target=target.value):
                    self.assertIs(transition_job_state(current, target), target)

    # {
    #   責務: [test_main_lifecycle_path_is_allowed: 正常系の代表的な遷移経路が通ることを確認する]
    #   処理: [
    #     1: queued から preparing, running を経て done まで進める
    #     2: 一時停止と再開、再試行を経由する経路も進められることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_main_lifecycle_path_is_allowed(self) -> None:
        state = JobState.QUEUED
        for target in (JobState.PREPARING, JobState.RUNNING, JobState.DONE):
            state = transition_job_state(state, target)
        self.assertIs(state, JobState.DONE)

        state = JobState.RUNNING
        for target in (
            JobState.PAUSING,
            JobState.PAUSED,
            JobState.RESUMING,
            JobState.RUNNING,
            JobState.RETRYING,
            JobState.RUNNING,
            JobState.FAILED,
        ):
            state = transition_job_state(state, target)
        self.assertIs(state, JobState.FAILED)

    # {
    #   責務: [test_cancel_propagates_through_pausing_or_cancelling: cancelが実行中の停止状態を経由することを確認する]
    #   処理: [
    #     1: running から cancelling への遷移を許可することを確認する
    #     2: cancelling から cancelled への遷移を許可することを確認する
    #     3: running から cancelled へ直接遷移できないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cancel_propagates_through_pausing_or_cancelling(self) -> None:
        self.assertIs(
            transition_job_state(JobState.RUNNING, JobState.CANCELLING),
            JobState.CANCELLING,
        )
        self.assertIs(
            transition_job_state(JobState.CANCELLING, JobState.CANCELLED),
            JobState.CANCELLED,
        )
        with self.assertRaises(InvalidJobTransitionError):
            transition_job_state(JobState.RUNNING, JobState.CANCELLED)

    # {
    #   責務: [test_invalid_transitions_are_rejected: 遷移表に無い遷移が例外で拒否されることを確認する]
    #   処理: [
    #     1: 代表的な不正遷移（queued から running、paused から running、running から queued）を指定する
    #     2: いずれも InvalidJobTransitionError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_transitions_are_rejected(self) -> None:
        invalid_pairs = [
            (JobState.QUEUED, JobState.RUNNING),
            (JobState.PAUSED, JobState.RUNNING),
            (JobState.RUNNING, JobState.QUEUED),
            (JobState.RUNNING, JobState.PAUSED),
            (JobState.PAUSING, JobState.RUNNING),
        ]
        for current, target in invalid_pairs:
            with self.subTest(current=current.value, target=target.value):
                with self.assertRaises(InvalidJobTransitionError):
                    transition_job_state(current, target)

    # {
    #   責務: [test_every_non_allowed_pair_is_rejected: 全状態の組で遷移表に無いものが全て拒否されることを確認する]
    #   処理: [
    #     1: 全 JobState の (遷移元, 遷移先) の組を列挙する
    #     2: 遷移表に無い組は InvalidJobTransitionError、有る組は受理されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_every_non_allowed_pair_is_rejected(self) -> None:
        for current in JobState:
            for target in JobState:
                if target in ALLOWED_JOB_TRANSITIONS[current]:
                    continue
                with self.subTest(current=current.value, target=target.value):
                    with self.assertRaises(InvalidJobTransitionError):
                        transition_job_state(current, target)

    # {
    #   責務: [test_terminal_states_reject_all_transitions: 終端状態から全ての遷移が拒否されることを確認する]
    #   処理: [
    #     1: done, cancelled, failed を終端状態として列挙する
    #     2: 各終端状態が is_terminal_job_state で True になることを確認する
    #     3: 各終端状態から全ての JobState への遷移が InvalidJobTransitionError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_terminal_states_reject_all_transitions(self) -> None:
        terminal_states = (JobState.DONE, JobState.CANCELLED, JobState.FAILED)
        for current in terminal_states:
            self.assertTrue(is_terminal_job_state(current))
            for target in JobState:
                with self.subTest(current=current.value, target=target.value):
                    with self.assertRaises(InvalidJobTransitionError):
                        transition_job_state(current, target)

    # {
    #   責務: [test_non_terminal_states_are_not_terminal: 終端以外の状態が終端と判定されないことを確認する]
    #   処理: [
    #     1: done, cancelled, failed 以外の状態を列挙する
    #     2: is_terminal_job_state が False になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_terminal_states_are_not_terminal(self) -> None:
        terminal_states = {JobState.DONE, JobState.CANCELLED, JobState.FAILED}
        for state in JobState:
            if state in terminal_states:
                continue
            with self.subTest(state=state.value):
                self.assertFalse(is_terminal_job_state(state))

    # {
    #   責務: [test_interrupted_can_only_resume: 中断状態から再開への遷移だけが許可されることを確認する]
    #   処理: [
    #     1: interrupted から resuming への遷移が受理されることを確認する
    #     2: interrupted から resuming 以外の全状態への遷移が拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_interrupted_can_only_resume(self) -> None:
        self.assertIs(
            transition_job_state(JobState.INTERRUPTED, JobState.RESUMING),
            JobState.RESUMING,
        )
        for target in JobState:
            if target is JobState.RESUMING:
                continue
            with self.subTest(target=target.value):
                with self.assertRaises(InvalidJobTransitionError):
                    transition_job_state(JobState.INTERRUPTED, target)

    # {
    #   責務: [test_non_job_state_arguments_raise_type_error: JobState以外の引数を型エラーで拒否することを確認する]
    #   処理: [
    #     1: 文字列を遷移元に渡して TypeError になることを確認する
    #     2: 文字列を遷移先に渡して TypeError になることを確認する
    #     3: is_terminal_job_state に文字列を渡して TypeError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_job_state_arguments_raise_type_error(self) -> None:
        with self.assertRaises(TypeError):
            transition_job_state("queued", JobState.PREPARING)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            transition_job_state(JobState.QUEUED, "preparing")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            is_terminal_job_state("done")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
