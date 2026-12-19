from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.motion.vmd_format import (
    LINEAR_INTERPOLATION,
    VMD_MAGIC,
    VmdBoneFrame,
    VmdMorphFrame,
    VmdMotion,
    decode_vmd,
    encode_vmd,
    write_vmd,
)


# {
#   責務: [VmdFormatTests: VMD v2のエンコード・デコードと入力検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class VmdFormatTests(unittest.TestCase):
    # {
    #   責務: [_sample_motion: 検証用の骨フレームとモーフフレームを作る]
    #   処理: [1: 骨2件とモーフ1件を組み立てる 2: VmdMotionとして返す]
    #   引数: []
    #   戻り値: [検証用のVmdMotion]
    # }
    def _sample_motion(self) -> VmdMotion:
        return VmdMotion(
            model_name="テストモデル",
            bone_frames=(
                VmdBoneFrame(
                    name="センター",
                    frame=0,
                    position=(0.0, 1.5, -2.0),
                    rotation=(0.0, 0.0, 0.0, 1.0),
                ),
                VmdBoneFrame(
                    name="左腕",
                    frame=30,
                    position=(0.0, 0.0, 0.0),
                    rotation=(0.1, 0.2, 0.3, 0.9),
                ),
            ),
            morph_frames=(VmdMorphFrame(name="まばたき", frame=12, weight=0.5),),
        )

    # {
    #   責務: [test_header_and_counts_match_vmd_v2_layout: ヘッダーと件数の位置を検証する]
    #   処理: [1: マジック文字列を確認する 2: 骨件数とモーフ件数の位置を読む]
    #   引数: []
    #   戻り値: []
    # }
    def test_header_and_counts_match_vmd_v2_layout(self):
        data = encode_vmd(self._sample_motion())
        self.assertEqual(data[:25], VMD_MAGIC)
        self.assertEqual(data[25:30], b"\0" * 5)
        bone_count_offset = 30 + 20
        self.assertEqual(struct.unpack_from("<I", data, bone_count_offset)[0], 2)
        morph_count_offset = bone_count_offset + 4 + 2 * 111
        self.assertEqual(struct.unpack_from("<I", data, morph_count_offset)[0], 1)

    # {
    #   責務: [test_round_trip_keeps_frames: エンコード後にデコードして同じ値に戻ることを検証する]
    #   処理: [1: エンコードする 2: デコードする 3: 元の値と比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_round_trip_keeps_frames(self):
        motion = self._sample_motion()
        decoded = decode_vmd(encode_vmd(motion))
        self.assertEqual(decoded.model_name, motion.model_name)
        self.assertEqual(decoded.bone_frames[0].name, "センター")
        self.assertEqual(decoded.bone_frames[0].position, (0.0, 1.5, -2.0))
        self.assertEqual(decoded.bone_frames[1].frame, 30)
        # float32で保存するため、丸め誤差を許容して比較する。
        for actual, expected in zip(
            decoded.bone_frames[1].rotation, (0.1, 0.2, 0.3, 0.9), strict=True
        ):
            self.assertAlmostEqual(actual, expected, places=6)
        self.assertEqual(decoded.bone_frames[1].interpolation, LINEAR_INTERPOLATION)
        self.assertEqual(decoded.morph_frames[0].name, "まばたき")
        self.assertAlmostEqual(decoded.morph_frames[0].weight, 0.5)

    # {
    #   責務: [test_empty_motion_is_valid: フレームが0件でも正しいVMDになることを検証する]
    #   処理: [1: 空のVmdMotionをエンコードする 2: デコードして件数0を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_motion_is_valid(self):
        data = encode_vmd(VmdMotion(model_name=""))
        decoded = decode_vmd(data)
        self.assertEqual(decoded.bone_frames, ())
        self.assertEqual(decoded.morph_frames, ())

    # {
    #   責務: [test_write_vmd_creates_file: write_vmdがファイルへ同じバイト列を書くことを検証する]
    #   処理: [1: 一時ディレクトリへ書き出す 2: 読み戻したバイト列をencode_vmdと比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_write_vmd_creates_file(self):
        motion = self._sample_motion()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.vmd"
            write_vmd(path, motion)
            self.assertEqual(path.read_bytes(), encode_vmd(motion))

    # {
    #   責務: [test_rejects_too_long_bone_name: 15バイトを超える骨名を拒否することを検証する]
    #   処理: [1: 16バイトの骨名でエンコードする 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_too_long_bone_name(self):
        motion = VmdMotion(
            model_name="m",
            bone_frames=(
                VmdBoneFrame(
                    name="a" * 16,
                    frame=0,
                    position=(0.0, 0.0, 0.0),
                    rotation=(0.0, 0.0, 0.0, 1.0),
                ),
            ),
        )
        with self.assertRaises(ValueError):
            encode_vmd(motion)

    # {
    #   責務: [test_rejects_non_finite_values: NaNを含む値を拒否することを検証する]
    #   処理: [1: NaNの位置でエンコードする 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_finite_values(self):
        motion = VmdMotion(
            model_name="m",
            bone_frames=(
                VmdBoneFrame(
                    name="a",
                    frame=0,
                    position=(float("nan"), 0.0, 0.0),
                    rotation=(0.0, 0.0, 0.0, 1.0),
                ),
            ),
        )
        with self.assertRaises(ValueError):
            encode_vmd(motion)

    # {
    #   責務: [test_rejects_frame_out_of_range: uint32範囲外のフレーム番号を拒否することを検証する]
    #   処理: [1: 負のフレーム番号でモーフをエンコードする 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_frame_out_of_range(self):
        motion = VmdMotion(
            model_name="m",
            morph_frames=(VmdMorphFrame(name="a", frame=-1, weight=0.0),),
        )
        with self.assertRaises(ValueError):
            encode_vmd(motion)

    # {
    #   責務: [test_decode_rejects_bad_magic: VMD以外のバイト列を拒否することを検証する]
    #   処理: [1: 不正なマジックでデコードする 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_decode_rejects_bad_magic(self):
        with self.assertRaises(ValueError):
            decode_vmd(b"not a vmd file" + b"\0" * 100)

    # {
    #   責務: [test_decode_rejects_truncated_data: 途中で切れたデータを拒否することを検証する]
    #   処理: [1: 正しいデータを途中で切る 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_decode_rejects_truncated_data(self):
        data = encode_vmd(self._sample_motion())
        with self.assertRaises(ValueError):
            # 末尾のカメラ等の件数(16バイト)と、モーフフレームの4バイトを切る。
            decode_vmd(data[:-20])


if __name__ == "__main__":
    unittest.main()
