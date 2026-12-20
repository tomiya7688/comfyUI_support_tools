from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from .contracts.mascot_profile import MAX_PALETTE_COLORS, PaletteColor

# 量子化ビット数の許容範囲（8は量子化なし）
_MIN_QUANTIZE_BITS = 1
_MAX_QUANTIZE_BITS = 8
# チャンネル値の最大値（8bit）
_MAX_CHANNEL = 255


# {
#   責務: [_is_channel: 画素のチャンネル値が0〜255の整数かを判定する]
#   処理: [bool以外の整数で範囲内かを確認する]
#   引数: [value: 判定対象の値]
#   戻り値: [bool: 有効なチャンネル値ならTrue]
# }
def _is_channel(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= _MAX_CHANNEL


# {
#   責務: [_validate_options: 抽出オプションの範囲を検証する]
#   処理: [max_colors、quantize_bits、ignore_alpha_belowの型と範囲を確認する]
#   引数: [max_colors: 上位色数, quantize_bits: 量子化ビット数, ignore_alpha_below: 透明とみなすalpha閾値]
#   戻り値: []
#   エラー: [ValueError: いずれかの値が範囲外または型不正の場合]
# }
def _validate_options(max_colors: int, quantize_bits: int, ignore_alpha_below: int) -> None:
    if (
        isinstance(max_colors, bool)
        or not isinstance(max_colors, int)
        or not 1 <= max_colors <= MAX_PALETTE_COLORS
    ):
        raise ValueError(f"max_colorsは1〜{MAX_PALETTE_COLORS}の整数で指定してください")
    if (
        isinstance(quantize_bits, bool)
        or not isinstance(quantize_bits, int)
        or not _MIN_QUANTIZE_BITS <= quantize_bits <= _MAX_QUANTIZE_BITS
    ):
        raise ValueError(
            f"quantize_bitsは{_MIN_QUANTIZE_BITS}〜{_MAX_QUANTIZE_BITS}の整数で指定してください"
        )
    if not _is_channel(ignore_alpha_below):
        raise ValueError("ignore_alpha_belowは0〜255の整数で指定してください")


# {
#   責務: [_bin_to_hex: 量子化されたビンを代表値（ビン中心）の#RRGGBBへ変換する]
#   処理: [各チャンネルのビン番号を左シフトし、ビン幅の半分を加えて大文字16進にする]
#   引数: [key: 各チャンネルのビン番号の組, shift: 元のビット数からの省略ビット数]
#   戻り値: [str: 大文字の#RRGGBB形式の色コード]
# }
def _bin_to_hex(key: tuple[int, int, int], shift: int) -> str:
    half_bin = (1 << shift) >> 1
    red, green, blue = (((index << shift) + half_bin) for index in key)
    return f"#{red:02X}{green:02X}{blue:02X}"


# {
#   責務: [extract_palette: 画像画素から決定的な代表色の上位N色を抽出する]
#   処理: [透明画素を除外し、各チャンネルを量子化して頻度を数え、頻度降順・同数は色コード昇順で上位N色を返す]
#   引数: [pixels: RGBまたはRGBAの画素tupleの反復可能オブジェクト, max_colors: 返す最大色数, quantize_bits: チャンネルごとの量子化ビット数, ignore_alpha_below: この値未満のalphaを透明として除外する閾値]
#   戻り値: [tuple[PaletteColor, ...]: 頻度降順の代表色。有効画素が0件なら空タプル]
#   エラー: [ValueError: オプションや画素の形式が不正な場合]
# }
def extract_palette(
    pixels: Iterable[tuple[int, ...]],
    max_colors: int = MAX_PALETTE_COLORS,
    quantize_bits: int = 4,
    ignore_alpha_below: int = 128,
) -> tuple[PaletteColor, ...]:
    _validate_options(max_colors, quantize_bits, ignore_alpha_below)
    # 量子化で捨てる下位ビット数
    shift = 8 - quantize_bits
    counts: Counter[tuple[int, int, int]] = Counter()
    for pixel in pixels:
        channels = tuple(pixel)
        if len(channels) == 4:
            alpha = channels[3]
            if not _is_channel(alpha):
                raise ValueError("alphaは0〜255の整数で指定してください")
            # 透明に近い画素は代表色の対象から除外する
            if alpha < ignore_alpha_below:
                continue
            rgb = channels[:3]
        elif len(channels) == 3:
            rgb = channels
        else:
            raise ValueError("画素はRGBまたはRGBAのtupleで指定してください")
        if not all(_is_channel(value) for value in rgb):
            raise ValueError("色チャンネルは0〜255の整数で指定してください")
        counts[(rgb[0] >> shift, rgb[1] >> shift, rgb[2] >> shift)] += 1

    total = sum(counts.values())
    if total == 0:
        return ()
    # 同数の順序を色コードで決め、入力順に依存しない結果にする
    ranked = sorted(
        ((key, count, _bin_to_hex(key, shift)) for key, count in counts.items()),
        key=lambda item: (-item[1], item[2]),
    )
    return tuple(
        PaletteColor(hex=color_hex, ratio=count / total)
        for _key, count, color_hex in ranked[:max_colors]
    )
