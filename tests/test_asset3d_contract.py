"""Tests for the shared 3D Asset contract (pure data types and validation)."""

import dataclasses
import json
import unittest

from comfyui_support_tools.shared.asset3d_contract import (
    IDENTITY_MATRIX4,
    Asset3D,
    AssetProvenance,
)


# {
#   責務: [_valid_provenance: 検証の正常系で使う出自データを作る]
#   処理: [1: 生成元の固定値でAssetProvenanceを作る]
#   引数: []
#   戻り値: [AssetProvenance: 正常な出自データ]
# }
def _valid_provenance() -> AssetProvenance:
    return AssetProvenance(
        origin="generated", backend_id="test-backend", source_refs=("front.png",)
    )


# {
#   責務: [_valid_asset_dict: 検証の正常系で使うAssetのJSON相当辞書を作る]
#   処理: [1: 全項目を持つ正常な辞書を返す]
#   引数: []
#   戻り値: [dict[str, object]: 正常なAssetの辞書]
# }
def _valid_asset_dict() -> dict[str, object]:
    return {
        "asset_id": "asset-001",
        "kind": "character",
        "coordinate_system": "right_handed_y_up",
        "unit": "m",
        "transform": [list(row) for row in IDENTITY_MATRIX4],
        "provenance": {
            "origin": "generated",
            "backend_id": "test-backend",
            "source_refs": ["front.png"],
        },
        "skeleton_ref": None,
    }


# {
#   責務: [Asset3DContractTests: 3D Asset契約の値域検証と辞書変換の往復を検証する]
#   フィールド: []
#   処理: [正常な生成と既定値を確認する, 単位・種別・座標系・行列の不正値を拒否する, 辞書との往復で同一性を保つ]
# }
class Asset3DContractTests(unittest.TestCase):
    # {
    #   責務: [test_valid_asset_uses_identity_transform_by_default: 正常なAssetが既定で単位行列を持つことを検証する]
    #   処理: [1: 変換行列を省略して生成する, 2: 既定の単位行列と任意項目の既定値を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_valid_asset_uses_identity_transform_by_default(self):
        asset = Asset3D(
            asset_id="asset-001",
            kind="prop",
            coordinate_system="right_handed_z_up",
            unit="cm",
            provenance=_valid_provenance(),
        )

        self.assertEqual(asset.transform, IDENTITY_MATRIX4)
        self.assertIsNone(asset.skeleton_ref)

    # {
    #   責務: [test_units_and_kinds_are_restricted_to_enumerations: 単位・種別・座標系が列挙外の値を拒否することを検証する]
    #   処理: [1: 列挙外の単位・種別・座標系で生成を試みる, 2: ValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_units_and_kinds_are_restricted_to_enumerations(self):
        cases = (
            {"unit": "inch"},
            {"kind": "scene"},
            {"coordinate_system": "left_handed_y_up"},
        )
        for override in cases:
            with self.subTest(override=override):
                params = {
                    "asset_id": "asset-001",
                    "kind": "character",
                    "coordinate_system": "right_handed_y_up",
                    "unit": "m",
                    "provenance": _valid_provenance(),
                }
                params.update(override)
                with self.assertRaises(ValueError):
                    Asset3D(**params)

    # {
    #   責務: [test_transform_must_be_finite_4x4_numbers: 変換行列の形状・型・有限性の不正を拒否することを検証する]
    #   処理: [1: 形状違い・非数・bool・NaN・無限大の行列で生成を試みる, 2: 各ケースでValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_transform_must_be_finite_4x4_numbers(self):
        identity = [list(row) for row in IDENTITY_MATRIX4]
        broken_matrices = {
            "3x4": identity[:3],
            "row_length": [row[:3] for row in identity],
            "string_item": [["1", 0, 0, 0]] + identity[1:],
            "bool_item": [[True, 0, 0, 0]] + identity[1:],
            "nan": [[float("nan"), 0, 0, 0]] + identity[1:],
            "inf": [[float("inf"), 0, 0, 0]] + identity[1:],
        }
        for name, matrix in broken_matrices.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    Asset3D(
                        asset_id="asset-001",
                        kind="character",
                        coordinate_system="right_handed_y_up",
                        unit="m",
                        provenance=_valid_provenance(),
                        transform=matrix,
                    )

    # {
    #   責務: [test_transform_is_normalized_to_float_tuples: 整数行列がfloatのtupleへ正規化されることを検証する]
    #   処理: [1: 整数のlist行列でAssetを生成する, 2: tuple of tuples of floatへ変換されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_transform_is_normalized_to_float_tuples(self):
        matrix = [[1, 0, 0, 2], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        asset = Asset3D(
            asset_id="asset-001",
            kind="garment",
            coordinate_system="right_handed_y_up",
            unit="mm",
            provenance=_valid_provenance(),
            transform=matrix,
        )

        self.assertIsInstance(asset.transform, tuple)
        self.assertIsInstance(asset.transform[0], tuple)
        self.assertEqual(asset.transform[0][3], 2.0)
        self.assertIsInstance(asset.transform[0][3], float)

    # {
    #   責務: [test_provenance_rejects_invalid_values: 出自の由来・backend・元入力の不正値を拒否することを検証する]
    #   処理: [1: 不正な由来・空のbackend・空の参照で生成を試みる, 2: ValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_provenance_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            AssetProvenance(origin="scanned", backend_id="test-backend")
        with self.assertRaises(ValueError):
            AssetProvenance(origin="generated", backend_id="  ")
        with self.assertRaises(ValueError):
            AssetProvenance(origin="generated", backend_id="test-backend", source_refs=("",))

    # {
    #   責務: [test_asset_is_immutable: Assetが生成後に項目を書き換えられないことを検証する]
    #   処理: [1: 生成済みAssetの単位へ代入を試みる, 2: FrozenInstanceErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_asset_is_immutable(self):
        asset = Asset3D.from_dict(_valid_asset_dict())

        with self.assertRaises(dataclasses.FrozenInstanceError):
            asset.unit = "cm"  # type: ignore[misc]

    # {
    #   責務: [test_to_dict_round_trip_preserves_asset: 辞書変換とその復元で同一のAssetになることを検証する]
    #   処理: [1: 正常なAssetを辞書へ変換する, 2: JSONへ往復させてから復元する, 3: 元のAssetと一致することを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_to_dict_round_trip_preserves_asset(self):
        asset = Asset3D(
            asset_id="asset-002",
            kind="character",
            coordinate_system="right_handed_z_up",
            unit="cm",
            provenance=AssetProvenance(
                origin="edited", backend_id="b1", source_refs=("a.png", "b.png")
            ),
            transform=[[2, 0, 0, 0], [0, 2, 0, 0], [0, 0, 2, 0], [0, 0, 0, 1]],
            skeleton_ref="skeleton-01",
        )

        data = json.loads(json.dumps(asset.to_dict()))
        restored = Asset3D.from_dict(data)

        self.assertEqual(restored, asset)
        self.assertEqual(data["provenance"]["source_refs"], ["a.png", "b.png"])

    # {
    #   責務: [test_from_dict_rejects_missing_and_unknown_keys: 辞書の必須項目欠落と未知項目を拒否することを検証する]
    #   処理: [1: 必須項目を欠いた辞書と未知項目を含む辞書を渡す, 2: ValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_from_dict_rejects_missing_and_unknown_keys(self):
        missing = _valid_asset_dict()
        del missing["unit"]
        unknown = _valid_asset_dict()
        unknown["mesh_path"] = "/tmp/model.glb"

        with self.assertRaises(ValueError):
            Asset3D.from_dict(missing)
        with self.assertRaises(ValueError):
            Asset3D.from_dict(unknown)

    # {
    #   責務: [test_from_dict_rejects_invalid_nested_values: 辞書内の不正な出自と行列を復元時に拒否することを検証する]
    #   処理: [1: 出自の由来が不正な辞書を渡す, 2: 行列が不正な辞書を渡す, 3: ValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_from_dict_rejects_invalid_nested_values(self):
        bad_origin = _valid_asset_dict()
        bad_origin["provenance"] = {"origin": "scanned", "backend_id": "b", "source_refs": []}
        bad_matrix = _valid_asset_dict()
        bad_matrix["transform"] = [[1, 0, 0]] * 4

        with self.assertRaises(ValueError):
            Asset3D.from_dict(bad_origin)
        with self.assertRaises(ValueError):
            Asset3D.from_dict(bad_matrix)


if __name__ == "__main__":
    unittest.main()
