"""Tests for the Capture Assistant pure logic (CaptureSet, assessment, routing, privacy)."""

import dataclasses
import math
import unittest

from src.comfyui_support_tools.shared.capture_assistant_core import (
    GENERATOR_BURST,
    GENERATOR_POLARIZATION,
    GENERATOR_SINGLE_IMAGE,
    ISSUE_BLUR,
    ISSUE_DARK_REGION,
    ISSUE_EXPOSURE_CLIPPING,
    ISSUE_MISSING_EXPOSURE_METADATA,
    ISSUE_POLARIZATION_ANGLES_INSUFFICIENT,
    ISSUE_TOO_FEW_FRAMES,
    ISSUE_VIEWPOINT_DIFFERENCE_INSUFFICIENT,
    MODE_BURST,
    MODE_EXPOSURE_BRACKET,
    MODE_POLARIZATION,
    MODE_SINGLE,
    SOURCE_RAW,
    SOURCE_RGB,
    CaptureAvailability,
    CaptureSet,
    ExposureMetadata,
    FrameObservation,
    assess_capture,
    build_generator_inputs,
    build_single_image_set,
    choose_generator_route,
    derive_availability,
    describe_issues,
    ensure_remote_transfer_allowed,
    import_capture_set,
    score_frame_quality,
    summarize_exposure,
)


# {
# 責務: [ _frame: テスト用に既定値の良いフレーム観測を作る ]
# 処理: [ 1: 指定された項目で FrameObservation を作る ]
# 引数: [ frame_id: フレームID, timestamp: 撮影時刻, kwargs: 上書きする項目 ]
# 戻り値: [ FrameObservation: 作成したフレーム観測 ]
# }
def _frame(frame_id: str, timestamp: float, **kwargs) -> FrameObservation:
    values = {"sharpness": 0.9, "offset_px": (float(timestamp) * 10.0, 0.0)}
    values.update(kwargs)
    return FrameObservation(frame_id=frame_id, timestamp_seconds=timestamp, **values)


# {
# 責務: [ _exposure: 露出値（EV100相当）が指定値になる露出記録を作る ]
# 処理: [ 1: 絞りF2、感度100でシャッターを求める, 2: 露出記録を作る ]
# 引数: [ ev: 目標の露出値 ]
# 戻り値: [ ExposureMetadata: 露出記録 ]
# }
def _exposure(ev: float) -> ExposureMetadata:
    shutter = (2.0**2) / (2.0**ev)
    return ExposureMetadata(shutter_seconds=shutter, iso=100, aperture=2.0)


# {
# 責務: [ ExposureMetadataTest: 露出記録の検証と露出値の計算を確認する ]
# フィールド: [ なし ]
# }
class ExposureMetadataTest(unittest.TestCase):
    # {
    # 責務: [ test_exposure_value_matches_formula: 露出値が log2(N²/t) − log2(ISO/100) と一致することを確認する ]
    # 処理: [ 1: 既知の記録で露出値を求める, 2: 期待値と比べる ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_exposure_value_matches_formula(self) -> None:
        meta = ExposureMetadata(shutter_seconds=1 / 125, iso=200, aperture=4.0)
        expected = math.log2(16 * 125) - math.log2(2)
        self.assertAlmostEqual(meta.exposure_value(), expected)

    # {
    # 責務: [ test_exposure_value_is_none_without_shutter_or_aperture: シャッターか絞りが無いと露出値を求めないことを確認する ]
    # 処理: [ 1: シャッター欠落の露出値を確認する, 2: 絞り欠落の露出値を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_exposure_value_is_none_without_shutter_or_aperture(self) -> None:
        self.assertIsNone(ExposureMetadata(aperture=2.0).exposure_value())
        self.assertIsNone(ExposureMetadata(shutter_seconds=0.01).exposure_value())

    # {
    # 責務: [ test_rejects_invalid_values: 不正な露出記録が拒否されることを確認する ]
    # 処理: [ 1: 負のシャッター、0の感度、bool の絞りを拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            ExposureMetadata(shutter_seconds=-1.0)
        with self.assertRaises(ValueError):
            ExposureMetadata(iso=0)
        with self.assertRaises(ValueError):
            ExposureMetadata(aperture=True)  # type: ignore[arg-type]


# {
# 責務: [ FrameObservationTest: フレーム観測の検証と品質スコアを確認する ]
# フィールド: [ なし ]
# }
class FrameObservationTest(unittest.TestCase):
    # {
    # 責務: [ test_rejects_out_of_range_values: 範囲外の値を持つフレームが拒否されることを確認する ]
    # 処理: [ 1: シャープネス超過、未知の由来、偏光角180、空IDを順に拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_out_of_range_values(self) -> None:
        with self.assertRaises(ValueError):
            _frame("a", 0.0, sharpness=1.5)
        with self.assertRaises(ValueError):
            _frame("a", 0.0, source_kind="jpeg")
        with self.assertRaises(ValueError):
            _frame("a", 0.0, polarization_angle_deg=180.0)
        with self.assertRaises(ValueError):
            FrameObservation(frame_id=" ", timestamp_seconds=0.0, sharpness=0.5)

    # {
    # 責務: [ test_offset_is_normalized_to_float_pair: 移動量が数値2要素のtupleへ正規化されることを確認する ]
    # 処理: [ 1: 整数の移動量を渡す, 2: float の tuple になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_offset_is_normalized_to_float_pair(self) -> None:
        frame = _frame("a", 0.0, offset_px=(1, 2))
        self.assertEqual(frame.offset_px, (1.0, 2.0))
        self.assertIsInstance(frame.offset_px[0], float)

    # {
    # 責務: [ test_quality_score_is_deterministic_and_bounded: 品質スコアが決定的で0〜1に収まることを確認する ]
    # 処理: [ 1: 良いフレームは高く、白飛び・黒潰れで下がることを確認する, 2: 同じ入力で同じ値になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_quality_score_is_deterministic_and_bounded(self) -> None:
        good = _frame("a", 0.0, sharpness=1.0)
        clipped = _frame("b", 0.0, sharpness=1.0, clipped_ratio=0.5)
        self.assertEqual(score_frame_quality(good), 1.0)
        self.assertLess(score_frame_quality(clipped), score_frame_quality(good))
        self.assertEqual(score_frame_quality(clipped), score_frame_quality(clipped))
        self.assertGreaterEqual(score_frame_quality(clipped), 0.0)


# {
# 責務: [ CaptureSetTest: CaptureSetの構造検証と取り込みを確認する ]
# フィールド: [ なし ]
# }
class CaptureSetTest(unittest.TestCase):
    # {
    # 責務: [ test_import_sorts_by_timestamp: 取り込み時に撮影時刻順へ並ぶことを確認する ]
    # 処理: [ 1: 逆順のフレームを取り込む, 2: 時刻の昇順になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_import_sorts_by_timestamp(self) -> None:
        frames = [_frame("c", 0.2), _frame("a", 0.0), _frame("b", 0.1)]
        capture = import_capture_set("cap", MODE_BURST, frames)
        self.assertEqual([f.frame_id for f in capture.frames], ["a", "b", "c"])

    # {
    # 責務: [ test_import_rejects_too_few_frames: モードの最低フレーム数に届かない取り込みを拒否することを確認する ]
    # 処理: [ 1: バーストに2枚だけ渡す, 2: ValueError を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_import_rejects_too_few_frames(self) -> None:
        with self.assertRaises(ValueError):
            import_capture_set("cap", MODE_BURST, [_frame("a", 0.0), _frame("b", 0.1)])

    # {
    # 責務: [ test_rejects_duplicate_ids_and_unsorted_times: 重複IDと時刻の逆転を直接構築時に拒否することを確認する ]
    # 処理: [ 1: 重複IDを拒否する, 2: 時刻の逆転を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_duplicate_ids_and_unsorted_times(self) -> None:
        with self.assertRaises(ValueError):
            CaptureSet("cap", MODE_BURST, (_frame("a", 0.0), _frame("a", 0.1), _frame("c", 0.2)))
        with self.assertRaises(ValueError):
            CaptureSet("cap", MODE_BURST, (_frame("a", 0.2), _frame("b", 0.1), _frame("c", 0.3)))

    # {
    # 責務: [ test_single_mode_requires_one_frame: 単一画像モードが1枚だけを持つことを確認する ]
    # 処理: [ 1: 単一画像を包んで1枚を確認する, 2: 単一画像モードに2枚を渡して拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_single_mode_requires_one_frame(self) -> None:
        single = build_single_image_set("cap", _frame("a", 0.0))
        self.assertEqual(single.mode, MODE_SINGLE)
        with self.assertRaises(ValueError):
            CaptureSet("cap", MODE_SINGLE, (_frame("a", 0.0), _frame("b", 0.1)))

    # {
    # 責務: [ test_local_only_is_default: 既定でlocal_onlyになることを確認する ]
    # 処理: [ 1: 既定値を確認する, 2: 非bool を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_local_only_is_default(self) -> None:
        capture = build_single_image_set("cap", _frame("a", 0.0))
        self.assertTrue(capture.local_only)
        with self.assertRaises(ValueError):
            CaptureSet("cap", MODE_SINGLE, (_frame("a", 0.0),), local_only="no")  # type: ignore[arg-type]


# {
# 責務: [ ExposureSummaryTest: 露出ブラケットによる白飛び・黒潰れの補完判定を確認する ]
# フィールド: [ なし ]
# }
class ExposureSummaryTest(unittest.TestCase):
    # {
    # 責務: [ test_bracket_covers_highlight_clipping: より暗い露出があれば白飛びを補えることを確認する ]
    # 処理: [ 1: 明るい白飛びフレームと暗い通常フレームを作る, 2: 白飛びが補えることと露出幅を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bracket_covers_highlight_clipping(self) -> None:
        bright = _frame("bright", 0.0, exposure=_exposure(3.0), clipped_ratio=0.3)
        dark = _frame("dark", 0.1, exposure=_exposure(0.0))
        capture = import_capture_set("cap", MODE_EXPOSURE_BRACKET, [bright, dark])
        summary = summarize_exposure(capture)
        self.assertEqual(summary.highlight_clipped_frame_ids, ("bright",))
        self.assertTrue(summary.highlight_covered)
        self.assertAlmostEqual(summary.ev_spread, 3.0)

    # {
    # 責務: [ test_burst_does_not_cover_clipping: 同露出のバーストでは白飛びを補えないことを確認する ]
    # 処理: [ 1: 白飛びのあるバーストを作る, 2: 補えないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_burst_does_not_cover_clipping(self) -> None:
        frames = [_frame("a", 0.0, clipped_ratio=0.3), _frame("b", 0.1), _frame("c", 0.2)]
        summary = summarize_exposure(import_capture_set("cap", MODE_BURST, frames))
        self.assertFalse(summary.highlight_covered)
        self.assertIsNone(summary.ev_spread)

    # {
    # 責務: [ test_dark_region_needs_brighter_frame: 黒潰れは、より明るい露出の観測で補えることを確認する ]
    # 処理: [ 1: 黒潰れの暗いフレームと明るいフレームを作る, 2: 補えることを確認する, 3: 明るい側が無ければ補えないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_dark_region_needs_brighter_frame(self) -> None:
        dark = _frame("dark", 0.0, exposure=_exposure(0.0), dark_ratio=0.8)
        bright = _frame("bright", 0.1, exposure=_exposure(2.0))
        covered = summarize_exposure(
            import_capture_set("cap", MODE_EXPOSURE_BRACKET, [dark, bright])
        )
        self.assertTrue(covered.shadow_covered)
        alone = summarize_exposure(
            import_capture_set(
                "cap", MODE_EXPOSURE_BRACKET, [dark, _frame("x", 0.1, exposure=_exposure(0.0))]
            )
        )
        self.assertFalse(alone.shadow_covered)


# {
# 責務: [ AssessCaptureTest: 撮影条件の判定（枚数・ぶれ・露出・視点差・偏光角度・メタデータ）を確認する ]
# フィールド: [ なし ]
# }
class AssessCaptureTest(unittest.TestCase):
    # {
    # 責務: [ test_good_burst_is_ready: 十分な視点差のあるバーストが準備完了になることを確認する ]
    # 処理: [ 1: 移動量の違う良いバーストを作る, 2: 判定が準備完了で使えるフレームが全てであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_good_burst_is_ready(self) -> None:
        frames = [_frame(f"f{i}", i * 0.1) for i in range(3)]
        result = assess_capture(import_capture_set("cap", MODE_BURST, frames))
        self.assertTrue(result.is_ready)
        self.assertEqual(result.usable_frame_ids, ("f0", "f1", "f2"))
        self.assertEqual(describe_issues(result), ())

    # {
    # 責務: [ test_blur_and_too_few_usable_frames: ぶれたフレームが除外され、枚数不足として報告されることを確認する ]
    # 処理: [ 1: ぶれたフレームを含むバーストを作る, 2: ぶれと枚数不足の判定を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_blur_and_too_few_usable_frames(self) -> None:
        frames = [
            _frame("a", 0.0, sharpness=0.05),
            _frame("b", 0.1),
            _frame("c", 0.2, sharpness=0.1),
        ]
        result = assess_capture(import_capture_set("cap", MODE_BURST, frames))
        self.assertIn(ISSUE_BLUR, result.issues)
        self.assertIn(ISSUE_TOO_FEW_FRAMES, result.issues)
        self.assertEqual(result.usable_frame_ids, ("b",))

    # {
    # 責務: [ test_burst_viewpoint_spread_required: 視点差が足りないバーストを報告することを確認する ]
    # 処理: [ 1: 移動量が同じバーストを作る, 2: 視点差不足の判定を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_burst_viewpoint_spread_required(self) -> None:
        frames = [_frame(f"f{i}", i * 0.1, offset_px=(0.0, 0.0)) for i in range(3)]
        result = assess_capture(import_capture_set("cap", MODE_BURST, frames))
        self.assertIn(ISSUE_VIEWPOINT_DIFFERENCE_INSUFFICIENT, result.issues)

    # {
    # 責務: [ test_bracket_clipping_resolved_or_reported: 露出ブラケットの白飛びが補えない時だけ報告することを確認する ]
    # 処理: [ 1: 補える組を判定して問題が無いことを確認する, 2: 補えない組で白飛び報告を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bracket_clipping_resolved_or_reported(self) -> None:
        ok = import_capture_set(
            "ok",
            MODE_EXPOSURE_BRACKET,
            [
                _frame("b", 0.0, exposure=_exposure(3.0), clipped_ratio=0.3),
                _frame("d", 0.1, exposure=_exposure(0.0)),
            ],
        )
        self.assertNotIn(ISSUE_EXPOSURE_CLIPPING, assess_capture(ok).issues)
        ng = import_capture_set(
            "ng",
            MODE_EXPOSURE_BRACKET,
            [
                _frame("b", 0.0, exposure=_exposure(3.0), clipped_ratio=0.3),
                _frame("e", 0.1, exposure=_exposure(3.5)),
            ],
        )
        self.assertIn(ISSUE_EXPOSURE_CLIPPING, assess_capture(ng).issues)

    # {
    # 責務: [ test_bracket_requires_exposure_metadata: 露出ブラケットで露出記録が欠けると報告することを確認する ]
    # 処理: [ 1: 露出記録の無いフレームを含むブラケットを作る, 2: 欠落の報告を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bracket_requires_exposure_metadata(self) -> None:
        capture = import_capture_set(
            "cap",
            MODE_EXPOSURE_BRACKET,
            [_frame("a", 0.0, exposure=_exposure(0.0)), _frame("b", 0.1)],
        )
        self.assertIn(ISSUE_MISSING_EXPOSURE_METADATA, assess_capture(capture).issues)

    # {
    # 責務: [ test_dark_region_reported_without_brighter_frame: 黒潰れを補う明るい観測が無い時に報告することを確認する ]
    # 処理: [ 1: 黒潰れのあるバーストを作る, 2: 黒潰れの報告を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_dark_region_reported_without_brighter_frame(self) -> None:
        frames = [
            _frame("a", 0.0, dark_ratio=0.9),
            _frame("b", 0.1, offset_px=(5.0, 0.0)),
            _frame("c", 0.2, offset_px=(9.0, 0.0)),
        ]
        result = assess_capture(import_capture_set("cap", MODE_BURST, frames))
        self.assertIn(ISSUE_DARK_REGION, result.issues)

    # {
    # 責務: [ test_polarization_needs_three_angles: 偏光入力が3種類の角度を要することを確認する ]
    # 処理: [ 1: 2種類の角度だけの偏光セットを作る, 2: 不足の報告を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_polarization_needs_three_angles(self) -> None:
        frames = [
            _frame("a", 0.0, polarization_angle_deg=0.0),
            _frame("b", 0.1, polarization_angle_deg=45.0),
        ]
        capture = CaptureSet("cap", MODE_POLARIZATION, tuple(frames))
        self.assertIn(ISSUE_POLARIZATION_ANGLES_INSUFFICIENT, assess_capture(capture).issues)

    # {
    # 責務: [ test_quality_scores_cover_all_frames: 全フレームの品質スコアが同じ順序で返ることを確認する ]
    # 処理: [ 1: バーストを判定する, 2: フレームIDの順と件数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_quality_scores_cover_all_frames(self) -> None:
        frames = [_frame(f"f{i}", i * 0.1, offset_px=(i * 5.0, 0.0)) for i in range(3)]
        result = assess_capture(import_capture_set("cap", MODE_BURST, frames))
        self.assertEqual([fid for fid, _ in result.quality_scores], ["f0", "f1", "f2"])


# {
# 責務: [ GeneratorRouteTest: 生成経路の退避順序と、由来ごとの入力の分離を確認する ]
# フィールド: [ なし ]
# }
class GeneratorRouteTest(unittest.TestCase):
    # {
    # 責務: [ test_fallback_chain: 偏光→バースト→単一画像、RAW→RGB の退避順を確認する ]
    # 処理: [ 1: 全て使える場合を確認する, 2: 偏光が無ければバーストへ退避することを確認する, 3: バーストも無ければ単一画像、RAWも無ければRGBへ退避することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fallback_chain(self) -> None:
        full = choose_generator_route(CaptureAvailability(True, True, True))
        self.assertEqual(
            (full.generator, full.source_kind, full.fallbacks),
            (GENERATOR_POLARIZATION, SOURCE_RAW, ()),
        )
        no_pol = choose_generator_route(CaptureAvailability(False, True, True))
        self.assertEqual(no_pol.generator, GENERATOR_BURST)
        self.assertEqual(no_pol.fallbacks, ("polarization_unavailable",))
        single = choose_generator_route(CaptureAvailability(False, False, False))
        self.assertEqual(single.generator, GENERATOR_SINGLE_IMAGE)
        self.assertEqual(single.source_kind, SOURCE_RGB)
        self.assertEqual(
            single.fallbacks,
            ("polarization_unavailable", "burst_unavailable", "raw_unavailable"),
        )

    # {
    # 責務: [ test_burst_set_is_regular_touka_input: バーストが通常入力として時刻順のフレームIDを返すことを確認する ]
    # 処理: [ 1: 2種類の由来を含むバーストを作る, 2: 経路を選び入力を組み立てる, 3: RGBフレームだけが時刻順で渡ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_burst_set_is_regular_touka_input(self) -> None:
        frames = [
            _frame("r1", 0.0, source_kind=SOURCE_RAW),
            _frame("c1", 0.1),
            _frame("c2", 0.2, offset_px=(9.0, 0.0)),
        ]
        capture = import_capture_set("cap", MODE_BURST, frames)
        route = choose_generator_route(derive_availability(capture))
        inputs = build_generator_inputs(capture, route)
        self.assertEqual(inputs.generator, GENERATOR_BURST)
        self.assertEqual(inputs.source_kind, SOURCE_RAW)
        self.assertEqual(inputs.frame_ids, ("r1",))
        rgb_route = dataclasses.replace(route, source_kind=SOURCE_RGB)
        self.assertEqual(build_generator_inputs(capture, rgb_route).frame_ids, ("c1", "c2"))

    # {
    # 責務: [ test_polarization_inputs_sorted_by_angle: 偏光入力が角度順で専用経路へ渡ることを確認する ]
    # 処理: [ 1: 角度の順がバラバラな偏光セットを作る, 2: 偏光経路の入力を組み立てる, 3: 角度順のIDと角度を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_polarization_inputs_sorted_by_angle(self) -> None:
        frames = [
            _frame("p90", 0.0, polarization_angle_deg=90.0),
            _frame("p0", 0.1, polarization_angle_deg=0.0),
            _frame("p45", 0.2, polarization_angle_deg=45.0),
        ]
        capture = CaptureSet("cap", MODE_POLARIZATION, tuple(frames))
        route = choose_generator_route(derive_availability(capture))
        self.assertEqual(route.generator, GENERATOR_POLARIZATION)
        inputs = build_generator_inputs(capture, route)
        self.assertEqual(inputs.frame_ids, ("p0", "p45", "p90"))
        self.assertEqual(inputs.polarization_angles_deg, (0.0, 45.0, 90.0))

    # {
    # 責務: [ test_single_image_fallback_uses_first_frame: 単一画像経路が先頭の1枚だけを使うことを確認する ]
    # 処理: [ 1: 2枚のバーストを作る, 2: 単一画像経路で入力を組み立てる, 3: 先頭の1枚だけになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_single_image_fallback_uses_first_frame(self) -> None:
        capture = CaptureSet("cap", MODE_BURST, (_frame("a", 0.0), _frame("b", 0.1)))
        route = choose_generator_route(CaptureAvailability(False, False, False))
        self.assertEqual(build_generator_inputs(capture, route).frame_ids, ("a",))

    # {
    # 責務: [ test_missing_source_is_rejected: 選んだ由来のフレームが無い時に拒否することを確認する ]
    # 処理: [ 1: RGBだけのセットにRAW経路を渡す, 2: ValueError を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_source_is_rejected(self) -> None:
        capture = CaptureSet(
            "cap", MODE_BURST, (_frame("a", 0.0), _frame("b", 0.1), _frame("c", 0.2))
        )
        route = choose_generator_route(CaptureAvailability(False, True, True))
        with self.assertRaises(ValueError):
            build_generator_inputs(capture, dataclasses.replace(route, source_kind=SOURCE_RAW))


# {
# 責務: [ PrivacyTest: local_only のCaptureSetが外部へ送られないことを確認する ]
# フィールド: [ なし ]
# }
class PrivacyTest(unittest.TestCase):
    # {
    # 責務: [ test_local_only_blocks_remote_transfer: 既定のlocal_onlyは外部送信を拒否し、許可時だけ通すことを確認する ]
    # 処理: [ 1: 既定のセットで外部送信を要求して拒否を確認する, 2: 外部送信が要求されない時は通すことを確認する, 3: local_onlyをFalseにした時は通すことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_local_only_blocks_remote_transfer(self) -> None:
        local = build_single_image_set("cap", _frame("a", 0.0))
        with self.assertRaises(PermissionError):
            ensure_remote_transfer_allowed(local, remote_requested=True)
        ensure_remote_transfer_allowed(local, remote_requested=False)
        shared = CaptureSet("cap", MODE_SINGLE, (_frame("a", 0.0),), local_only=False)
        ensure_remote_transfer_allowed(shared, remote_requested=True)


if __name__ == "__main__":
    unittest.main()
