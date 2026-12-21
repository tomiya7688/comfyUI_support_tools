from __future__ import annotations

import dataclasses
import unittest

from comfyui_support_tools.shared.gif_anime.frame_plan import (
    LOOP_PING_PONG,
    LOOP_TRUE_CYCLE,
    GifPlanRequest,
    plan_gif_frames,
)


# {
#   責務: [GifFramePlanTests: フレーム計画の入力検証と決定的な計算を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class GifFramePlanTests(unittest.TestCase):
    # {
    #   責務: [test_true_cycle_frame_count_and_uniform_delay: 真のループの枚数と均等な遅延を確認する]
    #   処理: [
    #     1: 1秒・12fpsの真のループを計画する
    #     2: 表示フレーム数が12枚で、生成枚数と一致することを確認する
    #     3: 遅延の合計が100cs（1秒）になり、各遅延が8か9csであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_true_cycle_frame_count_and_uniform_delay(self) -> None:
        plan = plan_gif_frames(GifPlanRequest(duration_seconds=1.0, fps=12))
        self.assertEqual(plan.display_frame_count, 12)
        self.assertEqual(plan.base_frame_count, 12)
        self.assertEqual(plan.frame_indices, tuple(range(12)))
        self.assertEqual(plan.loop_length_cs, 100)
        self.assertTrue(all(delay in (8, 9) for delay in plan.frame_delays_cs))
        self.assertEqual(plan.loop_mode, LOOP_TRUE_CYCLE)

    # {
    #   責務: [test_delays_distribute_remainder_without_drift: 割り切れない遅延を整数cs配分で誤差なく割り振ることを確認する]
    #   処理: [
    #     1: 0.5秒・7fpsの計画を作る（3.5フレーム分なので四捨五入で4枚）
    #     2: 遅延の合計がループ長と一致することを確認する
    #     3: 遅延が決定的に同じ値になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_delays_distribute_remainder_without_drift(self) -> None:
        plan = plan_gif_frames(GifPlanRequest(duration_seconds=0.5, fps=7))
        self.assertEqual(plan.display_frame_count, 4)
        self.assertEqual(sum(plan.frame_delays_cs), plan.loop_length_cs)
        self.assertEqual(plan.loop_length_cs, 57)
        self.assertEqual(plan.frame_delays_cs, (14, 15, 14, 14))
        again = plan_gif_frames(GifPlanRequest(duration_seconds=0.5, fps=7))
        self.assertEqual(plan, again)

    # {
    #   責務: [test_ping_pong_sequence_returns_back_along_inner_frames: 往復の再生順と生成枚数を確認する]
    #   処理: [
    #     1: 1秒・8fpsのping-pongを計画する
    #     2: 生成枚数が5枚で、再生順が往復（0,1,2,3,4,3,2,1）になることを確認する
    #     3: 表示フレーム数が生成枚数の2倍から2を引いた値になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ping_pong_sequence_returns_back_along_inner_frames(self) -> None:
        plan = plan_gif_frames(
            GifPlanRequest(duration_seconds=1.0, fps=8, loop_mode=LOOP_PING_PONG)
        )
        self.assertEqual(plan.base_frame_count, 5)
        self.assertEqual(plan.frame_indices, (0, 1, 2, 3, 4, 3, 2, 1))
        self.assertEqual(plan.display_frame_count, 2 * plan.base_frame_count - 2)
        self.assertEqual(plan.loop_length_cs, 100)

    # {
    #   責務: [test_ping_pong_minimum_two_frames: 往復の最小枚数（2枚）で再生順が崩れないことを確認する]
    #   処理: [
    #     1: 0.5秒・4fpsのping-pongを計画する（表示は2枚）
    #     2: 生成枚数2枚・再生順（0,1）になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ping_pong_minimum_two_frames(self) -> None:
        plan = plan_gif_frames(
            GifPlanRequest(duration_seconds=0.5, fps=4, loop_mode=LOOP_PING_PONG)
        )
        self.assertEqual(plan.base_frame_count, 2)
        self.assertEqual(plan.frame_indices, (0, 1))

    # {
    #   責務: [test_gif_loop_count_is_passed_through: GIFのループ回数が計画へそのまま渡ることを確認する]
    #   処理: [
    #     1: ループ回数3を指定して計画する
    #     2: 計画のgif_loop_countが3であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_gif_loop_count_is_passed_through(self) -> None:
        plan = plan_gif_frames(GifPlanRequest(duration_seconds=1.0, fps=10, gif_loop_count=3))
        self.assertEqual(plan.gif_loop_count, 3)

    # {
    #   責務: [test_same_input_gives_same_plan: 同じ入力から同じ計画が得られることを確認する]
    #   処理: [
    #     1: 同じ入力で2回計画する
    #     2: 計画が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_plan(self) -> None:
        request = GifPlanRequest(duration_seconds=2.3, fps=15, loop_mode=LOOP_PING_PONG)
        self.assertEqual(plan_gif_frames(request), plan_gif_frames(request))

    # {
    #   責務: [test_request_is_immutable: 入力dataclassが変更不可であることを確認する]
    #   処理: [
    #     1: 入力を作る
    #     2: フィールドへの代入が例外になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [dataclasses.FrozenInstanceError: 変更を試みた場合（テストで期待する）]
    # }
    def test_request_is_immutable(self) -> None:
        request = GifPlanRequest(duration_seconds=1.0, fps=12)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            request.fps = 24  # type: ignore[misc]

    # {
    #   責務: [test_invalid_inputs_are_rejected: 範囲外・型不正・未知の値を拒否することを確認する]
    #   処理: [
    #     1: 目標長・fps・ループ回数・ループ方式それぞれの不正値を順に生成する
    #     2: 各ケースでValueErrorが発生することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: テストで期待する検証結果]
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        invalid_cases = [
            {"duration_seconds": 0.4, "fps": 12},
            {"duration_seconds": 10.5, "fps": 12},
            {"duration_seconds": float("nan"), "fps": 12},
            {"duration_seconds": True, "fps": 12},
            {"duration_seconds": 1.0, "fps": 0},
            {"duration_seconds": 1.0, "fps": 26},
            {"duration_seconds": 1.0, "fps": 12.0},
            {"duration_seconds": 1.0, "fps": 12, "loop_mode": "keyframe_cycle"},
            {"duration_seconds": 1.0, "fps": 12, "gif_loop_count": -1},
            {"duration_seconds": 1.0, "fps": 12, "gif_loop_count": 65536},
        ]
        for kwargs in invalid_cases:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    GifPlanRequest(**kwargs)

    # {
    #   責務: [test_half_up_boundary_uses_decimal_repr: 浮動小数の誤差で半フレーム境界が切り下がらないことを確認する]
    #   処理: [
    #     1: 0.58秒・1.14秒・2.3秒をそれぞれ25fpsで計画する
    #     2: 14.5・28.5・57.5を半分切り上げした15・29・58フレームになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_half_up_boundary_uses_decimal_repr(self) -> None:
        cases = [
            (0.58, 15),
            (1.14, 29),
            (2.3, 58),
        ]
        for duration_seconds, expected_frames in cases:
            with self.subTest(duration_seconds=duration_seconds):
                plan = plan_gif_frames(GifPlanRequest(duration_seconds=duration_seconds, fps=25))
                self.assertEqual(plan.display_frame_count, expected_frames)

    # {
    #   責務: [test_frame_count_out_of_range_is_rejected: 表示フレーム数が許容範囲外になる組み合わせを拒否することを確認する]
    #   処理: [
    #     1: 0.5秒・1fpsでは表示が1枚になるため拒否されることを確認する
    #     2: 10秒・25fpsでは表示が250枚になるため拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: テストで期待する検証結果]
    # }
    def test_frame_count_out_of_range_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            plan_gif_frames(GifPlanRequest(duration_seconds=0.5, fps=1))
        with self.assertRaises(ValueError):
            plan_gif_frames(GifPlanRequest(duration_seconds=10.0, fps=25))


if __name__ == "__main__":
    unittest.main()
