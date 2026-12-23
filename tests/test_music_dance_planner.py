"""Tests for the pure music dance planner (beat/energy to choreography section plan)."""

import unittest
from itertools import pairwise

from src.comfyui_support_tools.shared.music_dance_planner import (
    INTENSITY_CALM,
    INTENSITY_HIGH,
    INTENSITY_MID,
    MOVEMENT_BY_INTENSITY,
    ChoreographyPlan,
    PlanSection,
    plan_choreography,
)

# 120 BPM 相当（拍間隔0.5秒）の拍時刻を n 個作る
_BEATS_120 = [i * 0.5 for i in range(16)]


# {
# 責務: [ _step_energy: 前半を低強度、後半を高強度にした拍ごとの強度列を作る ]
# 処理: [ 1: 前半 low 拍を並べる, 2: 後半 high 拍を並べる ]
# 引数: [ low: 前半の強度, high: 後半の強度, half: 前半・後半それぞれの拍数 ]
# 戻り値: [ list[float]: 拍ごとの強度列 ]
# }
def _step_energy(low: float, high: float, half: int) -> list[float]:
    return [low] * half + [high] * half


# {
# 責務: [ PlanChoreographyTest: 振付区間計画の区間分割・時刻・強度・再利用・検証を確認する ]
# 処理: [ 1: 強度の段差で区間が分かれることを確認する, 2: 区間の時刻が拍時刻と一致することを確認する, 3: BPMを推定・指定できることを確認する, 4: 強度区分と動きの種類を確認する, 5: 同じ区分と拍数の区間が振付を再利用することを確認する, 6: 不正入力で ValueError になることを確認する ]
# フィールド: [ なし（unittest.TestCase を継承する） ]
# }
class PlanChoreographyTest(unittest.TestCase):
    # {
    # 責務: [ test_energy_step_splits_at_beat_boundary: 区間分割が強度の段差の拍で分かれることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_energy_step_splits_at_beat_boundary(self) -> None:
        # 前半8拍と後半8拍の段差は、拍8の位置で区間が分かれる
        energy = _step_energy(0.1, 1.0, 8)
        plan = plan_choreography(_BEATS_120, energy, 2, 8, 0.3)
        self.assertIsInstance(plan, ChoreographyPlan)
        self.assertEqual(plan.beat_count, 16)
        boundaries = [(s.start_beat, s.end_beat) for s in plan.sections]
        self.assertEqual(boundaries[0][0], 0)
        self.assertEqual(boundaries[-1][1], 16)
        for (_, prev_end), (next_start, _) in pairwise(boundaries):
            self.assertEqual(prev_end, next_start)
        self.assertIn(8, [s.start_beat for s in plan.sections])

    # {
    # 責務: [ test_section_times_match_beat_times: 区間の開始・終了時刻が拍時刻と一致することを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_section_times_match_beat_times(self) -> None:
        # 区間の開始時刻は開始拍の時刻、終了時刻は終了拍の時刻（最後は拍間隔を足す）
        energy = _step_energy(0.1, 1.0, 8)
        plan = plan_choreography(_BEATS_120, energy, 2, 8, 0.3)
        for section in plan.sections:
            self.assertAlmostEqual(section.start_time, _BEATS_120[section.start_beat])
            if section.end_beat < 16:
                self.assertAlmostEqual(section.end_time, _BEATS_120[section.end_beat])
        self.assertAlmostEqual(plan.sections[-1].end_time, _BEATS_120[-1] + 0.5)

    # {
    # 責務: [ test_bpm_is_estimated_from_beat_spacing: 拍間隔からBPMが推定されることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bpm_is_estimated_from_beat_spacing(self) -> None:
        # 拍間隔0.5秒からBPM 120 を推定する
        plan = plan_choreography(_BEATS_120, [1.0] * 16, 2, 8, 0.3)
        self.assertAlmostEqual(plan.bpm, 120.0)

    # {
    # 責務: [ test_explicit_bpm_is_kept: 指定されたBPMが推定値より優先されることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_explicit_bpm_is_kept(self) -> None:
        # 指定されたBPMは推定値より優先する
        plan = plan_choreography(_BEATS_120, [1.0] * 16, 2, 8, 0.3, bpm=100.0)
        self.assertEqual(plan.bpm, 100.0)

    # {
    # 責務: [ test_intensity_tiers_and_movement_types: 強度区分と動きの種類の対応を確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_intensity_tiers_and_movement_types(self) -> None:
        # 最大値に対する平均の比で calm / high が決まり、動きの種類は区分に対応する
        energy = _step_energy(0.1, 1.0, 8)
        plan = plan_choreography(_BEATS_120, energy, 2, 8, 0.3)
        tiers = [s.intensity for s in plan.sections]
        self.assertEqual(tiers[0], INTENSITY_CALM)
        self.assertEqual(tiers[-1], INTENSITY_HIGH)
        for section in plan.sections:
            self.assertEqual(section.movement_type, MOVEMENT_BY_INTENSITY[section.intensity])

    # {
    # 責務: [ test_all_zero_energy_is_calm: 全強度が0の場合に全区間がcalmになることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_all_zero_energy_is_calm(self) -> None:
        # 最大値が0の強度列は全区間 calm になる
        plan = plan_choreography(_BEATS_120, [0.0] * 16, 2, 8, 0.3)
        self.assertTrue(all(s.intensity == INTENSITY_CALM for s in plan.sections))

    # {
    # 責務: [ test_mid_intensity_is_detected: 中間の強度がmidに区分されることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_mid_intensity_is_detected(self) -> None:
        # 最大値の半分程度の区間は mid になる
        energy = [1.0] * 4 + [0.5] * 4 + [0.5] * 4 + [1.0] * 4
        plan = plan_choreography(_BEATS_120, energy, 4, 8, 0.3)
        self.assertIn(INTENSITY_MID, [s.intensity for s in plan.sections])

    # {
    # 責務: [ test_repeated_section_reuses_motif: 同じ区分・拍数の区間が振付番号を共有することを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_repeated_section_reuses_motif(self) -> None:
        # 同じ区分・同じ拍数の区間は、最初の区間の番号を振付番号として共有する
        energy = [1.0] * 4 + [0.1] * 4 + [1.0] * 4 + [0.1] * 4
        plan = plan_choreography(_BEATS_120, energy, 4, 8, 0.3)
        self.assertGreaterEqual(len(plan.sections), 2)
        first = plan.sections[0]
        for section in plan.sections[1:]:
            if section.intensity == first.intensity and section.beat_count == first.beat_count:
                self.assertEqual(section.motif_id, first.motif_id)

    # {
    # 責務: [ test_different_tiers_use_different_motifs: 異なる強度区分の区間が振付番号を共有しないことを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_different_tiers_use_different_motifs(self) -> None:
        # 強度区分が異なる区間は同じ振付番号にならない
        energy = _step_energy(0.1, 1.0, 8)
        plan = plan_choreography(_BEATS_120, energy, 2, 8, 0.3)
        by_tier: dict[str, set[int]] = {}
        for section in plan.sections:
            by_tier.setdefault(section.intensity, set()).add(section.motif_id)
        motif_sets = list(by_tier.values())
        for i, left in enumerate(motif_sets):
            for right in motif_sets[i + 1 :]:
                self.assertTrue(left.isdisjoint(right))

    # {
    # 責務: [ test_to_dict_contains_plain_values: to_dictが基本型だけの辞書を返すことを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_to_dict_contains_plain_values(self) -> None:
        # to_dict は基本型だけの辞書を返し、区間数が一致する
        plan = plan_choreography(_BEATS_120, _step_energy(0.1, 1.0, 8), 2, 8, 0.3)
        data = plan.to_dict()
        self.assertEqual(data["beat_count"], 16)
        self.assertEqual(len(data["sections"]), len(plan.sections))
        self.assertIsInstance(data["sections"][0], dict)
        self.assertIsInstance(plan.sections[0], PlanSection)

    # {
    # 責務: [ test_single_beat_requires_bpm: 拍が1つの場合はBPM指定が必要で、指定すれば計画できることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_single_beat_requires_bpm(self) -> None:
        # 拍が1つだけでは拍間隔からBPMを推定できない
        with self.assertRaises(ValueError):
            plan_choreography([0.0], [1.0], 1, 2, 0.1)
        plan = plan_choreography([0.0], [1.0], 1, 2, 0.1, bpm=90.0)
        self.assertEqual(plan.bpm, 90.0)

    # {
    # 責務: [ test_invalid_inputs_raise: 不正な入力がValueErrorになることを確認する ]
    # 処理: [ 1: テスト対象の関数を呼び出す, 2: 期待する結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_inputs_raise(self) -> None:
        # 不正な入力は ValueError にする
        cases = [
            ([], [], 2, 8, 0.3, None),
            ([0.0, 0.0, 1.0], [1.0] * 3, 2, 8, 0.3, None),
            ([0.0, 0.5, 1.0], [1.0] * 2, 2, 8, 0.3, None),
            ([0.0, 0.5, 1.0], [1.0] * 3, 2, 8, 0.3, 0.0),
            ([0.0, 0.5, 1.0], [1.0] * 3, 2, 8, 0.3, True),
            ([-0.5, 0.0, 0.5], [1.0] * 3, 2, 8, 0.3, None),
            ([0.0, 0.5, 1.0], [1.0, -1.0, 1.0], 2, 8, 0.3, None),
            ([0.0, 0.5, 1.0], [1.0] * 3, 2, 3, 0.3, None),
        ]
        for beats, energy, min_b, max_b, threshold, bpm in cases:
            with self.subTest(beats=beats, energy=energy, bpm=bpm):
                with self.assertRaises(ValueError):
                    plan_choreography(beats, energy, min_b, max_b, threshold, bpm=bpm)


if __name__ == "__main__":
    unittest.main()
