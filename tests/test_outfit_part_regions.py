from __future__ import annotations

import unittest
from pathlib import Path

from scripts.backend.outfit_part_regions import (
    build_parts_tag_line,
    make_parts_tag_image,
    region_boxes,
    union_box,
)


# {
#   責務: [OutfitPartRegionsTests: 人体パーシングの部位から服の領域を作り、領域ごとの判定を1行にまとめる処理を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitPartRegionsTests(unittest.TestCase):
    # {
    #   責務: [test_union_box_wraps_all_boxes: 複数の矩形を囲む1つの矩形になることを検証する]
    #   処理: [2つの矩形を渡し、最小と最大の辺を持つ矩形になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_union_box_wraps_all_boxes(self):
        self.assertEqual(union_box([(10, 20, 30, 40), (5, 25, 15, 60)]), (5, 20, 30, 60))

    # {
    #   責務: [test_union_box_rejects_empty: 矩形が無い時に拒否することを検証する]
    #   処理: [空の列を渡し、ValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_union_box_rejects_empty(self):
        with self.assertRaises(ValueError):
            union_box([])

    # {
    #   責務: [test_region_boxes_groups_parts_and_drops_others: 部位を服の領域にまとめ、服でない部位を捨てることを検証する]
    #   処理: [上の服とワンピース、靴2つ、顔を渡し、上・靴の領域にまとまり顔が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_region_boxes_groups_parts_and_drops_others(self):
        part_boxes = {
            "Upper-clothes": (10, 10, 50, 60),
            "Dress": (20, 5, 60, 70),
            "Left-shoe": (10, 90, 20, 100),
            "Right-shoe": (30, 90, 40, 100),
            "Face": (0, 0, 5, 5),
        }
        self.assertEqual(
            region_boxes(part_boxes),
            {"upper": (10, 5, 60, 70), "shoes": (10, 90, 40, 100)},
        )

    # {
    #   責務: [test_build_line_orders_regions_and_dedupes: 領域を上・下・靴の順にし、同じタグを1つにすることを検証する]
    #   処理: [靴・上・下の順に渡した判定結果を、上・下・靴の順で1行にまとまり、白が1つだけになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_line_orders_regions_and_dedupes(self):
        lines = {
            "shoes": "black, boots",
            "upper": "white, shirt",
            "lower": "white, skirt",
        }
        self.assertEqual(build_parts_tag_line(lines), "white, shirt, skirt, black, boots")

    # {
    #   責務: [test_build_line_skips_empty_regions: 判定結果が空の領域を飛ばすことを検証する]
    #   処理: [下の領域だけ空の判定結果を渡し、残りの領域だけが並ぶことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_line_skips_empty_regions(self):
        self.assertEqual(build_parts_tag_line({"upper": "shirt", "lower": ""}), "shirt")

    # {
    #   責務: [test_make_parts_tag_image_classifies_each_region: 部位の領域ごとに判定し、1行にまとめることを検証する]
    #   処理: [偽の部位矩形と偽の領域判定を渡し、上と下の判定が1行に入ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_make_parts_tag_image_classifies_each_region(self):
        calls: list[tuple[str, tuple[int, int, int, int]]] = []

        # {
        #   責務: [fake_segment: 画像に対する偽の部位矩形を返す]
        #   処理: [上の服と下のパンツの矩形を返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [dict[str, tuple[int, int, int, int]]: 部位名から矩形への対応]
        # }
        def fake_segment(path: Path):
            return {"Upper-clothes": (0, 0, 10, 10), "Pants": (0, 20, 10, 30)}

        # {
        #   責務: [fake_classify: 領域の判定結果を偽の値で返し、呼ばれた領域を記録する]
        #   処理: [呼び出しを記録し、領域に応じたタグ行を返す]
        #   引数: [path: 画像のパス, box: 領域の矩形]
        #   戻り値: [str: 判定結果のタグ行]
        # }
        def fake_classify(path: Path, box: tuple[int, int, int, int]) -> str:
            calls.append(("region", box))
            return "white, shirt" if box[1] == 0 else "navy, pants"

        tag_image = make_parts_tag_image(fake_segment, fake_classify)
        self.assertEqual(tag_image(Path("a.png")), "white, shirt, navy, pants")
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
