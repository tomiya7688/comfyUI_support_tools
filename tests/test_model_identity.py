from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path

from src.comfyui_support_tools.shared.model_identity import ModelFamily, ModelKind, classify_model
from src.comfyui_support_tools.shared.safetensors_metadata import (
    SafetensorsMetadataError,
    read_safetensors_metadata,
)


# {
# 責務: [ ModelIdentityTests: モデルの系統、種類、不明な場合の扱いを識別する振る舞いを検証する ]
# フィールド: [ ]
# }
class ModelIdentityTests(unittest.TestCase):
    # {
    # 責務: [ test_family_can_be_inferred_from_model_path: モデルのパスから系統を推定できることを確認する ]
    # 処理: [ 1: 系統を含むパスを用意する, 2: 系統を判定する, 3: 推定された系統を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_family_can_be_inferred_from_model_path(self):
        cases = (
            (r'models\checkpoints\sd15\illustration.safetensors', ModelFamily.SD_1_5),
            (r'models\checkpoints\sdxl\illustration.safetensors', ModelFamily.SDXL),
            (r'models\unet\flux1-dev.safetensors', ModelFamily.FLUX),
            (r'models\checkpoints\anima_baseV10.safetensors', ModelFamily.ANIMA),
        )
        for path, expected in cases:
            with self.subTest(path=path):
                self.assertEqual(classify_model(path).family, expected)

    # {
    # 責務: [ test_metadata_family_signal_is_used_when_path_is_generic: パスが汎用的な時はメタデータの系統の手がかりが使われることを確認する ]
    # 処理: [ 1: 汎用的なパスとメタデータを用意する, 2: 系統を判定する, 3: メタデータの系統が使われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_metadata_family_signal_is_used_when_path_is_generic(self):
        result = classify_model(
            'models/checkpoints/model.safetensors',
            metadata={'modelspec.architecture': 'stable-diffusion-xl-v1-base'},
        )
        self.assertEqual(result.family, ModelFamily.SDXL)
        self.assertIn('metadata modelspec.architecture', result.family_reason)

    # {
    # 責務: [ test_conflicts_remain_unknown: 手がかりが矛盾する時は系統が不明のままになることを確認する ]
    # 処理: [ 1: 矛盾する手がかりを用意する, 2: 系統を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_conflicts_remain_unknown(self):
        result = classify_model(
            'models/checkpoints/flux-dev.safetensors',
            metadata={'ss_base_model_version': 'sdxl_base_v1-0'},
        )
        self.assertEqual(result.family, ModelFamily.UNKNOWN)
        self.assertIn('Conflicting family signals', result.family_reason)

    # {
    # 責務: [ test_kind_comes_from_directory_or_declared_value: 種類がディレクトリまたは宣言された値から決まることを確認する ]
    # 処理: [ 1: ディレクトリと宣言値を用意する, 2: 種類を判定する, 3: 決まった種類を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_kind_comes_from_directory_or_declared_value(self):
        self.assertEqual(classify_model('models/Lora/character.safetensors').kind, ModelKind.LORA)
        self.assertEqual(classify_model('character.safetensors', declared_kind='vae').kind, ModelKind.VAE)

    # {
    # 責務: [ test_ambiguous_kind_remains_unknown: 種類が曖昧な時は不明のままになることを確認する ]
    # 処理: [ 1: 曖昧な種類の情報を用意する, 2: 種類を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_ambiguous_kind_remains_unknown(self):
        result = classify_model('models/checkpoints/loras/model.safetensors')
        self.assertEqual(result.kind, ModelKind.UNKNOWN)
        self.assertIn('Conflicting model directory kinds', result.kind_reason)

    # {
    # 責務: [ test_unmarked_family_stays_unknown: 系統の印が無いモデルは不明のままになることを確認する ]
    # 処理: [ 1: 印の無いモデルを用意する, 2: 系統を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unmarked_family_stays_unknown(self):
        result = classify_model('models/checkpoints/shiitakeMix_v20.safetensors')
        self.assertEqual(result.family, ModelFamily.UNKNOWN)
        self.assertEqual(result.kind, ModelKind.CHECKPOINT)


# {
# 責務: [ SafetensorsMetadataTests: safetensors のメタデータを読み取る振る舞いを検証する ]
# フィールド: [ ]
# }
class SafetensorsMetadataTests(unittest.TestCase):
    # {
    # 責務: [ test_reads_metadata_without_loading_tensor_payload: テンソル本体を読み込まずにメタデータが読めることを確認する ]
    # 処理: [ 1: メタデータ付きのファイルを用意する, 2: メタデータを読み取る, 3: テンソル本体が読み込まれていないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_reads_metadata_without_loading_tensor_payload(self):
        metadata = {'modelspec.architecture': 'stable-diffusion-xl-v1-base'}
        header = json.dumps({'__metadata__': metadata, 'weight': {'dtype': 'F16'}}).encode('utf-8')
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / 'model.safetensors'
            path.write_bytes(struct.pack('<Q', len(header)) + header + b'tensor payload')
            parsed_metadata = read_safetensors_metadata(path)
            self.assertEqual(parsed_metadata, metadata)
            self.assertEqual(classify_model(path, metadata=parsed_metadata).family, ModelFamily.SDXL)

    # {
    # 責務: [ test_rejects_truncated_header: 途中で切れたヘッダーが拒否されることを確認する ]
    # 処理: [ 1: 切れたヘッダーのファイルを用意する, 2: 読み取りを試す, 3: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_rejects_truncated_header(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / 'broken.safetensors'
            path.write_bytes(struct.pack('<Q', 20) + b'{}')
            with self.assertRaises(SafetensorsMetadataError):
                read_safetensors_metadata(path)


if __name__ == '__main__':
    unittest.main()
