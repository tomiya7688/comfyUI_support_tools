"""人体パーシングの部位領域ごとに服を判定し、1フレーム分のタグ行にまとめる。Tkinter非依存。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

# 人体パーシングの部位名（セグメンテーションのラベル）から、服の部位（上・下・靴など）への対応。
# 服として判定するのは上・下・靴。背景や顔などは判定しない。
PARSING_PART_TO_REGION: Mapping[str, str] = {
    "Upper-clothes": "upper",
    "Dress": "upper",
    "Skirt": "lower",
    "Pants": "lower",
    "Left-shoe": "shoes",
    "Right-shoe": "shoes",
}
# タグ行での並び順（上から順に判定結果を連結する）
REGION_ORDER: tuple[str, ...] = ("upper", "lower", "shoes")

Box = tuple[int, int, int, int]


# {
#   責務: [union_box: 複数の矩形（x0, y0, x1, y1）を囲む1つの矩形にする]
#   処理: [1: 各辺の最小・最大を取る, 2: 1つの矩形として返す]
#   引数: [boxes: 矩形の列（空でないこと）]
#   戻り値: [Box: 全部を囲む矩形]
#   エラー: [ValueError: 矩形が1つも無い場合]
# }
def union_box(boxes: list[Box]) -> Box:
    if not boxes:
        raise ValueError("boxes must not be empty")
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


# {
#   責務: [region_boxes: 人体パーシングの部位ごとの矩形を、服の領域（上・下・靴）ごとの矩形にまとめる]
#   処理: [1: 部位名を服の領域へ写像する, 2: 同じ領域の矩形を囲む1つにまとめる, 3: 写像に無い部位は捨てる]
#   引数: [part_boxes: 部位名から矩形への対応]
#   戻り値: [dict[str, Box]: 領域名から矩形への対応（該当が無い領域は含まない）]
# }
def region_boxes(part_boxes: Mapping[str, Box]) -> dict[str, Box]:
    grouped: dict[str, list[Box]] = {}
    for part, box in part_boxes.items():
        region = PARSING_PART_TO_REGION.get(part)
        if region is None:
            continue
        grouped.setdefault(region, []).append(box)
    return {region: union_box(boxes) for region, boxes in grouped.items()}


# {
#   責務: [build_parts_tag_line: 領域ごとの判定結果のタグ行を、上・下・靴の順に1行へまとめる]
#   処理: [1: 領域を REGION_ORDER の順に並べる, 2: 判定結果が空でない領域だけを取り出す, 3: カンマで連結し、同じタグは最初の1つだけ残す]
#   引数: [region_lines: 領域名から判定結果のタグ行への対応]
#   戻り値: [str: カンマ区切りのタグ行。該当が無ければ空文字]
# }
def build_parts_tag_line(region_lines: Mapping[str, str]) -> str:
    tags: list[str] = []
    for region in REGION_ORDER:
        line = region_lines.get(region, "")
        for tag in (part.strip() for part in line.split(",")):
            if tag and tag not in tags:
                tags.append(tag)
    return ", ".join(tags)


# {
#   責務: [make_parts_tag_image: 部位の領域を求める関数と、領域ごとの判定関数から、タグ付け関数（画像→タグ行）を作る]
#   処理: [1: 画像から部位ごとの矩形を求める, 2: 領域ごとに判定関数で服を判定する, 3: 判定結果を1行にまとめる]
#   引数: [segment: 画像パスから部位名→矩形の対応を返す関数, classify_region: 画像パスと領域矩形から、その領域のタグ行を返す関数]
#   戻り値: [Callable[[Path], str]: outfit_video_pipeline の tag_image に渡せる関数]
#   補足: [判定モデルは引数で渡すため、テストでは偽物に置き換えられる]
# }
def make_parts_tag_image(
    segment: Callable[[Path], Mapping[str, Box]],
    classify_region: Callable[[Path, Box], str],
) -> Callable[[Path], str]:
    # {
    #   責務: [tag_image: 1枚の画像について、領域ごとに服を判定して1行にまとめる]
    #   処理: [1: 部位の矩形を領域にまとめる, 2: 領域ごとに判定する, 3: 判定結果を1行にまとめる]
    #   引数: [path: 画像のパス]
    #   戻り値: [str: タグ行。服が無ければ空文字]
    # }
    def tag_image(path: Path) -> str:
        regions = region_boxes(segment(path))
        region_lines = {region: classify_region(path, box) for region, box in regions.items()}
        return build_parts_tag_line(region_lines)

    return tag_image
