from __future__ import annotations

import unittest

from comfyui_support_tools.shared.motion.lip_sync_keyframes import (
    JAPANESE_VOWEL_MORPHS,
    LipSyncSettings,
    PhonemeSegment,
    VolumeSample,
    build_mouth_keyframes,
    phoneme_to_mouth_morph,
)
from comfyui_support_tools.shared.motion.vmd_format import VmdMorphFrame

# 音量が常に最大の曲線（0秒から5秒まで）。
_LOUD_CURVE = (VolumeSample(0.0, 1.0), VolumeSample(5.0, 1.0))


# {
#   責務: [LipSyncKeyframeTests: 音素から口形キーフレームを作る処理の振る舞いを確認する]
#   フィールド: [なし: 各testで入力を作る]
# }
class LipSyncKeyframeTests(unittest.TestCase):
    # {
    #   責務: [_weights_by_morph: キーフレーム列をモーフ名ごとの（フレーム, 重み）の列にまとめる]
    #   処理: [1: モーフ名ごとに振り分ける 2: 各列をフレーム順に並べる]
    #   引数: [frames: VmdMorphFrameの列]
    #   戻り値: [モーフ名をキーにした（フレーム, 重み）の列の辞書]
    # }
    def _weights_by_morph(self, frames):
        result: dict[str, list[tuple[int, float]]] = {}
        for frame in frames:
            result.setdefault(frame.name, []).append((frame.frame, frame.weight))
        return result

    # {
    #   責務: [test_phoneme_vowels_map_to_japanese_morphs: 母音のみ日本語モーフへ対応することを確認する]
    #   処理: [1: a/i/u/e/oの対応を確認する 2: 子音・無音・未知の音素はNoneになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_phoneme_vowels_map_to_japanese_morphs(self):
        self.assertEqual(phoneme_to_mouth_morph("a"), "あ")
        self.assertEqual(phoneme_to_mouth_morph(" I "), "い")
        self.assertEqual(phoneme_to_mouth_morph("u"), "う")
        self.assertEqual(phoneme_to_mouth_morph("e"), "え")
        self.assertEqual(phoneme_to_mouth_morph("O"), "お")
        for phoneme in ("k", "n", "sil", "", "xyz"):
            self.assertIsNone(phoneme_to_mouth_morph(phoneme))
        self.assertEqual(JAPANESE_VOWEL_MORPHS, ("あ", "い", "う", "え", "お"))

    # {
    #   責務: [test_single_vowel_ramps_with_stride_and_closes_at_end: 1つの母音が stride 間隔で開き、終了で閉じることを確認する]
    #   処理: [1: 0秒から1秒の「a」を音量最大で作る 2: 30fps・stride 3 のキーフレームを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_single_vowel_ramps_with_stride_and_closes_at_end(self):
        frames = build_mouth_keyframes(
            [PhonemeSegment("a", 0.0, 1.0)], _LOUD_CURVE, LipSyncSettings(fps=30)
        )
        weights = self._weights_by_morph(frames)
        self.assertEqual(list(weights), ["あ"])
        self.assertEqual(
            [frame for frame, _ in weights["あ"]], [0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30]
        )
        for _, weight in weights["あ"][:-1]:
            self.assertAlmostEqual(weight, 1.0)
        self.assertEqual(weights["あ"][-1], (30, 0.0))

    # {
    #   責務: [test_volume_scales_open_amount: 音量に比例して開口量が決まり、max_openで上限が決まることを確認する]
    #   処理: [1: 音量0.5の区間をmax_open 0.8で作る 2: 重みが0.4になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_volume_scales_open_amount(self):
        frames = build_mouth_keyframes(
            [PhonemeSegment("i", 0.0, 1.0)],
            (VolumeSample(0.0, 0.5), VolumeSample(5.0, 0.5)),
            LipSyncSettings(fps=30, max_open=0.8, frame_stride=10),
        )
        weights = self._weights_by_morph(frames)
        self.assertEqual(weights["い"][0], (0, 0.4))
        self.assertEqual(weights["い"][-1], (30, 0.0))

    # {
    #   責務: [test_silent_volume_keeps_mouth_closed: 無音閾値未満の区間では口を開けないことを確認する]
    #   処理: [1: 音量0.01の区間を作る 2: すべての重みが0.0になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_silent_volume_keeps_mouth_closed(self):
        frames = build_mouth_keyframes(
            [PhonemeSegment("a", 0.0, 1.0)],
            (VolumeSample(0.0, 0.01), VolumeSample(5.0, 0.01)),
            LipSyncSettings(silence_threshold=0.05),
        )
        self.assertTrue(all(frame.weight == 0.0 for frame in frames))

    # {
    #   責務: [test_volume_is_linearly_interpolated_between_samples: 音量曲線の2点の間を線形補間することを確認する]
    #   処理: [1: 0秒0.0から1秒1.0の曲線で「a」を作る 2: 0.5秒の地点（15フレーム）の重みが0.5になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_volume_is_linearly_interpolated_between_samples(self):
        frames = build_mouth_keyframes(
            [PhonemeSegment("a", 0.0, 1.0)],
            (VolumeSample(0.0, 0.0), VolumeSample(1.0, 1.0)),
            LipSyncSettings(fps=30, frame_stride=15),
        )
        weights = dict(self._weights_by_morph(frames)["あ"])
        self.assertAlmostEqual(weights[15], 0.5)
        self.assertEqual(weights[30], 0.0)

    # {
    #   責務: [test_consonant_gap_closes_previous_vowel_before_next_vowel: 子音の区間を挟んで母音が閉じてから次の母音が開くことを確認する]
    #   処理: [1: 「a」0から0.5秒、「k」0.5から0.6秒、「i」0.6から1.0秒を作る 2: あの終了（15フレーム）といの開始（18フレーム）を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_consonant_gap_closes_previous_vowel_before_next_vowel(self):
        frames = build_mouth_keyframes(
            [
                PhonemeSegment("a", 0.0, 0.5),
                PhonemeSegment("k", 0.5, 0.6),
                PhonemeSegment("i", 0.6, 1.0),
            ],
            _LOUD_CURVE,
            LipSyncSettings(fps=30, frame_stride=100),
        )
        weights = self._weights_by_morph(frames)
        self.assertEqual(weights["あ"], [(0, 1.0), (15, 0.0)])
        self.assertEqual(weights["い"], [(18, 1.0), (30, 0.0)])

    # {
    #   責務: [test_repeated_vowel_keeps_reopen_key_at_boundary: 同じ母音が連続する時、境界の閉じるキーが次の開くキーで上書きされることを確認する]
    #   処理: [1: 「a」0から0.5秒と0.5から1.0秒を作る 2: 境界の15フレームで重みが開いた値になり、重複キーが無いことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_repeated_vowel_keeps_reopen_key_at_boundary(self):
        frames = build_mouth_keyframes(
            [PhonemeSegment("a", 0.0, 0.5), PhonemeSegment("a", 0.5, 1.0)],
            _LOUD_CURVE,
            LipSyncSettings(fps=30, frame_stride=100),
        )
        weights = self._weights_by_morph(frames)["あ"]
        self.assertEqual([frame for frame, _ in weights], [0, 15, 30])
        self.assertEqual(weights[1], (15, 1.0))

    # {
    #   責務: [test_output_is_sorted_by_frame_then_vowel_order: 出力がフレーム順、同じフレームではあいうえお順になることを確認する]
    #   処理: [1: 「a」0から0.5秒と「o」0.5から1.0秒を作る 2: 15フレームの「あ」の終了と「お」の開始が同じフレームで、あが先に並ぶことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_is_sorted_by_frame_then_vowel_order(self):
        frames = build_mouth_keyframes(
            [PhonemeSegment("a", 0.0, 0.5), PhonemeSegment("o", 0.5, 1.0)],
            _LOUD_CURVE,
            LipSyncSettings(fps=30, frame_stride=100),
        )
        keys = [(frame.frame, frame.name) for frame in frames]
        self.assertIn((15, "あ"), keys)
        self.assertIn((15, "お"), keys)
        self.assertLess(keys.index((15, "あ")), keys.index((15, "お")))
        self.assertEqual(
            keys, sorted(keys, key=lambda key: (key[0], JAPANESE_VOWEL_MORPHS.index(key[1])))
        )
        self.assertTrue(all(isinstance(frame, VmdMorphFrame) for frame in frames))

    # {
    #   責務: [test_all_five_vowels_are_produced: あいうえおの全ての母音がモーフとして出力されることを確認する]
    #   処理: [1: 5母音を順に並べて作る 2: 出力のモーフ名が5種類そろうことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_five_vowels_are_produced(self):
        segments = [
            PhonemeSegment(v, index * 0.5, index * 0.5 + 0.5) for index, v in enumerate("aiueo")
        ]
        frames = build_mouth_keyframes(segments, _LOUD_CURVE, LipSyncSettings(frame_stride=100))
        self.assertEqual({frame.name for frame in frames}, set(JAPANESE_VOWEL_MORPHS))

    # {
    #   責務: [test_very_short_segment_gets_at_least_one_frame: 1フレーム未満の母音でも開始と終了が別フレームになることを確認する]
    #   処理: [1: 0.001秒の「a」を作る 2: 開始0フレームと終了1フレームのキーになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_very_short_segment_gets_at_least_one_frame(self):
        frames = build_mouth_keyframes([PhonemeSegment("a", 0.0, 0.001)], _LOUD_CURVE)
        self.assertEqual([(frame.frame, frame.weight) for frame in frames], [(0, 1.0), (1, 0.0)])

    # {
    #   責務: [test_empty_segments_return_empty_tuple: 音素が無い時は空の結果を返すことを確認する]
    #   処理: [1: 音素区間を空にして作る 2: 空のtupleが返ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_segments_return_empty_tuple(self):
        self.assertEqual(build_mouth_keyframes([], _LOUD_CURVE), ())

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な区間・音量曲線・調整値を拒否することを確認する]
    #   処理: [1: 逆順・重なり・負の開始・空の音量曲線・非昇順の時刻・範囲外の調整値を与える 2: それぞれValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self):
        bad_segments = [
            [PhonemeSegment("a", 1.0, 0.5)],
            [PhonemeSegment("a", 0.0, 1.0), PhonemeSegment("i", 0.5, 1.5)],
            [PhonemeSegment("a", -0.1, 0.5)],
            [PhonemeSegment("a", 0.0, float("nan"))],
        ]
        for segments in bad_segments:
            with self.subTest(segments=segments):
                with self.assertRaises(ValueError):
                    build_mouth_keyframes(segments, _LOUD_CURVE)

        with self.assertRaises(ValueError):
            build_mouth_keyframes([PhonemeSegment("a", 0.0, 1.0)], ())
        with self.assertRaises(ValueError):
            build_mouth_keyframes(
                [PhonemeSegment("a", 0.0, 1.0)],
                (VolumeSample(1.0, 0.5), VolumeSample(0.5, 0.5)),
            )
        with self.assertRaises(ValueError):
            build_mouth_keyframes([PhonemeSegment("a", 0.0, 1.0)], (VolumeSample(0.0, 1.5),))

        # 不正な調整値は LipSyncSettings の生成時に拒否される。
        bad_setting_kwargs = (
            {"fps": 0},
            {"fps": True},
            {"frame_stride": 0},
            {"max_open": 0.0},
            {"max_open": 1.2},
            {"silence_threshold": 1.0},
        )
        for kwargs in bad_setting_kwargs:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    LipSyncSettings(**kwargs)


if __name__ == "__main__":
    unittest.main()
