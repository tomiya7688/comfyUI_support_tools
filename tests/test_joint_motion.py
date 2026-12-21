from __future__ import annotations

import math
import unittest

from comfyui_support_tools.shared.motion.joint_motion import (
    JOINT_NAMES,
    JointSample,
    _shortest_arc,
    build_joint_motion,
)
from comfyui_support_tools.shared.motion.vmd_format import decode_vmd, encode_vmd

# 基準姿勢。腕は+X方向、脚は-Y方向に伸びる。
REST_POSE = {
    "hip": (0.0, 0.0, 0.0),
    "neck": (0.0, 1.0, 0.0),
    "head": (0.0, 1.5, 0.0),
    "l_shoulder": (0.2, 1.0, 0.0),
    "l_elbow": (0.5, 1.0, 0.0),
    "l_wrist": (0.8, 1.0, 0.0),
    "r_shoulder": (-0.2, 1.0, 0.0),
    "r_elbow": (-0.5, 1.0, 0.0),
    "r_wrist": (-0.8, 1.0, 0.0),
    "l_hip": (0.1, 0.0, 0.0),
    "l_knee": (0.1, -0.5, 0.0),
    "l_ankle": (0.1, -1.0, 0.0),
    "r_hip": (-0.1, 0.0, 0.0),
    "r_knee": (-0.1, -0.5, 0.0),
    "r_ankle": (-0.1, -1.0, 0.0),
}

# 左腕を真上へ上げた姿勢。肘から先は肘の角度を変えずに一緒に動く。
RAISED_LEFT_ARM = {
    "l_elbow": (0.2, 2.0, 0.0),
    "l_wrist": (0.2, 3.0, 0.0),
}

ABS_TOL = 1e-6


# {
#   責務: [_pose: 1フレーム分の全関節サンプルを作る]
#   処理: [1: 基準姿勢に上書きを適用する 2: 全関節のJointSampleを信頼度付きで作る]
#   引数: [frame: フレーム番号, overrides: 上書きする関節位置の辞書, low_confidence: 信頼度0.1にする関節名の集合]
#   戻り値: [JointSampleのリスト]
# }
def _pose(frame, overrides=None, low_confidence=()):
    positions = dict(REST_POSE)
    positions.update(overrides or {})
    return [
        JointSample(
            frame=frame,
            joint=joint,
            position=positions[joint],
            confidence=0.1 if joint in low_confidence else 0.9,
        )
        for joint in JOINT_NAMES
    ]


# {
#   責務: [JointMotionTests: 関節時系列から骨フレームへの変換を確認する]
#   フィールド: [なし: 各testで入力を作る]
# }
class JointMotionTests(unittest.TestCase):
    # {
    #   責務: [_bone_rotation: 結果から指定骨・フレームの回転を取り出す]
    #   処理: [1: 骨名とフレームで骨フレームを探す 2: 回転を返す]
    #   引数: [motion: VmdMotion, bone: 骨名, frame: フレーム番号]
    #   戻り値: [回転四元数 (x, y, z, w)]
    # }
    def _bone_rotation(self, motion, bone, frame):
        for bone_frame in motion.bone_frames:
            if bone_frame.name == bone and bone_frame.frame == frame:
                return bone_frame.rotation
        self.fail(f"missing bone frame {bone} at {frame}")

    # {
    #   責務: [assert_quat_close: 四元数が期待値と一致することを確認する]
    #   処理: [1: 成分ごとに誤差を比べる]
    #   引数: [actual: 実際の四元数, expected: 期待する四元数]
    #   戻り値: []
    # }
    def assert_quat_close(self, actual, expected):
        for a, e in zip(actual, expected, strict=True):
            self.assertAlmostEqual(a, e, delta=ABS_TOL)

    # {
    #   責務: [test_shortest_arc_same_direction_is_identity: 同じ向きの最短回転が単位回転になることを検証する]
    #   処理: [1: 同じ向きで_shortest_arcを呼ぶ 2: 単位回転になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_shortest_arc_same_direction_is_identity(self):
        self.assert_quat_close(
            _shortest_arc((1.0, 0.0, 0.0), (2.0, 0.0, 0.0)), (0.0, 0.0, 0.0, 1.0)
        )

    # {
    #   責務: [test_shortest_arc_opposite_direction_is_half_turn: 反対向きが180度回転になることを検証する]
    #   処理: [1: 反対向きで_shortest_arcを呼ぶ 2: 実部0の単位四元数になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_shortest_arc_opposite_direction_is_half_turn(self):
        x, y, z, w = _shortest_arc((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0))
        self.assertAlmostEqual(w, 0.0, delta=ABS_TOL)
        self.assertAlmostEqual(x * x + y * y + z * z, 1.0, delta=ABS_TOL)

    # {
    #   責務: [test_rest_pose_gives_identity_rotations: 基準姿勢のままなら全骨が単位回転で移動量が0になることを検証する]
    #   処理: [1: 2フレームとも基準姿勢で変換する 2: 全骨の回転と移動量を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rest_pose_gives_identity_rotations(self):
        samples = _pose(0) + _pose(1)
        result = build_joint_motion("m", samples, REST_POSE)
        for bone_frame in result.motion.bone_frames:
            self.assert_quat_close(bone_frame.rotation, (0.0, 0.0, 0.0, 1.0))
            self.assert_quat_close(bone_frame.position, (0.0, 0.0, 0.0))

    # {
    #   責務: [test_raised_arm_gives_expected_rotations: 左腕の向きが回転として出ることを検証する]
    #   処理: [1: 左腕を真上へ上げた姿勢を作る 2: 左腕は90度回転、左ひじは相対回転なしになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_raised_arm_gives_expected_rotations(self):
        samples = _pose(0) + _pose(1, RAISED_LEFT_ARM)
        result = build_joint_motion("m", samples, REST_POSE)
        half = math.sqrt(0.5)
        self.assert_quat_close(
            self._bone_rotation(result.motion, "左腕", 1), (0.0, 0.0, half, half)
        )
        self.assert_quat_close(
            self._bone_rotation(result.motion, "左ひじ", 1), (0.0, 0.0, 0.0, 1.0)
        )
        self.assert_quat_close(self._bone_rotation(result.motion, "左腕", 0), (0.0, 0.0, 0.0, 1.0))

    # {
    #   責務: [test_low_confidence_joint_is_interpolated: 信頼度の低い関節が前後のフレームから補間されることを検証する]
    #   処理: [1: 中間フレームの肘だけ信頼度を下げる 2: 左腕が前後の中間角になることと補間フラグを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_low_confidence_joint_is_interpolated(self):
        samples = _pose(0) + _pose(1, low_confidence={"l_elbow"}) + _pose(2, RAISED_LEFT_ARM)
        result = build_joint_motion("m", samples, REST_POSE)
        half_angle = math.pi / 8
        self.assert_quat_close(
            self._bone_rotation(result.motion, "左腕", 1),
            (0.0, 0.0, math.sin(half_angle), math.cos(half_angle)),
        )
        flags = [c for c in result.confidences if c.bone == "左腕" and c.frame == 1]
        self.assertEqual(len(flags), 1)
        self.assertTrue(flags[0].interpolated)
        self.assertEqual(flags[0].confidence, 0.0)

    # {
    #   責務: [test_edge_gap_holds_nearest_value: 先頭の欠損が最も近い有効値で保持されることを検証する]
    #   処理: [1: 先頭フレームの肘だけ欠損にする 2: 先頭の左腕が次フレームの値と一致することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_edge_gap_holds_nearest_value(self):
        samples = (
            _pose(0, low_confidence={"l_elbow"})
            + _pose(1, RAISED_LEFT_ARM)
            + _pose(2, RAISED_LEFT_ARM)
        )
        result = build_joint_motion("m", samples, REST_POSE)
        self.assert_quat_close(
            self._bone_rotation(result.motion, "左腕", 0),
            self._bone_rotation(result.motion, "左腕", 1),
        )

    # {
    #   責務: [test_center_position_is_relative_and_scaled: 移動量が基準股関節からの差分にスケールを掛けた値になることを検証する]
    #   処理: [1: 股関節をX方向へ0.5動かす 2: スケール2で変換し、センターの位置を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_center_position_is_relative_and_scaled(self):
        samples = _pose(0) + _pose(1, {"hip": (0.5, 0.0, 0.0)})
        result = build_joint_motion("m", samples, REST_POSE, scale=2.0)
        center = [b for b in result.motion.bone_frames if b.name == "センター" and b.frame == 1]
        self.assertEqual(len(center), 1)
        self.assert_quat_close(center[0].position, (1.0, 0.0, 0.0))

    # {
    #   責務: [test_output_covers_every_bone_and_frame: 全骨と全フレームの骨フレームと信頼度が揃うことを検証する]
    #   処理: [1: 2フレームで変換する 2: 骨数×フレーム数の件数と骨名の集合を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_covers_every_bone_and_frame(self):
        samples = _pose(0) + _pose(1)
        result = build_joint_motion("m", samples, REST_POSE)
        names = {b.name for b in result.motion.bone_frames}
        self.assertIn("センター", names)
        self.assertIn("上半身", names)
        self.assertIn("右ひざ", names)
        self.assertEqual(len(result.motion.bone_frames), 11 * 2)
        self.assertEqual(len(result.confidences), 11 * 2)

    # {
    #   責務: [test_result_round_trips_through_vmd: 変換結果がVMD書式へ往復できることを検証する]
    #   処理: [1: 変換結果をencode_vmdし、decode_vmdで読み戻す 2: 骨名とフレーム数が一致することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_result_round_trips_through_vmd(self):
        samples = _pose(0) + _pose(3, RAISED_LEFT_ARM)
        result = build_joint_motion("モデル", samples, REST_POSE)
        decoded = decode_vmd(encode_vmd(result.motion))
        self.assertEqual(decoded.model_name, "モデル")
        self.assertEqual(
            [(b.name, b.frame) for b in decoded.bone_frames],
            [(b.name, b.frame) for b in result.motion.bone_frames],
        )

    # {
    #   責務: [test_empty_samples_gives_empty_motion: 入力が空なら空のモーションを返すことを検証する]
    #   処理: [1: 空のサンプル列で変換する 2: 骨フレームと信頼度が空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_samples_gives_empty_motion(self):
        result = build_joint_motion("m", [], REST_POSE)
        self.assertEqual(result.motion.bone_frames, ())
        self.assertEqual(result.confidences, ())

    # {
    #   責務: [test_track_without_reliable_samples_is_rejected: 有効な関節が1つも無い骨を拒否することを検証する]
    #   処理: [1: 全フレームの肘を低信頼度にする 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_track_without_reliable_samples_is_rejected(self):
        samples = _pose(0, low_confidence={"l_elbow"}) + _pose(1, low_confidence={"l_elbow"})
        with self.assertRaises(ValueError):
            build_joint_motion("m", samples, REST_POSE)

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な入力を拒否することを検証する]
    #   処理: [1: 未知の関節・重複・負のフレーム・NaN・範囲外の信頼度・不足した基準姿勢・退化した骨・不正なスケールを順に与える 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self):
        cases = [
            ([JointSample(0, "tail", (0.0, 0.0, 0.0), 0.9)], REST_POSE, {}),
            (_pose(0) + [JointSample(0, "hip", (0.0, 0.0, 0.0), 0.9)], REST_POSE, {}),
            (_pose(-1), REST_POSE, {}),
            (_pose(0, {"hip": (float("nan"), 0.0, 0.0)}), REST_POSE, {}),
            ([JointSample(0, "hip", (0.0, 0.0, 0.0), 1.5)], REST_POSE, {}),
            (_pose(0), {k: v for k, v in REST_POSE.items() if k != "head"}, {}),
            (_pose(0), {**REST_POSE, "l_wrist": REST_POSE["l_elbow"]}, {}),
            (_pose(0), REST_POSE, {"scale": 0.0}),
        ]
        for samples, rest, kwargs in cases:
            with self.subTest(samples=samples[:1], kwargs=kwargs):
                with self.assertRaises(ValueError):
                    build_joint_motion("m", samples, rest, **kwargs)


if __name__ == "__main__":
    unittest.main()
