"""Tests for the deterministic digest segment selection (pure logic, stage 1 of Issue #284)."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.digest_selection import (
    DigestPlan,
    SegmentScore,
    select_digest_segments,
)


# {
# 責務: [ _seg: テスト用に区間スコアを作る ]
# 処理: [ 1: 引数からSegmentScoreを作る ]
# 引数: [ segment_id: 識別子, start_sec: 開始秒, end_sec: 終了秒, score: スコア ]
# 戻り値: [ SegmentScore: 作成した区間 ]
# }
def _seg(segment_id: str, start_sec: float, end_sec: float, score: float) -> SegmentScore:
    return SegmentScore(segment_id=segment_id, start_sec=start_sec, end_sec=end_sec, score=score)


# 2時間相当の動画を想定した、重なりや長さの異なる候補の集合
_SAMPLE = [
    _seg("a", 0.0, 30.0, 0.9),
    _seg("b", 30.0, 50.0, 0.4),
    _seg("c", 60.0, 120.0, 0.95),
    _seg("d", 100.0, 150.0, 0.8),
    _seg("e", 200.0, 215.0, 0.7),
    _seg("f", 300.0, 340.0, 0.6),
    _seg("g", 400.0, 401.5, 0.99),
]


# {
# 責務: [ SegmentScoreTest: SegmentScoreの生成時検証と正規化を確認する ]
# フィールド: [ なし ]
# }
class SegmentScoreTest(unittest.TestCase):
    # {
    # 責務: [ test_duration_and_float_normalization: 長さの算出と数値のfloat正規化を確認する ]
    # 処理: [ 1: 整数で作った区間の長さを確認する, 2: 型がfloatへ正規化されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duration_and_float_normalization(self) -> None:
        segment = _seg("x", 10, 25, 1)
        self.assertEqual(segment.duration_sec, 15.0)
        self.assertIsInstance(segment.start_sec, float)
        self.assertIsInstance(segment.score, float)

    # {
    # 責務: [ test_rejects_invalid_values: 不正な識別子・時刻・スコアを拒否することを確認する ]
    # 処理: [ 1: 空の識別子を拒否する, 2: 終了が開始以下の区間を拒否する, 3: 負の開始を拒否する, 4: NaNやboolのスコアを拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            _seg("", 0.0, 1.0, 0.5)
        with self.assertRaises(ValueError):
            _seg("x", 5.0, 5.0, 0.5)
        with self.assertRaises(ValueError):
            _seg("x", -1.0, 5.0, 0.5)
        with self.assertRaises(ValueError):
            _seg("x", 0.0, 5.0, float("nan"))
        with self.assertRaises(ValueError):
            _seg("x", 0.0, 5.0, True)


# {
# 責務: [ SelectDigestSegmentsTest: select_digest_segmentsの目標尺・決定性・空入力を確認する ]
# フィールド: [ なし ]
# }
class SelectDigestSegmentsTest(unittest.TestCase):
    # {
    # 責務: [ test_total_never_exceeds_target: 採用区間の合計が目標尺を超えないことを複数の目標尺で確認する ]
    # 処理: [ 1: 複数の目標尺で計画を作る, 2: 各計画の合計尺が目標尺以下かを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_total_never_exceeds_target(self) -> None:
        for target in (1.0, 10.0, 60.0, 90.5, 300.0, 1000.0):
            with self.subTest(target=target):
                plan = select_digest_segments(_SAMPLE, target)
                self.assertLessEqual(plan.total_duration_sec, target)
                self.assertEqual(plan.target_duration_sec, target)

    # {
    # 責務: [ test_same_input_same_result: 同じ入力と候補の並び順が違う入力で同じ計画になることを確認する ]
    # 処理: [ 1: 同じ入力で2回計画を作り一致を確認する, 2: 並び順を逆にした入力で一致を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_same_result(self) -> None:
        first = select_digest_segments(_SAMPLE, 180.0)
        second = select_digest_segments(_SAMPLE, 180.0)
        reversed_input = select_digest_segments(list(reversed(_SAMPLE)), 180.0)
        self.assertEqual(first, second)
        self.assertEqual(first, reversed_input)

    # {
    # 責務: [ test_empty_input_returns_empty_plan: 空の候補で区間が空の計画が返ることを確認する ]
    # 処理: [ 1: 空リストで計画を作る, 2: 区間が空で合計尺が0であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_input_returns_empty_plan(self) -> None:
        plan = select_digest_segments([], 300.0)
        self.assertIsInstance(plan, DigestPlan)
        self.assertEqual(plan.segments, ())
        self.assertEqual(plan.total_duration_sec, 0.0)

    # {
    # 責務: [ test_prefers_high_score_and_skips_overlap: 高スコアを優先し重なる区間を採用しないことを確認する ]
    # 処理: [ 1: 目標尺に収まる重なりのある候補で計画を作る, 2: 採用区間同士が重ならないことを確認する, 3: 最高スコアの区間が採用されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_prefers_high_score_and_skips_overlap(self) -> None:
        candidates = [
            _seg("high", 10.0, 40.0, 0.9),
            _seg("overlap", 20.0, 50.0, 0.8),
            _seg("low", 60.0, 80.0, 0.1),
        ]
        plan = select_digest_segments(candidates, 100.0)
        ids = [segment.segment_id for segment in plan.segments]
        self.assertIn("high", ids)
        self.assertNotIn("overlap", ids)
        self.assertIn("low", ids)
        for left, right in zip(plan.segments, plan.segments[1:], strict=False):
            self.assertLessEqual(left.end_sec, right.start_sec)

    # {
    # 責務: [ test_segments_are_chronological: 採用区間が時刻順に並ぶことを確認する ]
    # 処理: [ 1: スコア順と時刻順が逆の候補で計画を作る, 2: 採用区間の開始秒が昇順であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_segments_are_chronological(self) -> None:
        plan = select_digest_segments(_SAMPLE, 500.0)
        starts = [segment.start_sec for segment in plan.segments]
        self.assertEqual(starts, sorted(starts))
        self.assertGreater(len(plan.segments), 1)

    # {
    # 責務: [ test_segment_longer_than_target_is_skipped: 目標尺より長い区間は採用されないことを確認する ]
    # 処理: [ 1: 目標尺より長い高スコア区間を含めて計画を作る, 2: その区間が採用されないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_segment_longer_than_target_is_skipped(self) -> None:
        candidates = [_seg("long", 0.0, 500.0, 1.0), _seg("short", 600.0, 610.0, 0.1)]
        plan = select_digest_segments(candidates, 60.0)
        self.assertEqual([segment.segment_id for segment in plan.segments], ["short"])

    # {
    # 責務: [ test_rejects_invalid_target: 目標尺が正の有限な実数でない場合に拒否することを確認する ]
    # 処理: [ 1: 0、負数、NaN、boolを順に渡し拒否されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_target(self) -> None:
        for target in (0.0, -10.0, float("nan"), True):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    select_digest_segments(_SAMPLE, target)

    # {
    # 責務: [ test_rejects_duplicate_segment_id: 識別子が重複する候補を拒否することを確認する ]
    # 処理: [ 1: 同じ識別子を含む候補を渡す, 2: ValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_duplicate_segment_id(self) -> None:
        with self.assertRaises(ValueError):
            select_digest_segments([_seg("dup", 0.0, 1.0, 0.5), _seg("dup", 5.0, 6.0, 0.5)], 10.0)

    # {
    # 責務: [ test_plan_is_immutable: 計画が不変で、直接の再代入を拒否することを確認する ]
    # 処理: [ 1: 計画を作る, 2: 目標尺への再代入がFrozenInstanceErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_plan_is_immutable(self) -> None:
        plan = select_digest_segments(_SAMPLE, 100.0)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            plan.target_duration_sec = 1.0  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
