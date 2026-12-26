"""Tests for the external Post Processor Adapter declaration contract."""

import unittest
from dataclasses import FrozenInstanceError

from comfyui_support_tools.shared.post_processor_adapter_contract import (
    AdapterContractError,
    PostProcessorAdapterSpec,
    spec_from_mapping,
    validate_adapter_spec,
)


# {
#   責務: [PostProcessorAdapterContractTests: Adapter宣言の受理と拒否を検証する]
#   フィールド: []
#   処理: [種別・型名・タイムアウトの正常値と不正値を個別に確認する]
# }
class PostProcessorAdapterContractTests(unittest.TestCase):
    # {
    #   責務: [test_accepts_each_declared_kind: 3種別の宣言が受理されることを検証する]
    #   処理: [1: plugin / exe / httpをそれぞれ検証する, 2: 同じ値で保持されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_accepts_each_declared_kind(self):
        for kind in ("plugin", "exe", "http"):
            with self.subTest(kind=kind):
                spec = validate_adapter_spec(kind, "image.png", "image.webp", 30)
                self.assertEqual(spec.kind, kind)
                self.assertEqual(spec.input_type, "image.png")
                self.assertEqual(spec.output_type, "image.webp")
                self.assertEqual(spec.timeout_seconds, 30.0)

    # {
    #   責務: [test_rejects_unknown_kind: 種別外の宣言が拒否されることを検証する]
    #   処理: [1: 未対応種別と大文字表記を渡す, 2: AdapterContractErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_rejects_unknown_kind(self):
        for kind in ("docker", "EXE", "", None, 1):
            with self.subTest(kind=kind):
                with self.assertRaises(AdapterContractError):
                    validate_adapter_spec(kind, "image", "image", 10)

    # {
    #   責務: [test_rejects_invalid_timeout: 不正なタイムアウト秒が拒否されることを検証する]
    #   処理: [1: 0、負数、NaN、無限大、上限超過、bool、文字列を渡す, 2: 各値が拒否されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_rejects_invalid_timeout(self):
        invalid = (0, -1, float("nan"), float("inf"), float("-inf"), 3601, True, "10", None)
        for timeout in invalid:
            with self.subTest(timeout=timeout):
                with self.assertRaises(AdapterContractError):
                    validate_adapter_spec("http", "image", "image", timeout)

    # {
    #   責務: [test_accepts_timeout_boundary: タイムアウトの上限と小数値が受理されることを検証する]
    #   処理: [1: 上限値と小数値を渡す, 2: 受理されて浮動小数で保持されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_accepts_timeout_boundary(self):
        self.assertEqual(validate_adapter_spec("exe", "a", "b", 3600).timeout_seconds, 3600.0)
        self.assertEqual(validate_adapter_spec("exe", "a", "b", 0.5).timeout_seconds, 0.5)

    # {
    #   責務: [test_rejects_invalid_type_names: 型名の空・不正形式が拒否されることを検証する]
    #   処理: [1: 空文字、空白入り、先頭数字、非文字列を渡す, 2: 入出力それぞれで拒否されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_rejects_invalid_type_names(self):
        invalid = ("", "image png", "1image", None, 3)
        for name in invalid:
            with self.subTest(name=name):
                with self.assertRaises(AdapterContractError):
                    validate_adapter_spec("plugin", name, "image", 10)
                with self.assertRaises(AdapterContractError):
                    validate_adapter_spec("plugin", "image", name, 10)

    # {
    #   責務: [test_spec_from_mapping_builds_spec: 設定辞書から宣言が作られることを検証する]
    #   処理: [1: 4つのキーを持つ辞書を渡す, 2: 検証済み宣言が返ることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_spec_from_mapping_builds_spec(self):
        spec = spec_from_mapping(
            {"kind": "http", "input_type": "image", "output_type": "mask", "timeout_seconds": 12}
        )
        self.assertIsInstance(spec, PostProcessorAdapterSpec)
        self.assertEqual(spec.kind, "http")
        self.assertEqual(spec.timeout_seconds, 12.0)

    # {
    #   責務: [test_spec_from_mapping_rejects_missing_keys: 必須キーの欠落が拒否されることを検証する]
    #   処理: [1: timeout_secondsを欠いた辞書を渡す, 2: 欠落キー名を含むエラーになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_spec_from_mapping_rejects_missing_keys(self):
        with self.assertRaises(AdapterContractError) as ctx:
            spec_from_mapping({"kind": "exe", "input_type": "a", "output_type": "b"})
        self.assertIn("timeout_seconds", str(ctx.exception))

    # {
    #   責務: [test_spec_is_immutable: 検証済み宣言が変更できないことを検証する]
    #   処理: [1: 宣言の種別へ代入を試す, 2: FrozenInstanceErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_spec_is_immutable(self):
        spec = validate_adapter_spec("exe", "a", "b", 5)
        with self.assertRaises(FrozenInstanceError):
            spec.kind = "http"  # type: ignore[misc]

    # {
    #   責務: [test_rejects_type_name_with_trailing_newline: 末尾改行を含む型名が拒否されることを検証する]
    #   処理: [1: 末尾改行付きの型名を入出力それぞれに渡す, 2: AdapterContractErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_rejects_type_name_with_trailing_newline(self):
        for name in ("image\n", "image.png\n"):
            with self.subTest(name=name):
                with self.assertRaises(AdapterContractError):
                    validate_adapter_spec("plugin", name, "image", 10)
                with self.assertRaises(AdapterContractError):
                    validate_adapter_spec("plugin", "image", name, 10)

    # {
    #   責務: [test_rejects_overflowing_timeout: 浮動小数にできない巨大なタイムアウトが拒否されることを検証する]
    #   処理: [1: 10**400の巨大整数を渡す, 2: OverflowErrorではなくAdapterContractErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_rejects_overflowing_timeout(self):
        with self.assertRaises(AdapterContractError):
            validate_adapter_spec("http", "image", "image", 10**400)


if __name__ == "__main__":
    unittest.main()
