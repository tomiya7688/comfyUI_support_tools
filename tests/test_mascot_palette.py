"""Tests for deterministic mascot palette extraction."""

import tempfile
import unittest
from pathlib import Path

from src.comfyui_support_tools.shared.contracts.mascot_profile import (
    MAX_PALETTE_COLORS,
    PaletteColor,
)
from src.comfyui_support_tools.shared.mascot_palette import extract_palette
from src.comfyui_support_tools.shared.mascot_palette_image import extract_palette_from_image

# テスト用の画素（赤を多め、緑と青を少なめ、透明画素を含む）
_SAMPLE_PIXELS = (
    [(255, 0, 0, 255)] * 6 + [(0, 255, 0, 255)] * 3 + [(0, 0, 255, 255)] * 2 + [(10, 10, 10, 0)] * 5
)


# {
#   責務: [_hexes: 代表色tupleから色コードだけを順に取り出す]
#   処理: [各PaletteColorのhexを同じ順で並べる]
#   引数: [palette: 代表色のtuple]
#   戻り値: [list[str]: 色コードの一覧]
# }
def _hexes(palette: tuple[PaletteColor, ...]) -> list[str]:
    return [color.hex for color in palette]


# {
#   責務: [MascotPaletteTest: 代表色抽出の決定性・上限・除外規則を確認する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [同一入力の再現性、入力順非依存、上位N色、透明画素除外、空入力、範囲外引数、Pillow経由の結果を検証する]
# }
class MascotPaletteTest(unittest.TestCase):
    # {
    #   責務: [test_same_input_gives_same_palette: 同じ入力で同じ代表色が得られることを確認する]
    #   処理: [同じ画素列を2回渡し、結果が一致することを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_same_input_gives_same_palette(self) -> None:
        first = extract_palette(_SAMPLE_PIXELS)
        second = extract_palette(_SAMPLE_PIXELS)
        self.assertEqual(first, second)

    # {
    #   責務: [test_input_order_does_not_change_palette: 画素の順序を変えても結果が同じことを確認する]
    #   処理: [画素を逆順にして抽出し、元の結果と一致することを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_input_order_does_not_change_palette(self) -> None:
        forward = extract_palette(_SAMPLE_PIXELS)
        reversed_result = extract_palette(list(reversed(_SAMPLE_PIXELS)))
        self.assertEqual(forward, reversed_result)

    # {
    #   責務: [test_quantized_representative_value: 量子化の代表値（ビン中心）が#RRGGBBになることを確認する]
    #   処理: [純赤を4bit量子化し、ビン中心の#F80808になることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_quantized_representative_value(self) -> None:
        palette = extract_palette([(255, 0, 0, 255)])
        self.assertEqual(_hexes(palette), ["#F80808"])
        self.assertEqual(palette[0].ratio, 1.0)

    # {
    #   責務: [test_frequency_order_and_top_n_limit: 頻度降順で上位N色までしか返さないことを確認する]
    #   処理: [3色の画素から2色だけ抽出し、頻度の高い順に並ぶことを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_frequency_order_and_top_n_limit(self) -> None:
        palette = extract_palette(_SAMPLE_PIXELS, max_colors=2)
        self.assertEqual(_hexes(palette), ["#F80808", "#08F808"])
        self.assertLessEqual(len(palette), 2)

    # {
    #   責務: [test_never_exceeds_max_colors: 色数が多くても上限を超えないことを確認する]
    #   処理: [16段階の赤を含む画素から上限を指定して抽出し、件数が上限以下であることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_never_exceeds_max_colors(self) -> None:
        pixels = [(value, 0, 0) for value in range(0, 256, 16)]
        for max_colors in range(1, MAX_PALETTE_COLORS + 1):
            palette = extract_palette(pixels, max_colors=max_colors)
            self.assertEqual(len(palette), max_colors)

    # {
    #   責務: [test_tie_breaks_by_color_code: 同数の色が色コード昇順で並ぶことを確認する]
    #   処理: [同じ頻度の2色を逆順で渡し、色コードの小さい方が先頭になることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_tie_breaks_by_color_code(self) -> None:
        palette = extract_palette([(0, 0, 255), (255, 0, 0)])
        self.assertEqual(_hexes(palette), ["#0808F8", "#F80808"])

    # {
    #   責務: [test_transparent_pixels_are_excluded: 透明画素が代表色と割合に入らないことを確認する]
    #   処理: [透明画素だけの入力と、透明画素を加えた入力の結果が同じになることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_transparent_pixels_are_excluded(self) -> None:
        opaque_only = extract_palette([(255, 0, 0, 255)] * 2)
        with_transparent = extract_palette([(255, 0, 0, 255)] * 2 + [(0, 0, 0, 0)] * 10)
        self.assertEqual(opaque_only, with_transparent)
        self.assertEqual(extract_palette([(0, 0, 0, 0)] * 4), ())

    # {
    #   責務: [test_empty_input_returns_empty_tuple: 空入力で空タプルが返ることを確認する]
    #   処理: [空のiterableと空のlistの両方で空タプルを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_input_returns_empty_tuple(self) -> None:
        self.assertEqual(extract_palette([]), ())
        self.assertEqual(extract_palette(iter(())), ())

    # {
    #   責務: [test_ratio_sum_is_at_most_one: 割合の合計が1以下であることを確認する]
    #   処理: [上位色の割合を合計し、1以下（誤差を含め1に近い）ことを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_ratio_sum_is_at_most_one(self) -> None:
        palette = extract_palette(_SAMPLE_PIXELS)
        total = sum(color.ratio for color in palette)
        self.assertLessEqual(total, 1.0 + 1e-9)
        self.assertGreater(total, 0.0)

    # {
    #   責務: [test_invalid_options_raise_value_error: max_colorsと量子化ビットの範囲外を拒否することを確認する]
    #   処理: [0と上限超過、bool、量子化ビットの範囲外で ValueError になることを検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 期待した ValueError が出ない場合]
    # }
    def test_invalid_options_raise_value_error(self) -> None:
        for max_colors in (0, MAX_PALETTE_COLORS + 1, True, "3"):
            with self.subTest(max_colors=max_colors):
                with self.assertRaises(ValueError):
                    extract_palette(_SAMPLE_PIXELS, max_colors=max_colors)  # type: ignore[arg-type]
        for quantize_bits in (0, 9):
            with self.subTest(quantize_bits=quantize_bits):
                with self.assertRaises(ValueError):
                    extract_palette(_SAMPLE_PIXELS, quantize_bits=quantize_bits)

    # {
    #   責務: [test_image_extraction_matches_pixel_extraction: Pillowで作ったPNGの結果が画素直接入力と一致することを確認する]
    #   処理: [一時ディレクトリに小さいPNGを作り、画像経由と画素経由の結果を比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_image_extraction_matches_pixel_extraction(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir).resolve() / "mascot.png"
            image = Image.new("RGBA", (4, 2), (255, 0, 0, 255))
            image.putpixel((0, 0), (0, 255, 0, 255))
            image.putpixel((1, 0), (0, 0, 0, 0))
            image.save(image_path)

            from_image = extract_palette_from_image(image_path, max_colors=2)
            expected_pixels = list(Image.open(image_path).convert("RGBA").getdata())
            from_pixels = extract_palette(expected_pixels, max_colors=2)
            again = extract_palette_from_image(image_path, max_colors=2)

        self.assertEqual(from_image, from_pixels)
        self.assertEqual(from_image, again)

    # {
    #   責務: [test_missing_image_raises_file_not_found: 存在しない画像パスでFileNotFoundErrorになることを確認する]
    #   処理: [一時ディレクトリ内の存在しないファイルを指定し、例外を検証する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 期待した例外が出ない場合]
    # }
    def test_missing_image_raises_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = Path(temp_dir).resolve() / "missing.png"
            with self.assertRaises(FileNotFoundError):
                extract_palette_from_image(missing)


if __name__ == "__main__":
    unittest.main()
