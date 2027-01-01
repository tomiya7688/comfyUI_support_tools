from __future__ import annotations

import io
import json
import struct
import unittest
from unittest.mock import patch

from src.comfyui_support_tools.shared.safetensors_metadata import (
    SafetensorsMetadataError, read_safetensors_evidence,
)


# {
# 責務: [ _file_bytes: ヘッダーを持つ safetensors 形式のバイト列を組み立てる ]
# 処理: [ 1: ヘッダーを JSON にしてバイト列へ詰める ]
# 引数: [ header: ヘッダー辞書 ]
# 戻り値: [ data: バイト列 ]
# }
def _file_bytes(header: dict) -> tuple[bytes, int]:
    data = json.dumps(header).encode("utf-8")
    return struct.pack("<Q", len(data)) + data, len(data)


# {
# 責務: [ SafetensorsEvidenceTests: safetensors のヘッダーだけを読み、テンソル形状の根拠を検証する ]
# フィールド: [ ]
# }
class SafetensorsEvidenceTests(unittest.TestCase):
    # {
    # 責務: [ test_reads_only_header_not_tensor_payload: テンソル本体を読まずにヘッダーだけを読むことを確認する ]
    # 処理: [ 1: ヘッダー付きのファイルを用意する, 2: 読み取りを行う, 3: テンソル本体が読まれていないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_reads_only_header_not_tensor_payload(self):
        prefix, length = _file_bytes({"__metadata__": {"architecture": "sdxl"}, "weight": {"shape": [640, 2048]}})
        source = io.BytesIO(prefix + b"tensor payload must not be read")
        raw_read = source.read
        sizes = []

        # {
        # 責務: [ guarded_read: 本体の読み取りを検知するため、読み取り量を記録して返す ]
        # 処理: [ 1: 読み取り量を記録する, 2: 要求されたバイト列を返す ]
        # 引数: [ size: 読み取りバイト数 ]
        # 戻り値: [ data: 読み取ったバイト列 ]
        # }
        def guarded_read(size):
            self.assertLessEqual(source.tell() + size, len(prefix))
            sizes.append(size)
            return raw_read(size)

        with patch.object(source, "read", side_effect=guarded_read), patch("pathlib.Path.open", return_value=source):
            metadata, shapes = read_safetensors_evidence("model.safetensors")
        self.assertEqual(sizes, [8, length])
        self.assertEqual(metadata, {"architecture": "sdxl"})
        self.assertEqual(shapes, {"weight": (640, 2048)})

    # {
    # 責務: [ test_invalid_shape_descriptors_are_rejected: 不正な形状の記述子が拒否されることを確認する ]
    # 処理: [ 1: 不正な形状の記述子を含むファイルを用意する, 2: 読み取りを試す, 3: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_invalid_shape_descriptors_are_rejected(self):
        for descriptor in [None, {"shape": "2048"}, {"shape": [True, 2048]}, {"shape": [-1, 2048]}, {}]:
            with self.subTest(descriptor=descriptor):
                data, _ = _file_bytes({"weight": descriptor})
                with patch("pathlib.Path.open", return_value=io.BytesIO(data)):
                    with self.assertRaisesRegex(SafetensorsMetadataError, "shape"):
                        read_safetensors_evidence("model.safetensors")

    # {
    # 責務: [ test_empty_and_scalar_tensors_are_valid_header_descriptors: 空のテンソルとスカラーのテンソルが有効なヘッダーの記述子として扱われることを確認する ]
    # 処理: [ 1: 空とスカラーの記述子を用意する, 2: 読み取りを行う, 3: 有効として扱われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_empty_and_scalar_tensors_are_valid_header_descriptors(self):
        data, _ = _file_bytes({"scalar": {"shape": []}, "empty": {"shape": [0, 2048]}})
        with patch("pathlib.Path.open", return_value=io.BytesIO(data)):
            _, shapes = read_safetensors_evidence("model.safetensors")
        self.assertEqual(shapes, {"scalar": (), "empty": (0, 2048)})

    # {
    # 責務: [ test_oversized_header_is_rejected_before_reading_body: 大きすぎるヘッダーが本体を読む前に拒否されることを確認する ]
    # 処理: [ 1: 過大なヘッダーの長さを記したファイルを用意する, 2: 読み取りを試す, 3: 本体を読まずに拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_oversized_header_is_rejected_before_reading_body(self):
        source = io.BytesIO(struct.pack("<Q", 64 * 1024 * 1024 + 1))
        with patch.object(source, "read", wraps=source.read) as read, patch("pathlib.Path.open", return_value=source):
            with self.assertRaisesRegex(SafetensorsMetadataError, "exceeds"):
                read_safetensors_evidence("model.safetensors")
            self.assertEqual(read.call_args_list[0].args, (8,))
            self.assertEqual(read.call_count, 1)


if __name__ == "__main__":
    unittest.main()
