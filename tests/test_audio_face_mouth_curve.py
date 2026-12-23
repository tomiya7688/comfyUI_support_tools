from __future__ import annotations

import unittest

from comfyui_support_tools.shared.audio_face.mouth_curve import (
    MOUTH_MORPH_ORDER,
    PhonemeSegment,
    VolumeSample,
    build_mouth_weight_curves,
    quantize_time_to_frame,
)


# {
#   責務: [_curve: 口形モーフ集合から指定モーフの曲線を取り出す]
#   処理: [
#     1: 曲線集合の各曲線を順に見る
#     2: モーフ名が一致する曲線を返す
#     3: 見つからなければ AssertionError にする
#   ]
#   引数: [
#     curve_set: MouthCurveSet
#     morph: 取り出す口形モーフ名
#   ]
#   戻り値: [curve: 一致したMouthMorphCurve]
# }
def _curve(curve_set, morph: str):
    for curve in curve_set.curves:
        if curve.morph == morph:
            return curve
    raise AssertionError(f"curve not found: {morph}")


# {
#   責務: [_weight_at: キーフレーム曲線から指定フレームの重みを求める]
#   処理: [
#     1: 先頭の重みを初期値にする
#     2: 指定フレーム以下のキーフレームの重みで順に上書きする
#     3: 最後に残った重みを返す（直前のキーの値を保持する）
#   ]
#   引数: [
#     curve: MouthMorphCurve
#     frame: 調べるフレーム番号
#   ]
#   戻り値: [weight: 指定フレームの重み]
# }
def _weight_at(curve, frame: int) -> float:
    value = curve.weights[0]
    for key_frame, weight in zip(curve.frames, curve.weights, strict=True):
        if key_frame <= frame:
            value = weight
    return value


# {
#   責務: [QuantizeTimeTests: 時刻からフレーム番号への量子化と入力検証を確認する]
#   フィールド: []
# }
class QuantizeTimeTests(unittest.TestCase):
    # {
    #   責務: [test_half_frame_rounds_up: 半フレーム境界を切り上げることを確認する]
    #   処理: [
    #     1: 0.05秒・30fps（1.5フレーム）が2になることを確認する
    #     2: 0.58秒・25fps（14.5フレーム）が15になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_half_frame_rounds_up(self) -> None:
        self.assertEqual(quantize_time_to_frame(0.05, 30), 2)
        self.assertEqual(quantize_time_to_frame(0.58, 25), 15)

    # {
    #   責務: [test_exact_frame_time_is_unchanged: ちょうどフレーム時刻が誤差なく同じ番号になることを確認する]
    #   処理: [
    #     1: 1.0秒・30fpsが30になることを確認する
    #     2: 0秒が0になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_exact_frame_time_is_unchanged(self) -> None:
        self.assertEqual(quantize_time_to_frame(1.0, 30), 30)
        self.assertEqual(quantize_time_to_frame(0, 30), 0)

    # {
    #   責務: [test_invalid_inputs_raise: 不正な時刻・fpsがValueErrorになることを確認する]
    #   処理: [
    #     1: 負の時刻がエラーになることを確認する
    #     2: NaNの時刻がエラーになることを確認する
    #     3: fps 0、真偽値のfpsがエラーになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_raise(self) -> None:
        with self.assertRaises(ValueError):
            quantize_time_to_frame(-0.1, 30)
        with self.assertRaises(ValueError):
            quantize_time_to_frame(float("nan"), 30)
        with self.assertRaises(ValueError):
            quantize_time_to_frame(1.0, 0)
        with self.assertRaises(ValueError):
            quantize_time_to_frame(1.0, True)  # type: ignore[arg-type]


# {
#   責務: [MouthWeightCurveTests: 音素・音量から口形モーフの重み曲線を作る結果と検証を確認する]
#   フィールド: []
# }
class MouthWeightCurveTests(unittest.TestCase):
    # {
    #   責務: [test_vowel_sequence_produces_keyframes: 母音の並びが順にキーフレーム化されることを確認する]
    #   処理: [
    #     1: 0〜1秒が a、1〜2秒が i、2〜3秒が u の音素列を作る（10fps、長さ3秒）
    #     2: 総フレーム数が31で、モーフの順序が あいうえお であることを確認する
    #     3: あ・い の重みが期待どおりのキーフレームになることを確認する
    #     4: 音素のない区間は母音のモーフが0になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_vowel_sequence_produces_keyframes(self) -> None:
        segments = [
            PhonemeSegment(0.0, 1.0, "a"),
            PhonemeSegment(1.0, 2.0, "i"),
            PhonemeSegment(2.0, 3.0, "u"),
        ]
        volumes = [VolumeSample(0.0, 1.0), VolumeSample(3.0, 1.0)]
        result = build_mouth_weight_curves(segments, volumes, fps=10, duration_seconds=3.0)

        self.assertEqual(result.frame_count, 31)
        self.assertEqual(result.fps, 10)
        self.assertEqual(tuple(c.morph for c in result.curves), MOUTH_MORPH_ORDER)
        self.assertEqual(_curve(result, "あ").frames, (0, 10, 30))
        self.assertEqual(_curve(result, "あ").weights, (1.0, 0.0, 0.0))
        self.assertEqual(_curve(result, "い").frames, (0, 10, 20, 30))
        self.assertEqual(_curve(result, "い").weights, (0.0, 1.0, 0.0, 0.0))
        self.assertEqual(_weight_at(_curve(result, "お"), 15), 0.0)

    # {
    #   責務: [test_volume_scales_weight_by_linear_interpolation: 音量が線形補間で重みに掛かることを確認する]
    #   処理: [
    #     1: 0〜1秒の母音aに、音量0から1へ上がる音量点を与える（10fps、長さ1秒）
    #     2: 5フレーム目（0.5秒）の あ の重みが0.5になることを確認する
    #     3: 9フレーム目の重みが0.9になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_volume_scales_weight_by_linear_interpolation(self) -> None:
        segments = [PhonemeSegment(0.0, 1.0, "a")]
        volumes = [VolumeSample(0.0, 0.0), VolumeSample(1.0, 1.0)]
        result = build_mouth_weight_curves(segments, volumes, fps=10, duration_seconds=1.0)
        morph_a = _curve(result, "あ")
        self.assertEqual(_weight_at(morph_a, 5), 0.5)
        self.assertEqual(_weight_at(morph_a, 9), 0.9)

    # {
    #   責務: [test_max_weight_limits_opening: 最大重みで口の開きの上限が抑えられることを確認する]
    #   処理: [
    #     1: 音量1の母音aを最大重み0.6で作る
    #     2: あ の最大重みが0.6になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_max_weight_limits_opening(self) -> None:
        segments = [PhonemeSegment(0.0, 1.0, "a")]
        volumes = [VolumeSample(0.0, 1.0)]
        result = build_mouth_weight_curves(
            segments, volumes, fps=10, duration_seconds=1.0, max_weight=0.6
        )
        self.assertEqual(max(_curve(result, "あ").weights), 0.6)

    # {
    #   責務: [test_consonant_and_silence_keep_mouth_closed: 子音・無音では全モーフが閉口のままになることを確認する]
    #   処理: [
    #     1: 子音 k の区間だけを持つ列を作る
    #     2: 全モーフのキーフレームが先頭と末尾だけで、重みが0になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_consonant_and_silence_keep_mouth_closed(self) -> None:
        segments = [PhonemeSegment(0.0, 1.0, "k")]
        volumes = [VolumeSample(0.0, 1.0)]
        result = build_mouth_weight_curves(segments, volumes, fps=10, duration_seconds=1.0)
        for curve in result.curves:
            self.assertEqual(curve.frames, (0, 10))
            self.assertEqual(curve.weights, (0.0, 0.0))

    # {
    #   責務: [test_same_input_gives_same_curves: 同じ入力から毎回同じ曲線が得られることを確認する]
    #   処理: [
    #     1: 同じ音素列と音量を2回与えて結果を作る
    #     2: 2回の結果が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_curves(self) -> None:
        segments = [PhonemeSegment(0.0, 0.7, "e"), PhonemeSegment(0.7, 1.4, "o")]
        volumes = [VolumeSample(0.0, 0.3), VolumeSample(1.4, 0.9)]
        first = build_mouth_weight_curves(segments, volumes, fps=24, duration_seconds=1.5)
        second = build_mouth_weight_curves(segments, volumes, fps=24, duration_seconds=1.5)
        self.assertEqual(first, second)

    # {
    #   責務: [test_invalid_arguments_raise: 不正な区間・音量・引数がValueErrorになることを確認する]
    #   処理: [
    #     1: 区間の終了が開始以下、音量が範囲外、時刻が逆順の場合を確認する
    #     2: 重なる区間、長さを超える区間、空の音量列を確認する
    #     3: fpsと最大重みの範囲外を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_arguments_raise(self) -> None:
        with self.assertRaises(ValueError):
            PhonemeSegment(1.0, 1.0, "a")
        with self.assertRaises(ValueError):
            VolumeSample(0.0, 1.5)
        volumes = [VolumeSample(0.0, 1.0)]
        overlapping = [PhonemeSegment(0.0, 1.0, "a"), PhonemeSegment(0.5, 1.5, "i")]
        with self.assertRaises(ValueError):
            build_mouth_weight_curves(overlapping, volumes, fps=10, duration_seconds=2.0)
        too_long = [PhonemeSegment(0.0, 2.0, "a")]
        with self.assertRaises(ValueError):
            build_mouth_weight_curves(too_long, volumes, fps=10, duration_seconds=1.0)
        with self.assertRaises(ValueError):
            build_mouth_weight_curves([], [], fps=10, duration_seconds=1.0)
        unordered = [VolumeSample(1.0, 0.5), VolumeSample(0.5, 0.5)]
        with self.assertRaises(ValueError):
            build_mouth_weight_curves([], unordered, fps=10, duration_seconds=1.0)
        with self.assertRaises(ValueError):
            build_mouth_weight_curves([], volumes, fps=0, duration_seconds=1.0)
        with self.assertRaises(ValueError):
            build_mouth_weight_curves([], volumes, fps=10, duration_seconds=1.0, max_weight=2.0)
