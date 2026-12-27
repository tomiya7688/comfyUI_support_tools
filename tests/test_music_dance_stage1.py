from __future__ import annotations

import unittest
from fractions import Fraction

from comfyui_support_tools.shared.music_dance.choreography_plan import (
    SectionSpec,
    build_choreography_sequence,
)
from comfyui_support_tools.shared.music_dance.timing import (
    BeatGrid,
    bar_start_frame,
    beat_start_frame,
    seconds_to_frame,
)


# {
#   責務: [MusicDanceTimingTests: 拍・小節の時刻からフレーム番号への変換を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class MusicDanceTimingTests(unittest.TestCase):
    # {
    #   責務: [test_beat_and_bar_frames_for_exact_tempo: 整数で割り切れるテンポで拍と小節のフレームを確認する]
    #   処理: [
    #     1: 120bpm・4/4・24fpsの格子で拍3と小節1の開始フレームを求める
    #     2: 拍3は1.5秒で36フレーム、小節1は2.0秒で48フレームになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_beat_and_bar_frames_for_exact_tempo(self) -> None:
        grid = BeatGrid(bpm=120.0, beats_per_bar=4)
        self.assertEqual(beat_start_frame(grid, 3, 24), 36)
        self.assertEqual(bar_start_frame(grid, 1, 24), 48)

    # {
    #   責務: [test_bar_uses_beats_per_bar: 小節の開始が拍子の分子に従うことを確認する]
    #   処理: [
    #     1: 120bpm・3/4・30fpsの格子で小節2の開始を求める
    #     2: 小節2は先頭から6拍目で3.0秒、30fpsで90フレームになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_bar_uses_beats_per_bar(self) -> None:
        grid = BeatGrid(bpm=120.0, beats_per_bar=3)
        self.assertEqual(bar_start_frame(grid, 2, 30), 90)

    # {
    #   責務: [test_half_frame_rounds_up: 半フレーム境界を切り上げることを確認する]
    #   処理: [
    #     1: 0.25秒を2fpsに換算すると0.5フレームになり、1へ切り上げられることを確認する
    #     2: 0.58秒（浮動小数で0.58×25が14.5になる値）を25fpsで15フレームへ丸めることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_half_frame_rounds_up(self) -> None:
        self.assertEqual(seconds_to_frame(Fraction(1, 4), 2), 1)
        grid = BeatGrid(bpm=60.0, first_beat_seconds=0.58)
        self.assertEqual(beat_start_frame(grid, 0, 25), 15)

    # {
    #   責務: [test_non_integer_tempo_is_exact: 小数のBPMでも誤差なく時刻を求めることを確認する]
    #   処理: [
    #     1: 90bpm・fps 30で拍1の時刻は2/3秒なので20フレームになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_integer_tempo_is_exact(self) -> None:
        grid = BeatGrid(bpm=90.0)
        self.assertEqual(beat_start_frame(grid, 1, 30), 20)

    # {
    #   責務: [test_invalid_grid_values_are_rejected: 不正な拍格子の値が拒否されることを確認する]
    #   処理: [
    #     1: bpmの範囲外・非有限値、拍子の範囲外、先頭拍の負値、bool型を拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_grid_values_are_rejected(self) -> None:
        invalid_grids = [
            dict(bpm=0.0),
            dict(bpm=400.0),
            dict(bpm=float("nan")),
            dict(bpm=True),
            dict(bpm=120.0, beats_per_bar=0),
            dict(bpm=120.0, beats_per_bar=13),
            dict(bpm=120.0, beats_per_bar=True),
            dict(bpm=120.0, first_beat_seconds=-0.1),
        ]
        for kwargs in invalid_grids:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                BeatGrid(**kwargs)

    # {
    #   責務: [test_invalid_index_and_fps_are_rejected: 不正な番号とfpsが拒否されることを確認する]
    #   処理: [
    #     1: 負の拍番号、小数の小節番号、範囲外のfps、bool型のfpsを拒否する
    #     2: 負の時刻を拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_index_and_fps_are_rejected(self) -> None:
        grid = BeatGrid(bpm=120.0)
        with self.assertRaises(ValueError):
            beat_start_frame(grid, -1, 24)
        with self.assertRaises(ValueError):
            bar_start_frame(grid, 1.0, 24)  # type: ignore[arg-type]
        for fps in (0, 121, True):
            with self.subTest(fps=fps), self.assertRaises(ValueError):
                beat_start_frame(grid, 0, fps)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            seconds_to_frame(Fraction(-1, 2), 24)


# {
#   責務: [MusicDanceChoreographyTests: 区間分割と振付セグメントの並びを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class MusicDanceChoreographyTests(unittest.TestCase):
    # {
    #   責務: [_song_sections: 繰り返しを含む標準的な区間列を作る]
    #   処理: [1: intro・verse・chorus・verse・chorus・outro の区間列を返す]
    #   引数: []
    #   戻り値: [曲順に並んだ SectionSpec のタプル]
    # }
    def _song_sections(self) -> tuple[SectionSpec, ...]:
        return (
            SectionSpec("intro", 4),
            SectionSpec("verse", 8),
            SectionSpec("chorus", 8),
            SectionSpec("verse", 8),
            SectionSpec("chorus", 8),
            SectionSpec("outro", 4),
        )

    # {
    #   責務: [test_segments_cover_song_without_gaps: 区間が隙間や重なりなく曲全体を覆うことを確認する]
    #   処理: [
    #     1: 120bpm・4/4・24fpsで標準的な区間列を配置する
    #     2: 総フレーム数が40小節（1920フレーム）になることを確認する
    #     3: 各セグメントの終了が次の開始と一致し、フレーム数の合計が総数と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_segments_cover_song_without_gaps(self) -> None:
        sequence = build_choreography_sequence(
            self._song_sections(), BeatGrid(bpm=120.0), 24, ("A", "B", "C")
        )
        self.assertEqual(sequence.total_frames, 1920)
        self.assertEqual(sequence.segments[0].start_frame, 0)
        for previous, current in zip(sequence.segments, sequence.segments[1:], strict=False):
            self.assertEqual(previous.end_frame, current.start_frame)
        self.assertEqual(
            sum(segment.frame_count for segment in sequence.segments),
            sequence.total_frames,
        )

    # {
    #   責務: [test_repeated_label_reuses_first_movement: 繰り返す区間が最初の動きを再利用することを確認する]
    #   処理: [
    #     1: パレット A,B,C で標準的な区間列を配置する
    #     2: 初出のラベルへパレットを出現順に割り当て、outroは4番目の初出としてAに戻ることを確認する
    #     3: 2回目のverseとchorusが初出と同じ動きで、reuses_motifがTrueになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_repeated_label_reuses_first_movement(self) -> None:
        sequence = build_choreography_sequence(
            self._song_sections(), BeatGrid(bpm=120.0), 24, ("A", "B", "C")
        )
        self.assertEqual(
            sequence.movement_by_label(),
            {"intro": "A", "verse": "B", "chorus": "C", "outro": "A"},
        )
        repeated = [s for s in sequence.segments if s.occurrence > 1]
        self.assertEqual([s.section_label for s in repeated], ["verse", "chorus"])
        self.assertTrue(all(s.reuses_motif for s in repeated))
        self.assertEqual([s.movement for s in repeated], ["B", "C"])
        self.assertFalse(sequence.segments[0].reuses_motif)

    # {
    #   責務: [test_placement_is_deterministic: 同じ入力から同じ配置が得られることを確認する]
    #   処理: [
    #     1: 同じ区間列・格子・パレットで2回配置する
    #     2: 両方の結果が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_placement_is_deterministic(self) -> None:
        first = build_choreography_sequence(
            self._song_sections(), BeatGrid(bpm=128.5, beats_per_bar=3), 25, ("A", "B")
        )
        second = build_choreography_sequence(
            self._song_sections(), BeatGrid(bpm=128.5, beats_per_bar=3), 25, ("A", "B")
        )
        self.assertEqual(first, second)

    # {
    #   責務: [test_zero_frame_segment_is_rejected: 0フレームになる区間を拒否することを確認する]
    #   処理: [
    #     1: 300bpm・1拍子・1fpsでは1小節の0.2秒が0フレームへ丸まるため、ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_zero_frame_segment_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_choreography_sequence(
                (SectionSpec("a", 1),),
                BeatGrid(bpm=300.0, beats_per_bar=1),
                1,
                ("X",),
            )

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な区間・パレット・fpsが拒否されることを確認する]
    #   処理: [
    #     1: 空の区間列、空のパレット、重複したパレット、空ラベル、小節数の範囲外、非SectionSpecを拒否する
    #     2: 範囲外のfpsを拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        grid = BeatGrid(bpm=120.0)
        with self.assertRaises(ValueError):
            build_choreography_sequence((), grid, 24, ("A",))
        with self.assertRaises(ValueError):
            build_choreography_sequence((SectionSpec("a", 1),), grid, 24, ())
        with self.assertRaises(ValueError):
            build_choreography_sequence((SectionSpec("a", 1),), grid, 24, ("A", "A"))
        with self.assertRaises(ValueError):
            build_choreography_sequence((SectionSpec("a", 1),), grid, 0, ("A",))
        with self.assertRaises(ValueError):
            build_choreography_sequence(("a",), grid, 24, ("A",))  # type: ignore[arg-type]
        for kwargs in (
            dict(label="", bar_count=1),
            dict(label="a", bar_count=0),
            dict(label="a", bar_count=257),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                SectionSpec(**kwargs)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
