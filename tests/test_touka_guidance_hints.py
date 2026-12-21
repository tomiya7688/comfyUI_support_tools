"""Tests for the Touka guidance hint contract and the pure guide-map builder."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.touka_guidance_hints import (
    CategoryHint,
    GuidanceHints,
    GuidanceMap,
    LineHint,
    PointHint,
    build_guidance_map,
)


# {
# 責務: [ _hints: テスト用に点・線・カテゴリを指定してGuidanceHintsを作る ]
# 処理: [ 1: 指定されたヒントをGuidanceHintsに詰める ]
# 引数: [ points: 点ヒントの列, lines: 線ヒントの列, category: カテゴリヒント（省略可） ]
# 戻り値: [ GuidanceHints: 作成したヒントの集合 ]
# }
def _hints(points=(), lines=(), category=None) -> GuidanceHints:
    return GuidanceHints(points=tuple(points), lines=tuple(lines), category=category)


# {
# 責務: [ TouakaGuidanceHintsTest: ヒント契約とガイド配列生成の単体テストをまとめる ]
# 処理: [ 1: 範囲外・決定性・順序独立性・チャンネル対応・不変性を個別に検証する ]
# フィールド: [ なし ]
# }
class TouakaGuidanceHintsTest(unittest.TestCase):
    # {
    # 責務: [ test_point_outside_image_is_rejected: 画像範囲外の点ヒントが拒否されることを確かめる ]
    # 処理: [ 1: 横方向に範囲外の点を作り拒否されるか確認する, 2: 縦方向の負の座標も拒否されるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_point_outside_image_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_guidance_map(4, 3, _hints(points=[PointHint(4, 0, "surface")]))
        with self.assertRaises(ValueError):
            build_guidance_map(4, 3, _hints(points=[PointHint(0, -1, "surface")]))

    # {
    # 責務: [ test_line_point_outside_image_is_rejected: 線ヒントの点が範囲外なら拒否されることを確かめる ]
    # 処理: [ 1: 線の途中の点が範囲外の場合に例外になるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_line_point_outside_image_is_rejected(self) -> None:
        line = LineHint(points=((0, 0), (5, 2)), kind="surface")
        with self.assertRaises(ValueError):
            build_guidance_map(4, 3, _hints(lines=[line]))

    # {
    # 責務: [ test_same_input_gives_same_result: 同じヒントからは毎回同じガイド配列が得られることを確かめる ]
    # 処理: [ 1: 同じ入力で2回作成する, 2: 結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self) -> None:
        hints = _hints(
            points=[PointHint(1, 1, "surface", 0.8), PointHint(3, 2, "background")],
            lines=[LineHint(points=((0, 0), (4, 3)), kind="contour", weight=0.5)],
            category=CategoryHint("clothing"),
        )
        first = build_guidance_map(5, 4, hints)
        second = build_guidance_map(5, 4, hints)
        self.assertEqual(first, second)

    # {
    # 責務: [ test_hint_order_does_not_change_result: ヒントの並び順が結果に影響しないことを確かめる ]
    # 処理: [ 1: 同じ点を逆順に並べたヒントを作る, 2: 両者のガイド配列が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_hint_order_does_not_change_result(self) -> None:
        a = PointHint(1, 1, "surface", 0.4)
        b = PointHint(1, 1, "hidden", 0.9)
        forward = build_guidance_map(3, 3, _hints(points=[a, b]))
        backward = build_guidance_map(3, 3, _hints(points=[b, a]))
        self.assertEqual(forward, backward)
        self.assertEqual(forward.at(1, 1)[0], 0.9)

    # {
    # 責務: [ test_empty_hints_give_zero_guide: ヒントが無い場合に全画素0のガイドになることを確かめる ]
    # 処理: [ 1: 空のヒントで作成する, 2: 全チャンネルが0でカテゴリがNoneであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_hints_give_zero_guide(self) -> None:
        guide = build_guidance_map(2, 2, GuidanceHints())
        self.assertEqual(guide.object_weight, (0.0,) * 4)
        self.assertEqual(guide.background_weight, (0.0,) * 4)
        self.assertEqual(guide.contour_weight, (0.0,) * 4)
        self.assertIsNone(guide.category)

    # {
    # 責務: [ test_point_kinds_map_to_channels: 点の種類が正しい出力チャンネルへ描かれることを確かめる ]
    # 処理: [ 1: 表面・隠れ・背景・輪郭の点を作る, 2: 各画素の3チャンネルの値を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_point_kinds_map_to_channels(self) -> None:
        guide = build_guidance_map(
            4,
            1,
            _hints(
                points=[
                    PointHint(0, 0, "surface"),
                    PointHint(1, 0, "hidden", 0.5),
                    PointHint(2, 0, "background"),
                    PointHint(3, 0, "edge", 0.25),
                ]
            ),
        )
        self.assertEqual(guide.at(0, 0), (1.0, 0.0, 0.0))
        self.assertEqual(guide.at(1, 0), (0.5, 0.0, 0.0))
        self.assertEqual(guide.at(2, 0), (0.0, 1.0, 0.0))
        self.assertEqual(guide.at(3, 0), (0.0, 0.0, 0.25))

    # {
    # 責務: [ test_line_is_rasterized_between_points: 線ヒントが隣り合う点の間を画素で連結することを確かめる ]
    # 処理: [ 1: 斜めの2点を結ぶ線を作る, 2: 両端と途中の画素が描かれ、線外の画素が0のままであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_line_is_rasterized_between_points(self) -> None:
        guide = build_guidance_map(
            3,
            3,
            _hints(lines=[LineHint(points=((0, 0), (2, 2)), kind="exclude")]),
        )
        for x, y in ((0, 0), (1, 1), (2, 2)):
            self.assertEqual(guide.at(x, y), (0.0, 1.0, 0.0))
        self.assertEqual(guide.at(2, 0), (0.0, 0.0, 0.0))

    # {
    # 責務: [ test_invalid_kind_and_weight_are_rejected: 不正な種類・重み・空の線が拒否されることを確かめる ]
    # 処理: [ 1: 未知の点種類、範囲外の重み、NaNの重み、空の線をそれぞれ作り例外になるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_kind_and_weight_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            PointHint(0, 0, "color_sample")
        with self.assertRaises(ValueError):
            PointHint(0, 0, "surface", 0.0)
        with self.assertRaises(ValueError):
            PointHint(0, 0, "surface", 1.5)
        with self.assertRaises(ValueError):
            PointHint(0, 0, "surface", float("nan"))
        with self.assertRaises(ValueError):
            LineHint(points=(), kind="surface")

    # {
    # 責務: [ test_bool_coordinates_and_unknown_category_are_rejected: bool座標と許可外のカテゴリが拒否されることを確かめる ]
    # 処理: [ 1: bool型の座標で点を作り例外になるか確認する, 2: 許可されていないカテゴリで例外になるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bool_coordinates_and_unknown_category_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            PointHint(True, 0, "surface")
        with self.assertRaises(ValueError):
            CategoryHint("spaceship")

    # {
    # 責務: [ test_hint_and_guide_are_immutable: ヒントとガイド配列が生成後に変更できないことを確かめる ]
    # 処理: [ 1: 点ヒントの座標を書き換えて例外になるか確認する, 2: ガイド配列の幅を書き換えて例外になるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_hint_and_guide_are_immutable(self) -> None:
        point = PointHint(0, 0, "surface")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            point.x = 1  # type: ignore[misc]
        guide = build_guidance_map(2, 2, GuidanceHints())
        self.assertIsInstance(guide, GuidanceMap)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            guide.width = 9  # type: ignore[misc]

    # {
    # 責務: [ test_category_is_passed_through: カテゴリヒントがガイドのカテゴリ名として返ることを確かめる ]
    # 処理: [ 1: カテゴリ付きのヒントから作成する, 2: カテゴリ名が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_category_is_passed_through(self) -> None:
        guide = build_guidance_map(2, 2, _hints(category=CategoryHint("clothing")))
        self.assertEqual(guide.category, "clothing")


if __name__ == "__main__":
    unittest.main()
