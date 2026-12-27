from __future__ import annotations

import unittest
from fractions import Fraction

from comfyui_support_tools.shared.character_animation.frame_plan import (
    AnimationFramePlanRequest,
    plan_animation_frames,
)


# {
#   責務: [CharacterAnimationFramePlanTests: フレーム列計画の枚数・時刻・キーフレーム位置と入力検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class CharacterAnimationFramePlanTests(unittest.TestCase):
    # {
    #   責務: [test_frame_count_times_and_keyframes_for_two_seconds: 2秒・12fpsの枚数・時刻・キーフレーム位置を確認する]
    #   処理: [
    #     1: 2秒・12fps・間隔8の計画を作る
    #     2: 枚数が24枚で、時刻が0から23/12秒まで1/12秒刻みであることを確認する
    #     3: キーフレームが0・8・16と末尾の23であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_frame_count_times_and_keyframes_for_two_seconds(self) -> None:
        plan = plan_animation_frames(AnimationFramePlanRequest(duration_seconds=2.0, fps=12))
        self.assertEqual(plan.frame_count, 24)
        self.assertEqual(len(plan.frame_times), 24)
        self.assertEqual(plan.frame_times[0], Fraction(0))
        self.assertEqual(plan.frame_times[-1], Fraction(23, 12))
        self.assertEqual(
            [plan.frame_times[i + 1] - plan.frame_times[i] for i in range(23)],
            [Fraction(1, 12)] * 23,
        )
        self.assertEqual(plan.keyframe_indices, (0, 8, 16, 23))
        self.assertEqual(plan.keyframe_interval, 8)

    # {
    #   責務: [test_half_frame_rounds_up: 枚数が半端な0.5のとき切り上げられることを確認する]
    #   処理: [
    #     1: 0.5秒・7fpsの計画を作る（3.5枚なので0.5切り上げで4枚）
    #     2: 枚数が4枚で、キーフレームが0と末尾の3であることを確認する
    #     3: 0.25秒・6fps（1.5枚）も2枚になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_half_frame_rounds_up(self) -> None:
        plan = plan_animation_frames(AnimationFramePlanRequest(duration_seconds=0.5, fps=7))
        self.assertEqual(plan.frame_count, 4)
        self.assertEqual(plan.keyframe_indices, (0, 3))
        half = plan_animation_frames(AnimationFramePlanRequest(duration_seconds=0.25, fps=6))
        self.assertEqual(half.frame_count, 2)

    # {
    #   責務: [test_last_frame_is_always_keyframe: 間隔で割り切れない末尾フレームもキーフレームに含まれることを確認する]
    #   処理: [
    #     1: 1秒・10fps・間隔4の計画を作る
    #     2: キーフレームが0・4・8と末尾の9であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_last_frame_is_always_keyframe(self) -> None:
        plan = plan_animation_frames(
            AnimationFramePlanRequest(duration_seconds=1.0, fps=10, keyframe_interval=4)
        )
        self.assertEqual(plan.frame_count, 10)
        self.assertEqual(plan.keyframe_indices, (0, 4, 8, 9))

    # {
    #   責務: [test_interval_one_makes_every_frame_keyframe: 間隔1のときは全フレームがキーフレームになることを確認する]
    #   処理: [
    #     1: 0.5秒・10fps・間隔1の計画を作る（5枚）
    #     2: キーフレームが全フレーム番号と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_interval_one_makes_every_frame_keyframe(self) -> None:
        plan = plan_animation_frames(
            AnimationFramePlanRequest(duration_seconds=0.5, fps=10, keyframe_interval=1)
        )
        self.assertEqual(plan.keyframe_indices, (0, 1, 2, 3, 4))

    # {
    #   責務: [test_minimum_duration_gives_single_keyframe: 最短の長さでも1枚と先頭キーフレームだけになることを確認する]
    #   処理: [
    #     1: 0.1秒・10fpsの計画を作る（1枚）
    #     2: 枚数が1、時刻が0のみ、キーフレームが0のみであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_minimum_duration_gives_single_keyframe(self) -> None:
        plan = plan_animation_frames(AnimationFramePlanRequest(duration_seconds=0.1, fps=10))
        self.assertEqual(plan.frame_count, 1)
        self.assertEqual(plan.frame_times, (Fraction(0),))
        self.assertEqual(plan.keyframe_indices, (0,))

    # {
    #   責務: [test_integer_duration_is_accepted: 整数の長さも同じ枚数になることを確認する]
    #   処理: [
    #     1: 整数の2秒・12fpsで計画を作る
    #     2: float指定と同じ枚数になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_integer_duration_is_accepted(self) -> None:
        plan = plan_animation_frames(AnimationFramePlanRequest(duration_seconds=2, fps=12))
        self.assertEqual(plan.frame_count, 24)

    # {
    #   責務: [test_same_input_gives_identical_plan: 同じ入力から毎回同じ計画が得られることを確認する]
    #   処理: [
    #     1: 同じ入力で2回計画を作る
    #     2: 2つの計画が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_identical_plan(self) -> None:
        request = AnimationFramePlanRequest(duration_seconds=1.7, fps=13, keyframe_interval=5)
        self.assertEqual(plan_animation_frames(request), plan_animation_frames(request))

    # {
    #   責務: [test_invalid_inputs_are_rejected: 許容範囲外・型不正の入力を拒否することを確認する]
    #   処理: [
    #     1: 長さ・fps・キーフレーム間隔の不正な値を順に与える
    #     2: 各ケースで ValueError が発生することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 不正な入力の期待される結果として確認する]
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        invalid_requests = [
            AnimationFramePlanRequest(duration_seconds=0.0, fps=12),
            AnimationFramePlanRequest(duration_seconds=-1.0, fps=12),
            AnimationFramePlanRequest(duration_seconds=float("nan"), fps=12),
            AnimationFramePlanRequest(duration_seconds=float("inf"), fps=12),
            AnimationFramePlanRequest(duration_seconds=61.0, fps=12),
            AnimationFramePlanRequest(duration_seconds=True, fps=12),
            AnimationFramePlanRequest(duration_seconds=1.0, fps=0),
            AnimationFramePlanRequest(duration_seconds=1.0, fps=61),
            AnimationFramePlanRequest(duration_seconds=1.0, fps=12.5),  # type: ignore[arg-type]
            AnimationFramePlanRequest(duration_seconds=1.0, fps=True),  # type: ignore[arg-type]
            AnimationFramePlanRequest(duration_seconds=1.0, fps=12, keyframe_interval=0),
            AnimationFramePlanRequest(duration_seconds=1.0, fps=12, keyframe_interval=True),  # type: ignore[arg-type]
        ]
        for request in invalid_requests:
            with self.subTest(request=request):
                with self.assertRaises(ValueError):
                    plan_animation_frames(request)


if __name__ == "__main__":
    unittest.main()
