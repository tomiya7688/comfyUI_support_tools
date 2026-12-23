from __future__ import annotations

import unittest

from comfyui_support_tools.shared.video_motion.joint_series import (
    SOURCE_INTERPOLATED,
    SOURCE_MISSING,
    SOURCE_OBSERVED,
    CleanedJointFrame,
    CleanOptions,
    JointObservation,
    JointSeries,
    clean_joint_series,
)


# {
#   責務: [_obs: x座標だけ指定したJointObservationを作る（y, z は 0）]
#   処理: [
#     1: 位置 (x, 0, 0) を作る
#     2: 指定した信頼度と組み合わせて JointObservation を返す
#   ]
#   引数: [x: x座標, confidence: 信頼度]
#   戻り値: [JointObservation]
# }
def _obs(x: float, confidence: float = 1.0) -> JointObservation:
    return JointObservation(position=(x, 0.0, 0.0), confidence=confidence)


# {
#   責務: [_missing: 検出できなかったフレームの観測値を作る]
#   処理: [
#     1: 位置 None・信頼度 0.0 の JointObservation を返す
#   ]
#   引数: []
#   戻り値: [位置が None の JointObservation]
# }
def _missing() -> JointObservation:
    return JointObservation(position=None, confidence=0.0)


# {
#   責務: [JointSeriesCleanTests: 関節時系列の信頼度除外・欠損補間・平滑化と入力検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class JointSeriesCleanTests(unittest.TestCase):
    # {
    #   責務: [test_low_confidence_is_excluded_and_threshold_is_inclusive: 閾値未満だけを欠損にし、閾値ちょうどは採用することを確認する]
    #   処理: [
    #     1: 信頼度 0.4、0.5、0.9 の観測を持つ時系列を、閾値 0.5 で後処理する
    #     2: 0.4 のフレームが欠損扱いになり、0.5 は observed として残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_low_confidence_is_excluded_and_threshold_is_inclusive(self) -> None:
        series = JointSeries("wrist", (_obs(1.0, 0.4), _obs(2.0, 0.5), _obs(3.0, 0.9)))
        cleaned = clean_joint_series(
            series, CleanOptions(min_confidence=0.5, max_gap_frames=0, smoothing_radius=0)
        )
        self.assertEqual(cleaned.frames[0].source, SOURCE_MISSING)
        self.assertIsNone(cleaned.frames[0].position)
        self.assertEqual(cleaned.frames[1].source, SOURCE_OBSERVED)
        self.assertEqual(cleaned.frames[1].position, (2.0, 0.0, 0.0))

    # {
    #   責務: [test_short_gap_is_linearly_interpolated: 両端に値がある短い欠損を線形補間することを確認する]
    #   処理: [
    #     1: x=0 と x=4 の間に欠損が3フレームある時系列を作る
    #     2: 最大欠損長 3 で補間し、x=1,2,3 が線形に埋まり由来が interpolated になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_short_gap_is_linearly_interpolated(self) -> None:
        series = JointSeries("knee", (_obs(0.0), _missing(), _missing(), _missing(), _obs(4.0)))
        cleaned = clean_joint_series(
            series, CleanOptions(min_confidence=0.0, max_gap_frames=3, smoothing_radius=0)
        )
        self.assertEqual(
            [frame.position[0] for frame in cleaned.frames],
            [0.0, 1.0, 2.0, 3.0, 4.0],
        )
        self.assertEqual(cleaned.count_source(SOURCE_INTERPOLATED), 3)
        self.assertEqual(cleaned.count_source(SOURCE_OBSERVED), 2)

    # {
    #   責務: [test_long_gap_and_edge_gaps_stay_missing: 最大長を超える欠損と先頭・末尾の欠損を補間しないことを確認する]
    #   処理: [
    #     1: 先頭の欠損、長さ4の中間欠損、末尾の欠損を持つ時系列を作る
    #     2: 最大欠損長 3 で後処理し、長い中間欠損と端の欠損が missing のままになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_long_gap_and_edge_gaps_stay_missing(self) -> None:
        series = JointSeries(
            "hip",
            (
                _missing(),
                _obs(1.0),
                _missing(),
                _missing(),
                _missing(),
                _missing(),
                _obs(6.0),
                _missing(),
            ),
        )
        cleaned = clean_joint_series(
            series, CleanOptions(min_confidence=0.0, max_gap_frames=3, smoothing_radius=0)
        )
        sources = [frame.source for frame in cleaned.frames]
        self.assertEqual(
            sources,
            [
                SOURCE_MISSING,
                SOURCE_OBSERVED,
                SOURCE_MISSING,
                SOURCE_MISSING,
                SOURCE_MISSING,
                SOURCE_MISSING,
                SOURCE_OBSERVED,
                SOURCE_MISSING,
            ],
        )

    # {
    #   責務: [test_moving_average_uses_only_present_frames: 移動平均が欠損を数えず、窓内の値だけで平均することを確認する]
    #   処理: [
    #     1: x=0,欠損,6 の3フレームを作り、補間しない条件で後処理する
    #     2: 半径1の窓で中央の欠損は None のまま、両端は窓内の値だけで平均されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_moving_average_uses_only_present_frames(self) -> None:
        series = JointSeries("elbow", (_obs(0.0), _missing(), _obs(6.0)))
        cleaned = clean_joint_series(
            series, CleanOptions(min_confidence=0.0, max_gap_frames=0, smoothing_radius=1)
        )
        self.assertEqual(cleaned.frames[0].position, (0.0, 0.0, 0.0))
        self.assertIsNone(cleaned.frames[1].position)
        self.assertEqual(cleaned.frames[2].position, (6.0, 0.0, 0.0))

    # {
    #   責務: [test_moving_average_smooths_a_spike: 窓幅1の移動平均で単発の跳ねが均されることを確認する]
    #   処理: [
    #     1: x=0,0,9,0,0 の時系列を作り、半径1で平滑化する
    #     2: 中央の 9 が 3 に均され、窓の端は窓内の平均になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_moving_average_smooths_a_spike(self) -> None:
        series = JointSeries("hand", tuple(_obs(x) for x in (0.0, 0.0, 9.0, 0.0, 0.0)))
        cleaned = clean_joint_series(
            series, CleanOptions(min_confidence=0.0, max_gap_frames=0, smoothing_radius=1)
        )
        self.assertEqual(
            [frame.position[0] for frame in cleaned.frames],
            [0.0, 3.0, 3.0, 3.0, 0.0],
        )

    # {
    #   責務: [test_zero_radius_keeps_values: 平滑化半径0では値が変わらないことを確認する]
    #   処理: [
    #     1: 小数を含む観測値の時系列を作る
    #     2: 半径0で後処理し、位置がそのまま残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_zero_radius_keeps_values(self) -> None:
        series = JointSeries("neck", (_obs(0.1), _obs(0.7), _obs(-2.5)))
        cleaned = clean_joint_series(
            series, CleanOptions(min_confidence=0.0, max_gap_frames=0, smoothing_radius=0)
        )
        self.assertEqual([frame.position[0] for frame in cleaned.frames], [0.1, 0.7, -2.5])

    # {
    #   責務: [test_cleaning_is_deterministic_and_does_not_mutate_input: 同じ入力で同じ結果になり、入力が変わらないことを確認する]
    #   処理: [
    #     1: 欠損と低信頼度を含む時系列を作り、同じ設定で2回後処理する
    #     2: 2回の結果が一致し、元の観測値の tuple が変わっていないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cleaning_is_deterministic_and_does_not_mutate_input(self) -> None:
        observations = (_obs(0.0), _obs(1.0, 0.1), _missing(), _obs(3.0), _obs(4.5))
        series = JointSeries("spine", observations)
        options = CleanOptions(min_confidence=0.5, max_gap_frames=2, smoothing_radius=1)
        first = clean_joint_series(series, options)
        second = clean_joint_series(series, options)
        self.assertEqual(first, second)
        self.assertEqual(series.observations, observations)

    # {
    #   責務: [test_empty_series_returns_empty_frames: 空の時系列は空の結果になることを確認する]
    #   処理: [
    #     1: 観測値が0件の JointSeries を後処理する
    #     2: frames が空になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_series_returns_empty_frames(self) -> None:
        cleaned = clean_joint_series(JointSeries("empty", ()), CleanOptions())
        self.assertEqual(cleaned.frames, ())

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な信頼度・位置・設定値を ValueError で拒否することを確認する]
    #   処理: [
    #     1: 範囲外の信頼度、NaN の位置、要素数不正の位置、bool の半径、負の欠損長を順に与える
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            JointObservation(position=(0.0, 0.0, 0.0), confidence=1.5)
        with self.assertRaises(ValueError):
            JointObservation(position=(float("nan"), 0.0, 0.0), confidence=0.5)
        with self.assertRaises(ValueError):
            JointObservation(position=(0.0, 0.0), confidence=0.5)
        with self.assertRaises(ValueError):
            CleanOptions(smoothing_radius=True)
        with self.assertRaises(ValueError):
            CleanOptions(max_gap_frames=-1)
        with self.assertRaises(ValueError):
            JointSeries("", ())

    # {
    #   責務: [test_invalid_frame_source_is_rejected: 未知の由来と位置の矛盾を ValueError で拒否することを確認する]
    #   処理: [
    #     1: 未知の由来を持つ CleanedJointFrame を作る
    #     2: observed なのに位置が None のフレームを作る
    #     3: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_frame_source_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            CleanedJointFrame(position=(0.0, 0.0, 0.0), source="guessed")
        with self.assertRaises(ValueError):
            CleanedJointFrame(position=None, source=SOURCE_OBSERVED)


if __name__ == "__main__":
    unittest.main()
