"""Tests for the composition template pure logic (normalize, save format, adaptation)."""

import json
import unittest

from src.comfyui_support_tools.shared.composition_template import (
    CompositionTemplate,
    SubjectRegion,
    adapt_template,
    aspect_ratio_of,
    dumps_template,
    loads_template,
    main_subject_region,
    normalize_box,
    template_from_dict,
    template_to_dict,
    to_pixel_regions,
)


# {
# 責務: [ _template: テスト用に主題・背景・姿勢を含むテンプレートを作る ]
# 処理: [ 1: 主題領域を作る, 2: 背景領域を作る, 3: テンプレートを作る ]
# 引数: [ aspect_ratio: 幅÷高さ, regions: 領域の列（Noneなら既定の主題と背景）, horizon: 地平線（任意） ]
# 戻り値: [ CompositionTemplate: 作成したテンプレート ]
# }
def _template(
    aspect_ratio: float = 16 / 9,
    regions: tuple[SubjectRegion, ...] | None = None,
    horizon: float | None = None,
) -> CompositionTemplate:
    if regions is None:
        regions = (
            SubjectRegion(
                role="main_subject",
                bbox=(0.45, 0.2, 0.55, 0.8),
                depth_layer="midground",
                depth_order=0,
                facing_direction="right",
                attention_weight=0.9,
                pose_keypoints=(("head", 0.5, 0.25), ("hand", 0.7, 0.5)),
            ),
            SubjectRegion(role="background_element", bbox=(0.0, 0.0, 0.1, 0.3)),
        )
    return CompositionTemplate(
        aspect_ratio=aspect_ratio,
        confidence=0.8,
        extraction_provenance="numeric_input",
        shot_type="full_body",
        camera_angle="eye_level",
        horizon=horizon,
        vanishing_points=((1.4, 0.3),),
        regions=regions,
    )


# {
# 責務: [ NormalizeBoxTest: normalize_boxとaspect_ratio_ofの正規化と検証を検証する ]
# フィールド: [ なし ]
# }
class NormalizeBoxTest(unittest.TestCase):
    # {
    # 責務: [ test_same_composition_has_same_coordinates_at_any_resolution: 解像度が違っても同じ構図は同じ正規化座標になることを検証する ]
    # 処理: [ 1: 1920x1080の範囲を正規化する, 2: 640x360の同じ比率の範囲を正規化する, 3: 両者が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_composition_has_same_coordinates_at_any_resolution(self) -> None:
        large = normalize_box(480, 270, 1440, 810, 1920, 1080)
        small = normalize_box(160, 90, 480, 270, 640, 360)
        self.assertEqual(large, (0.25, 0.25, 0.75, 0.75))
        self.assertEqual(small, large)

    # {
    # 責務: [ test_rejects_box_outside_source: 元画像の外に出る範囲を拒否することを検証する ]
    # 処理: [ 1: 右端が元画像を超える範囲を試す, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_box_outside_source(self) -> None:
        with self.assertRaises(ValueError):
            normalize_box(0, 0, 101, 10, 100, 100)

    # {
    # 責務: [ test_rejects_empty_box: 面積が0の範囲を拒否することを検証する ]
    # 処理: [ 1: 幅0の範囲を試す, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_box(self) -> None:
        with self.assertRaises(ValueError):
            normalize_box(10, 10, 10, 20, 100, 100)

    # {
    # 責務: [ test_rejects_invalid_source_size: 元画像の大きさが不正なら拒否することを検証する ]
    # 処理: [ 1: 0の横幅を試す, 2: boolの縦幅を試す, 3: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_source_size(self) -> None:
        with self.assertRaises(ValueError):
            normalize_box(0, 0, 1, 1, 0, 10)
        with self.assertRaises(ValueError):
            normalize_box(0, 0, 1, 1, 10, True)

    # {
    # 責務: [ test_aspect_ratio_of: 画像の大きさから幅÷高さを求めることを検証する ]
    # 処理: [ 1: 16:9の大きさを試す, 2: 0の高さを拒否することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_aspect_ratio_of(self) -> None:
        self.assertAlmostEqual(aspect_ratio_of(1920, 1080), 16 / 9)
        with self.assertRaises(ValueError):
            aspect_ratio_of(1920, 0)


# {
# 責務: [ ValidationTest: SubjectRegionとCompositionTemplateの値の検証を検証する ]
# フィールド: [ なし ]
# }
class ValidationTest(unittest.TestCase):
    # {
    # 責務: [ test_region_rejects_invalid_values: 役割・範囲・任意項目の不正な値を拒否することを検証する ]
    # 処理: [ 1: 未知の役割を試す, 2: x0>=x1の範囲を試す, 3: boolのdepth_orderを試す, 4: 注目度の範囲外を試す ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_region_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            SubjectRegion(role="sky", bbox=(0.0, 0.0, 1.0, 1.0))
        with self.assertRaises(ValueError):
            SubjectRegion(role="main_subject", bbox=(0.6, 0.0, 0.5, 1.0))
        with self.assertRaises(ValueError):
            SubjectRegion(role="main_subject", bbox=(0.0, 0.0, 1.0, 1.0), depth_order=True)
        with self.assertRaises(ValueError):
            SubjectRegion(role="main_subject", bbox=(0.0, 0.0, 1.0, 1.0), attention_weight=1.5)

    # {
    # 責務: [ test_template_rejects_invalid_values: テンプレートの信頼度・アスペクト比・主題数の不正を拒否することを検証する ]
    # 処理: [ 1: 0以下のアスペクト比を試す, 2: 範囲外の信頼度を試す, 3: 主題が2つの場合を試す ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_template_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            _template(aspect_ratio=0)
        with self.assertRaises(ValueError):
            CompositionTemplate(
                aspect_ratio=1, confidence=1.2, extraction_provenance="manual_trace"
            )
        main = SubjectRegion(role="main_subject", bbox=(0.0, 0.0, 0.5, 0.5))
        with self.assertRaises(ValueError):
            _template(regions=(main, main))

    # {
    # 責務: [ test_pose_is_optional: 姿勢キーポイントを持たない領域も有効であることを検証する ]
    # 処理: [ 1: 姿勢なしの領域を作る, 2: キーポイントが空のタプルであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_pose_is_optional(self) -> None:
        region = SubjectRegion(role="empty_space", bbox=(0.0, 0.0, 0.3, 1.0))
        self.assertEqual(region.pose_keypoints, ())


# {
# 責務: [ SaveFormatTest: 保存形式の往復・決定性・抽象化の強制を検証する ]
# フィールド: [ なし ]
# }
class SaveFormatTest(unittest.TestCase):
    # {
    # 責務: [ test_round_trip_keeps_template: JSONへ保存して読み戻すと同じテンプレートになることを検証する ]
    # 処理: [ 1: テンプレートをJSON文字列にする, 2: 読み戻す, 3: 元と一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_round_trip_keeps_template(self) -> None:
        original = _template(horizon=0.4)
        self.assertEqual(loads_template(dumps_template(original)), original)

    # {
    # 責務: [ test_dump_is_deterministic: 同じテンプレートから常に同じJSON文字列ができることを検証する ]
    # 処理: [ 1: 同じテンプレートを2回文字列にする, 2: 一致することを確認する, 3: 構図の項目だけがあることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_dump_is_deterministic(self) -> None:
        text = dumps_template(_template())
        self.assertEqual(text, dumps_template(_template()))
        data = json.loads(text)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["extraction_provenance"], "numeric_input")

    # {
    # 責務: [ test_rejects_identity_and_style_keys: 構図以外の情報（style・identity・color）を保存・読込の両方で拒否することを検証する ]
    # 処理: [ 1: 保存形式へ禁止キーを追加する, 2: 読込がValueErrorになることを確認する, 3: 領域の中の禁止キーも拒否されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_identity_and_style_keys(self) -> None:
        data = template_to_dict(_template())
        data["style"] = "watercolor"
        with self.assertRaises(ValueError):
            template_from_dict(data)
        data = template_to_dict(_template())
        data["regions"][0]["identity"] = "character-a"
        with self.assertRaises(ValueError):
            template_from_dict(data)

    # {
    # 責務: [ test_rejects_unknown_keys_and_bad_version: 未知のキー・未対応のschema_version・必須項目不足を拒否することを検証する ]
    # 処理: [ 1: 未知キーを追加して拒否を確認する, 2: schema_versionを変えて拒否を確認する, 3: 必須のconfidenceを外して拒否を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_unknown_keys_and_bad_version(self) -> None:
        data = template_to_dict(_template())
        data["memo"] = "x"
        with self.assertRaises(ValueError):
            template_from_dict(data)
        data = template_to_dict(_template())
        data["schema_version"] = 2
        with self.assertRaises(ValueError):
            template_from_dict(data)
        data = template_to_dict(_template())
        del data["confidence"]
        with self.assertRaises(ValueError):
            template_from_dict(data)


# {
# 責務: [ AdaptationTest: crop・fit による別アスペクト比への適用と投影を検証する ]
# フィールド: [ なし ]
# }
class AdaptationTest(unittest.TestCase):
    # {
    # 責務: [ test_same_aspect_is_identity: 同じアスペクト比への適用では座標が変わらないことを検証する ]
    # 処理: [ 1: 同じ比率でcropを適用する, 2: 領域と地平線が変わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_aspect_is_identity(self) -> None:
        template = _template(horizon=0.4)
        adapted = adapt_template(template, 16 / 9, "crop")
        self.assertEqual(adapted.regions, template.regions)
        self.assertAlmostEqual(adapted.horizon, 0.4)

    # {
    # 責務: [ test_crop_16x9_to_9x16_keeps_main_subject: 16:9から9:16へ切り出すと主題が中央に残り、範囲が拡大されることを検証する ]
    # 処理: [ 1: 主題が中央の16:9テンプレートを9:16へcropする, 2: 主題の範囲が窓の中央へ寄ることを確認する, 3: 背景が窓の外なら除かれることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_crop_16x9_to_9x16_keeps_main_subject(self) -> None:
        template = _template(
            regions=(
                SubjectRegion(role="main_subject", bbox=(0.45, 0.2, 0.55, 0.8)),
                SubjectRegion(role="background_element", bbox=(0.0, 0.0, 0.1, 0.3)),
            )
        )
        adapted = adapt_template(template, 9 / 16, "crop")
        self.assertEqual(adapted.aspect_ratio, 9 / 16)
        main = main_subject_region(adapted)
        self.assertIsNotNone(main)
        # 窓の幅は 0.5625 / 1.7778 = 0.3164。主題の中心は窓の中央に来る
        x0, y0, x1, y1 = main.bbox
        self.assertAlmostEqual((x0 + x1) / 2, 0.5, places=6)
        self.assertAlmostEqual(y1 - y0, 0.6, places=6)
        self.assertEqual(len(adapted.regions), 1)

    # {
    # 責務: [ test_crop_raises_when_main_subject_does_not_fit: 主題が切り出し窓より大きい場合に拒否することを検証する ]
    # 処理: [ 1: 横幅の広い主題を持つテンプレートを9:16へcropする, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_crop_raises_when_main_subject_does_not_fit(self) -> None:
        template = _template(
            regions=(SubjectRegion(role="main_subject", bbox=(0.0, 0.0, 0.9, 1.0)),)
        )
        with self.assertRaises(ValueError):
            adapt_template(template, 9 / 16, "crop")

    # {
    # 責務: [ test_fit_keeps_whole_composition: fitで全体を余白付きで収め、比率の違う方向に余白を置くことを検証する ]
    # 処理: [ 1: 16:9をfitで9:16へ適用する, 2: 横幅いっぱいで縦が中央に寄ることを確認する, 3: 主題の座標が写像どおりか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fit_keeps_whole_composition(self) -> None:
        template = _template(
            regions=(SubjectRegion(role="main_subject", bbox=(0.0, 0.0, 1.0, 1.0)),),
        )
        adapted = adapt_template(template, 9 / 16, "fit")
        bbox = adapted.regions[0].bbox
        scale_y = (9 / 16) / (16 / 9)
        offset_y = (1 - scale_y) / 2
        self.assertAlmostEqual(bbox[0], 0.0)
        self.assertAlmostEqual(bbox[1], offset_y, places=6)
        self.assertAlmostEqual(bbox[2], 1.0)
        self.assertAlmostEqual(bbox[3], offset_y + scale_y, places=6)

    # {
    # 責務: [ test_fit_horizon_and_vanishing_points: fitで地平線と消失点が同じ写像で移ることを検証する ]
    # 処理: [ 1: 地平線0.5のテンプレートをfitする, 2: 地平線が写像後のy座標になることを確認する, 3: 消失点が画面外でも保持されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fit_horizon_and_vanishing_points(self) -> None:
        template = _template(horizon=0.5)
        adapted = adapt_template(template, 9 / 16, "fit")
        scale_y = (9 / 16) / (16 / 9)
        offset_y = (1 - scale_y) / 2
        self.assertAlmostEqual(adapted.horizon, offset_y + 0.5 * scale_y, places=6)
        self.assertEqual(len(adapted.vanishing_points), 1)
        self.assertAlmostEqual(adapted.vanishing_points[0][0], 1.4)

    # {
    # 責務: [ test_crop_drops_horizon_outside_frame: 縦方向のcropで地平線が窓の外になったら無い扱いにすることを検証する ]
    # 処理: [ 1: 9:16の主題を上寄りに置いたテンプレートを16:9へcropする, 2: 窓の外へ出る地平線（0.5）でNoneになることを確認する, 3: 窓の内側の地平線（0.2）は残ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_crop_drops_horizon_outside_frame(self) -> None:
        base = dict(
            regions=(SubjectRegion(role="main_subject", bbox=(0.4, 0.05, 0.6, 0.2)),),
        )
        outside = CompositionTemplate(
            aspect_ratio=9 / 16,
            confidence=0.8,
            extraction_provenance="numeric_input",
            horizon=0.5,
            **base,
        )
        self.assertIsNone(adapt_template(outside, 16 / 9, "crop").horizon)
        inside = CompositionTemplate(
            aspect_ratio=9 / 16,
            confidence=0.8,
            extraction_provenance="numeric_input",
            horizon=0.2,
            **base,
        )
        # 窓は縦 0〜0.316 に収まり、0.2 は 0.2/0.316 へ写る
        self.assertAlmostEqual(
            adapt_template(inside, 16 / 9, "crop").horizon, 0.2 / (9 / 16 / (16 / 9))
        )

    # {
    # 責務: [ test_stretch_and_unknown_policy_are_rejected: stretchと未知の方式を拒否することを検証する ]
    # 処理: [ 1: stretchを試す, 2: 未知の方式を試す, 3: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_stretch_and_unknown_policy_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            adapt_template(_template(), 9 / 16, "stretch")
        with self.assertRaises(ValueError):
            adapt_template(_template(), 9 / 16, "reflow")

    # {
    # 責務: [ test_adaptation_does_not_change_input: 適用が元のテンプレートを変更しないことを検証する ]
    # 処理: [ 1: 元のテンプレートを作る, 2: 適用する, 3: 元の比率と領域が変わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_adaptation_does_not_change_input(self) -> None:
        template = _template()
        before = template_to_dict(template)
        adapt_template(template, 9 / 16, "fit")
        self.assertEqual(template_to_dict(template), before)

    # {
    # 責務: [ test_pixel_regions_follow_target_resolution: 同じ構図が別解像度の目標へ比率どおりに投影されることを検証する ]
    # 処理: [ 1: 9:16へ適用したテンプレートを720x1280へ投影する, 2: 同じ構図を1080x1920へ投影する, 3: 主題の範囲が比率どおり一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_pixel_regions_follow_target_resolution(self) -> None:
        template = adapt_template(_template(), 9 / 16, "crop")
        small = to_pixel_regions(template, 720, 1280)
        large = to_pixel_regions(template, 1080, 1920)
        main_small = next(r for r in small if r.role == "main_subject")
        main_large = next(r for r in large if r.role == "main_subject")
        self.assertGreaterEqual(main_small.x1 - main_small.x0, 1)
        self.assertEqual(main_large.y0, round(main_small.y0 * 1.5))
        self.assertEqual(main_large.y1, round(main_small.y1 * 1.5))
        self.assertLessEqual(main_small.x1, 720)
        self.assertLessEqual(main_small.y1, 1280)

    # {
    # 責務: [ test_pixel_regions_reject_invalid_size: 目標サイズが不正なら投影を拒否することを検証する ]
    # 処理: [ 1: 0の横幅を試す, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_pixel_regions_reject_invalid_size(self) -> None:
        with self.assertRaises(ValueError):
            to_pixel_regions(_template(), 0, 10)


if __name__ == "__main__":
    unittest.main()
