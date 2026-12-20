from __future__ import annotations

from pathlib import Path

from .contracts.mascot_profile import MAX_PALETTE_COLORS, PaletteColor
from .mascot_palette import extract_palette


# {
#   責務: [extract_palette_from_image: 画像ファイルから代表色を抽出する薄いアダプタを提供する]
#   処理: [パスを解決して存在を確認し、Pillowで開いてRGBAの画素列にしてからextract_paletteへ渡す]
#   引数: [path: 画像ファイルのパス, max_colors: 返す最大色数, quantize_bits: チャンネルごとの量子化ビット数, ignore_alpha_below: 透明とみなすalpha閾値]
#   戻り値: [tuple[PaletteColor, ...]: 頻度降順の代表色]
#   エラー: [FileNotFoundError: パスが存在しない、またはファイルでない場合, ValueError: オプションが不正な場合]
# }
def extract_palette_from_image(
    path: str | Path,
    max_colors: int = MAX_PALETTE_COLORS,
    quantize_bits: int = 4,
    ignore_alpha_below: int = 128,
) -> tuple[PaletteColor, ...]:
    # Windowsのパス表記ゆれを避けるため、比較前に絶対パスへ解決する
    image_path = Path(path).resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"画像ファイルが見つかりません: {image_path}")
    # Pillowは使用時だけ読み込む（テストや他の処理の起動を軽くするため）
    from PIL import Image

    with Image.open(image_path) as image:
        pixels = list(image.convert("RGBA").getdata())
    return extract_palette(
        pixels,
        max_colors=max_colors,
        quantize_bits=quantize_bits,
        ignore_alpha_below=ignore_alpha_below,
    )
