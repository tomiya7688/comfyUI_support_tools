import dataclasses
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.burst_fusion import (  # noqa: E402
    FrameEvidence,
    fuse_translated_frames,
)


# {
# 責務: [ _uniform: 全画素が同じ値と信頼度の格子を作る（テスト入力の補助） ]
# 処理: [ 1: 値の格子を作る, 2: 同じ大きさの信頼度の格子を作る ]
# 引数: [ height: 高さ, width: 幅, value: 画素値, confidence: 信頼度 ]
# 戻り値: [ tuple[list, list]: (値の格子, 信頼度の格子) ]
# }
def _uniform(height, width, value, confidence=1.0):
    values = [[value] * width for _ in range(height)]
    conf = [[confidence] * width for _ in range(height)]
    return values, conf


# {
# 責務: [ BurstFusionTests: 複数フレームの移動補正と証拠融合（ずれ0・重み・空入力・決定性）を検証する ]
# 処理: [ 小さな格子のフレームを作り、融合結果の値・証拠量・例外を確認する ]
# フィールド: [ なし ]
# 補足: [ 外部の画像や推論に依存せず、純粋関数の結果だけを確認する ]
# }
class BurstFusionTests(unittest.TestCase):
    # {
    # 責務: [ test_zero_shift_returns_weighted_mean: ずれ0の複数フレームが信頼度重み付き平均になることを確認する ]
    # 処理: [ 値2と4のフレームを同じ重みで融合し、平均3と証拠量2を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_zero_shift_returns_weighted_mean(self):
        a_values, a_conf = _uniform(2, 3, 2.0)
        b_values, b_conf = _uniform(2, 3, 4.0)
        frames = [
            FrameEvidence(0, 0.0, 0.0, a_values, a_conf),
            FrameEvidence(1, 0.0, 0.0, b_values, b_conf),
        ]
        result = fuse_translated_frames(frames)
        for row in result.values:
            for value in row:
                self.assertAlmostEqual(value, 3.0)
        for row in result.evidence:
            for value in row:
                self.assertAlmostEqual(value, 2.0)
        self.assertEqual(result.source_frame_indices, (0, 1))

    # {
    # 責務: [ test_single_zero_shift_frame_keeps_values: ずれ0の1フレームは元の値をそのまま返すことを確認する ]
    # 処理: [ 異なる画素値の1フレームを融合し、値が変化しないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_single_zero_shift_frame_keeps_values(self):
        values = [[1.0, 2.5], [3.0, 4.25]]
        conf = [[1.0, 1.0], [1.0, 1.0]]
        result = fuse_translated_frames([FrameEvidence(7, 0.0, 0.0, values, conf)])
        self.assertEqual(result.values, ((1.0, 2.5), (3.0, 4.25)))
        self.assertEqual(result.source_frame_indices, (7,))

    # {
    # 責務: [ test_weights_are_normalized_by_total: 重みを全て定数倍しても融合値が変わらず、証拠量だけが同じ倍率になることを確認する ]
    # 処理: [ 重み(1,3)と(2,6)で融合し、値は同じ、証拠量は2倍になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_weights_are_normalized_by_total(self):
        v0, c0 = _uniform(1, 2, 0.0)
        v1, c1 = _uniform(1, 2, 8.0)
        small = fuse_translated_frames(
            [
                FrameEvidence(0, 0.0, 0.0, v0, c0, weight=1.0),
                FrameEvidence(1, 0.0, 0.0, v1, c1, weight=3.0),
            ]
        )
        large = fuse_translated_frames(
            [
                FrameEvidence(0, 0.0, 0.0, v0, c0, weight=2.0),
                FrameEvidence(1, 0.0, 0.0, v1, c1, weight=6.0),
            ]
        )
        self.assertAlmostEqual(small.values[0][0], 6.0)
        self.assertEqual(small.values, large.values)
        self.assertAlmostEqual(large.evidence[0][0], 2.0 * small.evidence[0][0])

    # {
    # 責務: [ test_zero_weight_frame_is_ignored: フレーム重み0のフレームが融合結果に影響しないことを確認する ]
    # 処理: [ 重み0の極端な値のフレームを加えても、もう一方のフレームの値だけになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_zero_weight_frame_is_ignored(self):
        v0, c0 = _uniform(1, 1, 5.0)
        v1, c1 = _uniform(1, 1, 1000.0)
        result = fuse_translated_frames(
            [
                FrameEvidence(0, 0.0, 0.0, v0, c0),
                FrameEvidence(1, 0.0, 0.0, v1, c1, weight=0.0),
            ]
        )
        self.assertAlmostEqual(result.values[0][0], 5.0)

    # {
    # 責務: [ test_low_confidence_pixel_is_suppressed: 信頼度0の画素（誤整列の疑い）が融合に寄与しないことを確認する ]
    # 処理: [ 片方のフレームの1画素だけ信頼度0にし、その画素はもう一方の値になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_low_confidence_pixel_is_suppressed(self):
        v0 = [[100.0, 1.0]]
        c0 = [[0.0, 1.0]]
        v1 = [[5.0, 1.0]]
        c1 = [[1.0, 1.0]]
        result = fuse_translated_frames(
            [FrameEvidence(0, 0.0, 0.0, v0, c0), FrameEvidence(1, 0.0, 0.0, v1, c1)]
        )
        self.assertAlmostEqual(result.values[0][0], 5.0)
        self.assertAlmostEqual(result.evidence[0][0], 1.0)

    # {
    # 責務: [ test_integer_shift_moves_frame_and_leaves_gap_uncovered: 整数の移動量で観測位置がずれ、格子外の画素は証拠にならないことを確認する ]
    # 処理: [ x方向に増える値の格子を1画素ずらし、右端は基準フレームだけが寄与することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_integer_shift_moves_frame_and_leaves_gap_uncovered(self):
        ramp = [[0.0, 1.0, 2.0]]
        conf = [[1.0, 1.0, 1.0]]
        result = fuse_translated_frames(
            [
                FrameEvidence(0, 0.0, 0.0, ramp, conf),
                FrameEvidence(1, 1.0, 0.0, ramp, conf),
            ]
        )
        # x=0 は基準の0と、ずらしたフレームの1の平均
        self.assertAlmostEqual(result.values[0][0], 0.5)
        # x=2 はずらしたフレームが格子外のため、基準の2だけになる
        self.assertAlmostEqual(result.values[0][2], 2.0)
        self.assertAlmostEqual(result.evidence[0][2], 1.0)

    # {
    # 責務: [ test_subpixel_shift_uses_bilinear_interpolation: 小数の移動量で双線形補間した値を使うことを確認する ]
    # 処理: [ 0,10,20の行を0.5画素ずらして観測し、補間値5と10を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_subpixel_shift_uses_bilinear_interpolation(self):
        row = [[0.0, 10.0, 20.0]]
        conf = [[1.0, 1.0, 1.0]]
        result = fuse_translated_frames([FrameEvidence(0, 0.5, 0.0, row, conf)])
        self.assertAlmostEqual(result.values[0][0], 5.0)
        self.assertAlmostEqual(result.values[0][1], 15.0)
        # 右端の x=2 は観測元が格子外のため証拠なし
        self.assertEqual(result.evidence[0][2], 0.0)
        self.assertEqual(result.values[0][2], 0.0)

    # {
    # 責務: [ test_empty_frames_are_rejected: 空のフレーム列を拒否することを確認する ]
    # 処理: [ 空のリストを融合し、ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_frames_are_rejected(self):
        with self.assertRaises(ValueError):
            fuse_translated_frames([])

    # {
    # 責務: [ test_empty_grid_is_rejected: 画素を持たない格子のフレームを拒否することを確認する ]
    # 処理: [ 空の格子でFrameEvidenceを作り、ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_grid_is_rejected(self):
        with self.assertRaises(ValueError):
            FrameEvidence(0, 0.0, 0.0, [], [])

    # {
    # 責務: [ test_shape_mismatch_is_rejected: フレーム間の大きさが違う入力を拒否することを確認する ]
    # 処理: [ 幅が違う2フレームを融合し、ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_shape_mismatch_is_rejected(self):
        v0, c0 = _uniform(1, 2, 1.0)
        v1, c1 = _uniform(1, 3, 1.0)
        with self.assertRaises(ValueError):
            fuse_translated_frames(
                [FrameEvidence(0, 0.0, 0.0, v0, c0), FrameEvidence(1, 0.0, 0.0, v1, c1)]
            )

    # {
    # 責務: [ test_duplicate_frame_index_is_rejected: 同じframe_indexの重複を拒否することを確認する ]
    # 処理: [ 同じ識別番号の2フレームを融合し、ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_frame_index_is_rejected(self):
        v, c = _uniform(1, 1, 1.0)
        with self.assertRaises(ValueError):
            fuse_translated_frames(
                [FrameEvidence(3, 0.0, 0.0, v, c), FrameEvidence(3, 0.0, 0.0, v, c)]
            )

    # {
    # 責務: [ test_invalid_values_are_rejected: 信頼度の範囲外・負の重み・非有限の移動量を拒否することを確認する ]
    # 処理: [ 不正な各引数でFrameEvidenceを作り、いずれもValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_values_are_rejected(self):
        v, c = _uniform(1, 1, 1.0)
        with self.assertRaises(ValueError):
            FrameEvidence(0, 0.0, 0.0, v, [[1.5]])
        with self.assertRaises(ValueError):
            FrameEvidence(0, 0.0, 0.0, v, c, weight=-1.0)
        with self.assertRaises(ValueError):
            FrameEvidence(0, float("nan"), 0.0, v, c)

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力を2回融合すると同じ結果になることを確認する ]
    # 処理: [ 同じフレーム列で2回融合し、値・証拠量・provenanceが一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self):
        v0, c0 = _uniform(2, 2, 3.0, confidence=0.7)
        v1 = [[1.0, 2.0], [3.0, 4.0]]
        c1 = [[0.2, 0.9], [1.0, 0.5]]
        frames = [
            FrameEvidence(0, 0.0, 0.0, v0, c0, weight=0.8),
            FrameEvidence(1, 0.25, -0.5, v1, c1, weight=1.3),
        ]
        first = fuse_translated_frames(frames)
        second = fuse_translated_frames(frames)
        self.assertEqual(first, second)

    # {
    # 責務: [ test_frame_evidence_is_immutable: 生成後のフレーム観測を書き換えられないことを確認する ]
    # 処理: [ 作成したFrameEvidenceの重みへ代入し、FrozenInstanceErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_frame_evidence_is_immutable(self):
        v, c = _uniform(1, 1, 1.0)
        frame = FrameEvidence(0, 0.0, 0.0, v, c)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            frame.weight = 2.0


if __name__ == "__main__":
    unittest.main()
