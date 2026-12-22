from __future__ import annotations

import dataclasses
import unittest

from comfyui_support_tools.shared.expression_retouch.backend_routing import (
    ExpressionRetouchBackend,
    requirements_for,
    select_backend,
    validate_registry,
)
from comfyui_support_tools.shared.expression_retouch.candidate_ranking import (
    CANDIDATE_CONSERVATIVE,
    CandidateScores,
    CandidateSpec,
    plan_candidates,
    rank_candidates,
)
from comfyui_support_tools.shared.expression_retouch.edit_request import (
    REGION_CHEEKS,
    REGION_EYEBROWS,
    REGION_FULL_FACE,
    REGION_LEFT_EYE,
    REGION_MOUTH,
    REGION_RIGHT_EYE,
    REGION_TEAR,
    ExpressionEditRequest,
    build_edit_plan,
    derive_minimal_regions,
    resolve_selection,
    restrict_parameters,
)
from comfyui_support_tools.shared.expression_retouch.expression_presets import (
    PARAMETER_SPECS,
    PRESET_NAMES,
    ExpressionParameters,
    ExpressionTarget,
    changed_parameters,
    get_preset,
    interpolate_from_neutral,
    parse_expression_prompt,
)

SHA = "a" * 64


# {
#   責務: [_backend: テスト用の既定値で ExpressionRetouchBackend を作る]
#   処理: [
#     1: 既定の能力宣言に上書き値を適用する
#     2: ExpressionRetouchBackend を生成する
#   ]
#   引数: [name: backend の名前, overrides: 既定値を上書きする項目]
#   戻り値: [ExpressionRetouchBackend]
# }
def _backend(name: str, **overrides: object) -> ExpressionRetouchBackend:
    base: dict[str, object] = {
        "name": name,
        "supports_anime": True,
        "supports_photo": True,
        "local_mask": True,
        "identity_reference": True,
        "instruction_edit": False,
        "max_resolution": 1024,
        "recommended_vram_gb": 8.0,
    }
    base.update(overrides)
    return ExpressionRetouchBackend(**base)  # type: ignore[arg-type]


# {
#   責務: [ExpressionPresetTests: 表情パラメータ・プリセット・強度・自然文変換の純粋ロジックを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ExpressionPresetTests(unittest.TestCase):
    # {
    #   責務: [test_every_preset_resolves_and_is_valid: 全プリセットが検証を通り取得できることを確認する]
    #   処理: [
    #     1: 全プリセット名で get_preset を呼ぶ
    #     2: ExpressionParameters として取得できることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_every_preset_resolves_and_is_valid(self) -> None:
        for name in PRESET_NAMES:
            self.assertIsInstance(get_preset(name), ExpressionParameters)

    # {
    #   責務: [test_parameter_specs_match_fields: 範囲表とフィールド名が一致することを確認する]
    #   処理: [
    #     1: dataclass のフィールド名と PARAMETER_SPECS のキーを比べる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_parameter_specs_match_fields(self) -> None:
        field_names = {field.name for field in dataclasses.fields(ExpressionParameters)}
        self.assertEqual(field_names, set(PARAMETER_SPECS))

    # {
    #   責務: [test_out_of_range_and_bad_types_are_rejected: 範囲外・bool・非有限値を拒否することを確認する]
    #   処理: [
    #     1: 範囲外の値、bool、NaN を与えて ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_and_bad_types_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ExpressionParameters(mouth_open=1.5)
        with self.assertRaises(ValueError):
            ExpressionParameters(eye_openness_left=True)
        with self.assertRaises(ValueError):
            ExpressionParameters(smile_strength=float("nan"))
        with self.assertRaises(ValueError):
            ExpressionParameters(gaze_x=-1.01)

    # {
    #   責務: [test_intensity_zero_is_neutral_and_one_is_preset: 強度 0 は中立、1 はプリセットそのものになることを確認する]
    #   処理: [
    #     1: smile を強度 0 と 1 で補間する
    #     2: 強度 0 が中立、強度 1 がプリセットと一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_intensity_zero_is_neutral_and_one_is_preset(self) -> None:
        preset = get_preset("smile")
        self.assertEqual(interpolate_from_neutral(preset, 0.0), ExpressionParameters())
        self.assertEqual(interpolate_from_neutral(preset, 1.0), preset)

    # {
    #   責務: [test_intensity_is_linear_from_neutral: 強度 0.5 が中立とプリセットの中間になることを確認する]
    #   処理: [
    #     1: sad を強度 0.5 で補間する
    #     2: smile_strength が -0.25、eye_openness_left が 0.85 になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_intensity_is_linear_from_neutral(self) -> None:
        half = interpolate_from_neutral(get_preset("sad"), 0.5)
        self.assertAlmostEqual(half.smile_strength, -0.25)
        self.assertAlmostEqual(half.eye_openness_left, 0.85)

    # {
    #   責務: [test_invalid_intensity_is_rejected: 範囲外の強度を拒否することを確認する]
    #   処理: [
    #     1: 強度 1.2 と -0.1 で ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_intensity_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            interpolate_from_neutral(get_preset("smile"), 1.2)
        with self.assertRaises(ValueError):
            ExpressionTarget(preset="smile", intensity=-0.1)

    # {
    #   責務: [test_changed_parameters_of_neutral_is_empty: 中立は変化項目を持たず、ウインクは目の項目を含むことを確認する]
    #   処理: [
    #     1: 中立の変化項目が空であることを確認する
    #     2: wink_left の変化項目に左目の開きが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_changed_parameters_of_neutral_is_empty(self) -> None:
        self.assertEqual(changed_parameters(get_preset("neutral")), ())
        self.assertIn("eye_openness_left", changed_parameters(get_preset("wink_left")))

    # {
    #   責務: [test_target_rejects_unknown_preset_and_long_text: 未知のプリセットと長すぎる元文を拒否することを確認する]
    #   処理: [
    #     1: 未知のプリセット名で ValueError を確認する
    #     2: 201 文字の元文で ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_target_rejects_unknown_preset_and_long_text(self) -> None:
        with self.assertRaises(ValueError):
            ExpressionTarget(preset="furious_dance")
        with self.assertRaises(ValueError):
            ExpressionTarget(preset="smile", raw_text="a" * 201)


# {
#   責務: [PromptParsingTests: 英語の自然文が表情プリセットと強度へ正しく変換されることを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PromptParsingTests(unittest.TestCase):
    # {
    #   責務: [test_issue_examples_map_to_presets: Issue の例文が想定のプリセットになることを確認する]
    #   処理: [
    #     1: 4つの例文を変換する
    #     2: それぞれの preset が想定どおりか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_issue_examples_map_to_presets(self) -> None:
        cases = {
            "slight smile": "slight_smile",
            "angry but cute": "angry",
            "sad expression with teary eyes": "sad",
            "wink with an open-mouth smile": "wink_right",
        }
        for text, preset in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_expression_prompt(text).preset, preset)

    # {
    #   責務: [test_wink_side_and_default: ウインクの左右指定と既定値を確認する]
    #   処理: [
    #     1: wink left、left wink、right wink、側なしの wink を変換する
    #     2: 期待するプリセットになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_wink_side_and_default(self) -> None:
        self.assertEqual(parse_expression_prompt("wink left").preset, "wink_left")
        self.assertEqual(parse_expression_prompt("left wink").preset, "wink_left")
        self.assertEqual(parse_expression_prompt("Wink-Right").preset, "wink_right")
        self.assertEqual(parse_expression_prompt("wink").preset, "wink_right")

    # {
    #   責務: [test_slight_modifier_halves_intensity: slight の修飾で強度が 0.5 になることを確認する]
    #   処理: [
    #     1: slight を含まない文と含む文の強度を比べる
    #     2: smile に slight を付けると 0.5 になり、slight smile 自体は 1.0 のままであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_slight_modifier_halves_intensity(self) -> None:
        self.assertEqual(parse_expression_prompt("smile").intensity, 1.0)
        self.assertEqual(parse_expression_prompt("a slight smile").intensity, 1.0)
        self.assertEqual(parse_expression_prompt("slight smile").preset, "slight_smile")
        self.assertEqual(parse_expression_prompt("slight laugh").intensity, 0.5)

    # {
    #   責務: [test_prompt_keeps_raw_text: 自然文の元文が保持されることを確認する]
    #   処理: [
    #     1: 前後に空白のある文を変換する
    #     2: raw_text が前後の空白を除いた文になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_prompt_keeps_raw_text(self) -> None:
        target = parse_expression_prompt("  sleepy  ")
        self.assertEqual(target.raw_text, "sleepy")

    # {
    #   責務: [test_unparseable_prompts_raise: 判定できない・空・非文字列・長すぎる入力を拒否することを確認する]
    #   処理: [
    #     1: 空文字、キーワードなし、非文字列、上限超えの入力で ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unparseable_prompts_raise(self) -> None:
        for text in ["", "   ", "a red car", "x" * 201]:
            with self.subTest(text=text[:10]):
                with self.assertRaises(ValueError):
                    parse_expression_prompt(text)
        with self.assertRaises(ValueError):
            parse_expression_prompt(None)  # type: ignore[arg-type]


# {
#   責務: [EditPlanTests: 選択領域・必要領域・パラメータ制限・編集計画を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class EditPlanTests(unittest.TestCase):
    # {
    #   責務: [test_selection_groups_resolve: UI の選択グループが編集領域へ正しく展開されることを確認する]
    #   処理: [
    #     1: eyes と mouth を含む選択を展開する
    #     2: 両目と口が含まれ、未指定が空集合になることを確認する
    #     3: 未知のグループで ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_selection_groups_resolve(self) -> None:
        regions = resolve_selection(["eyes", "mouth"])
        self.assertEqual(regions, {REGION_LEFT_EYE, REGION_RIGHT_EYE, REGION_MOUTH})
        self.assertEqual(resolve_selection([]), frozenset())
        with self.assertRaises(ValueError):
            resolve_selection(["hair"])

    # {
    #   責務: [test_minimal_regions_follow_changed_parameters: 変化した項目から必要最小限の領域を導くことを確認する]
    #   処理: [
    #     1: smile の必要領域が口だけになることを確認する
    #     2: crying の必要領域に頬と涙が含まれることを確認する
    #     3: neutral は必要領域が空になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_minimal_regions_follow_changed_parameters(self) -> None:
        self.assertEqual(derive_minimal_regions(get_preset("slight_smile")), {REGION_MOUTH})
        crying = derive_minimal_regions(get_preset("crying"))
        self.assertIn(REGION_CHEEKS, crying)
        self.assertIn(REGION_TEAR, crying)
        self.assertEqual(derive_minimal_regions(get_preset("neutral")), frozenset())

    # {
    #   責務: [test_restrict_drops_parameters_outside_selection: 選択外のパラメータを中立へ戻し、その名前を返すことを確認する]
    #   処理: [
    #     1: smile を両目だけに制限する
    #     2: 口の項目が中立へ戻り、戻した項目名に含まれることを確認する
    #     3: 顔全体の指定では制限されないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_restrict_drops_parameters_outside_selection(self) -> None:
        smile = get_preset("smile")
        restricted, dropped = restrict_parameters(
            smile, frozenset({REGION_LEFT_EYE, REGION_RIGHT_EYE})
        )
        self.assertEqual(restricted.smile_strength, 0.0)
        self.assertEqual(restricted.mouth_open, 0.0)
        self.assertIn("smile_strength", dropped)
        self.assertEqual(restricted.eye_openness_left, smile.eye_openness_left)
        same, none_dropped = restrict_parameters(smile, frozenset({REGION_FULL_FACE}))
        self.assertEqual(same, smile)
        self.assertEqual(none_dropped, ())

    # {
    #   責務: [test_gaze_requires_both_eyes: 視線の項目は両目が許可されたときだけ残ることを確認する]
    #   処理: [
    #     1: 左目だけ許可した場合に視線が中立へ戻ることを確認する
    #     2: 両目を許可した場合に視線が残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_gaze_requires_both_eyes(self) -> None:
        embarrassed = get_preset("embarrassed")
        left_only, dropped = restrict_parameters(embarrassed, frozenset({REGION_LEFT_EYE}))
        self.assertEqual(left_only.gaze_x, 0.0)
        self.assertIn("gaze_x", dropped)
        both, _ = restrict_parameters(embarrassed, frozenset({REGION_LEFT_EYE, REGION_RIGHT_EYE}))
        self.assertEqual(both.gaze_x, -0.4)

    # {
    #   責務: [test_build_plan_auto_and_mouth_only: 自動と口だけの編集計画が期待どおりになることを確認する]
    #   処理: [
    #     1: 自動の angry 計画で眉と口が編集領域になることを確認する
    #     2: 口だけの angry 計画で眉の項目が落ち、口だけが残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_plan_auto_and_mouth_only(self) -> None:
        auto = build_edit_plan(_request(ExpressionTarget(preset="angry")))
        self.assertIn(REGION_EYEBROWS, auto.edit_regions)
        self.assertEqual(auto.dropped_parameters, ())
        mouth_only = build_edit_plan(
            _request(ExpressionTarget(preset="angry"), region_selection=("mouth",))
        )
        self.assertEqual(mouth_only.edit_regions, (REGION_MOUTH,))
        self.assertIn("eyebrow_inward", mouth_only.dropped_parameters)
        self.assertFalse(mouth_only.is_noop)

    # {
    #   責務: [test_build_plan_noop_when_selection_excludes_change: 選択外だけに変化がある場合は編集なしになることを確認する]
    #   処理: [
    #     1: 口の表情を両目だけに制限する
    #     2: 編集領域が空で is_noop が True になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_plan_noop_when_selection_excludes_change(self) -> None:
        plan = build_edit_plan(
            _request(ExpressionTarget(preset="slight_smile"), region_selection=("eyes",))
        )
        self.assertTrue(plan.is_noop)
        self.assertEqual(plan.edit_regions, ())

    # {
    #   責務: [test_wink_auto_region_is_single_eye: ウインクの自動編集領域が片目だけになることを確認する]
    #   処理: [
    #     1: wink_left の編集計画を自動で作る
    #     2: 編集領域に左目のみが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_wink_auto_region_is_single_eye(self) -> None:
        plan = build_edit_plan(_request(ExpressionTarget(preset="wink_left")))
        self.assertIn(REGION_LEFT_EYE, plan.edit_regions)
        self.assertNotIn(REGION_RIGHT_EYE, plan.edit_regions)


# {
#   責務: [_request: テスト用の既定値で ExpressionEditRequest を作る]
#   処理: [
#     1: 既定の SHA-256 と引数で ExpressionEditRequest を生成する
#   ]
#   引数: [
#     target: 表情の目標
#     region_selection: 選択グループ名の列
#   ]
#   戻り値: [ExpressionEditRequest]
# }
def _request(
    target: ExpressionTarget, region_selection: tuple[str, ...] = ()
) -> ExpressionEditRequest:
    return ExpressionEditRequest(
        source_sha256=SHA, target=target, region_selection=region_selection
    )


# {
#   責務: [EditRequestValidationTests: 編集要求の入力検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class EditRequestValidationTests(unittest.TestCase):
    # {
    #   責務: [test_invalid_request_fields_are_rejected: 不正な入力値を持つ要求が拒否されることを確認する]
    #   処理: [
    #     1: 大文字の SHA、未知の方式、候補数 0 と 4、負の seed、不正なグループを与える
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_request_fields_are_rejected(self) -> None:
        target = ExpressionTarget(preset="smile")
        bad_kwargs: list[dict[str, object]] = [
            {"source_sha256": "A" * 64},
            {"style_mode": "oil"},
            {"candidate_count": 0},
            {"candidate_count": 4},
            {"candidate_count": True},
            {"seed": -1},
            {"seed": 2**32},
            {"region_selection": ("hair",)},
            {"identity_strength": 1.5},
        ]
        for overrides in bad_kwargs:
            with self.subTest(overrides=overrides):
                kwargs: dict[str, object] = {"source_sha256": SHA, "target": target}
                kwargs.update(overrides)
                with self.assertRaises(ValueError):
                    ExpressionEditRequest(**kwargs)  # type: ignore[arg-type]

    # {
    #   責務: [test_target_must_be_expression_target: 目標が ExpressionTarget でない場合に拒否されることを確認する]
    #   処理: [
    #     1: 文字列を target として与え、ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_target_must_be_expression_target(self) -> None:
        with self.assertRaises(ValueError):
            ExpressionEditRequest(source_sha256=SHA, target="smile")  # type: ignore[arg-type]


# {
#   責務: [BackendRoutingTests: backend の能力宣言と能力条件による選択を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class BackendRoutingTests(unittest.TestCase):
    # {
    #   責務: [test_select_first_capable_in_registry_order: 能力を満たす最初の backend が登録順に選ばれることを確認する]
    #   処理: [
    #     1: anime 非対応の backend を先頭、対応する backend を後に登録する
    #     2: anime 条件で後者が選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_first_capable_in_registry_order(self) -> None:
        photo_only = _backend("photo_only", supports_anime=False)
        anime_ok = _backend("anime_ok")
        requirements = requirements_for("anime", 0.8, 768)
        self.assertEqual(select_backend([photo_only, anime_ok], requirements).name, "anime_ok")

    # {
    #   責務: [test_reference_and_resolution_are_required: 参照画像と最大解像度の条件を確認する]
    #   処理: [
    #     1: 同一性強度 0.8 では参照画像必須、0.2 では不要になることを確認する
    #     2: 解像度不足の backend は選ばれず、条件を満たす backend が無ければ ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_reference_and_resolution_are_required(self) -> None:
        self.assertTrue(requirements_for("photo", 0.8, 512).needs_identity_reference)
        self.assertFalse(requirements_for("photo", 0.2, 512).needs_identity_reference)
        no_reference = _backend("no_ref", identity_reference=False)
        small = _backend("small", max_resolution=512)
        with self.assertRaises(ValueError):
            select_backend([no_reference], requirements_for("photo", 0.8, 512))
        with self.assertRaises(ValueError):
            select_backend([small], requirements_for("photo", 0.1, 1024))
        self.assertEqual(
            select_backend([no_reference], requirements_for("photo", 0.1, 512)).name, "no_ref"
        )

    # {
    #   責務: [test_duplicate_names_and_bad_values_are_rejected: 重複名と不正な宣言値を拒否することを確認する]
    #   処理: [
    #     1: 同名の backend 登録で ValueError を確認する
    #     2: 負の VRAM、解像度 32、空の名前で ValueError を確認する
    #     3: 編集方式とサイズの不正な条件で ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_names_and_bad_values_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_registry([_backend("same"), _backend("same")])
        with self.assertRaises(ValueError):
            _backend("vram", recommended_vram_gb=-1.0)
        with self.assertRaises(ValueError):
            _backend("tiny", max_resolution=32)
        with self.assertRaises(ValueError):
            _backend("")
        with self.assertRaises(ValueError):
            requirements_for("oil", 0.5, 512)
        with self.assertRaises(ValueError):
            requirements_for("anime", 0.5, 0)


# {
#   責務: [CandidateRankingTests: 候補の強さ計画・最終スコア・足切り・Top-N 選択を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class CandidateRankingTests(unittest.TestCase):
    # {
    #   責務: [test_plan_counts_and_intensity_cap: 候補数ごとの段と強度の上限を確認する]
    #   処理: [
    #     1: 候補数 1、2、3 の段の名前を確認する
    #     2: 強度 0.9 の候補で強度が 1.0 を超えないことを確認する
    #     3: 候補数 0 で ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_counts_and_intensity_cap(self) -> None:
        self.assertEqual([plan.label for plan in plan_candidates(0.5, 1)], ["standard"])
        self.assertEqual(
            [plan.label for plan in plan_candidates(0.5, 2)], ["conservative", "standard"]
        )
        three = plan_candidates(0.9, 3)
        self.assertEqual([plan.label for plan in three], ["conservative", "standard", "stronger"])
        self.assertTrue(all(plan.intensity <= 1.0 for plan in three))
        self.assertAlmostEqual(plan_candidates(0.5, 1)[0].intensity, 0.4)
        with self.assertRaises(ValueError):
            plan_candidates(0.5, 0)

    # {
    #   責務: [test_final_score_formula: 最終スコアが定義どおりに計算されることを確認する]
    #   処理: [
    #     1: 全項目の値を決めた候補を作る
    #     2: 正の項の和から負の項を引いた値と final_score が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_final_score_formula(self) -> None:
        scores = CandidateScores("a", 0.9, 0.8, 0.7, 0.6, 0.2, 0.1)
        self.assertAlmostEqual(scores.final_score, 0.9 + 0.8 + 0.7 + 0.6 - 0.2 - 0.1)

    # {
    #   責務: [test_identity_drift_and_background_change_are_hard_rejected: 同一性低下と非対象変化の超過が足切りされることを確認する]
    #   処理: [
    #     1: 同一性が下限未満の候補と非対象変化が上限超えの候補を与える
    #     2: それぞれの理由が付いて rejected に入り、top に入らないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_identity_drift_and_background_change_are_hard_rejected(self) -> None:
        drift = CandidateScores("drift", 1.0, 0.3, 1.0, 1.0, 0.0, 0.0)
        background = CandidateScores("background", 1.0, 1.0, 1.0, 1.0, 0.5, 0.0)
        good = CandidateScores("good", 0.5, 0.9, 0.9, 0.9, 0.1, 0.0)
        result = rank_candidates([drift, background, good], top_n=3)
        self.assertEqual([item.label for item in result.top], ["good"])
        reasons = {item.label: item.reject_reasons for item in result.rejected}
        self.assertEqual(reasons["drift"], ("identity_drift",))
        self.assertEqual(reasons["background"], ("non_target_change",))

    # {
    #   責務: [test_top_n_orders_by_score_then_label: 最終スコア順に上位 N 件を選び、同点はラベル順になることを確認する]
    #   処理: [
    #     1: スコアが異なる候補と同点の候補を含めて順位付けする
    #     2: top_n=3 で上位 3 件が高得点順、同点がラベル順になることを確認する
    #     3: 順位が 1 始まりで付くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_top_n_orders_by_score_then_label(self) -> None:
        high = CandidateScores("high", 0.9, 0.9, 0.9, 0.9, 0.0, 0.0)
        tie_b = CandidateScores("b_tie", 0.5, 0.5, 0.5, 0.5, 0.0, 0.0)
        tie_a = CandidateScores("a_tie", 0.5, 0.5, 0.5, 0.5, 0.0, 0.0)
        low = CandidateScores("low", 0.1, 0.9, 0.9, 0.9, 0.0, 0.0)
        result = rank_candidates([tie_b, low, high, tie_a], top_n=3)
        self.assertEqual([item.label for item in result.top], ["high", "low", "a_tie"])
        self.assertEqual([item.rank for item in result.top], [1, 2, 3])
        self.assertEqual(result.rejected, ())

    # {
    #   責務: [test_invalid_ranking_inputs_are_rejected: 不正な top_n と重複ラベルを拒否することを確認する]
    #   処理: [
    #     1: top_n が 0 と 4 の場合に ValueError を確認する
    #     2: 同じラベルの候補を含む場合に ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_ranking_inputs_are_rejected(self) -> None:
        one = CandidateScores("x", 0.5, 0.5, 0.5, 0.5, 0.0, 0.0)
        with self.assertRaises(ValueError):
            rank_candidates([one], top_n=0)
        with self.assertRaises(ValueError):
            rank_candidates([one], top_n=4)
        with self.assertRaises(ValueError):
            rank_candidates([one, one], top_n=1)

    # {
    #   責務: [test_candidate_spec_validation: 候補条件の不正な値を拒否することを確認する]
    #   処理: [
    #     1: 強度係数 0 と負の mask_grow_px で ValueError を確認する
    #     2: 既定の保守的な候補が検証を通ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_candidate_spec_validation(self) -> None:
        with self.assertRaises(ValueError):
            CandidateSpec("zero", 0.0, 0.3, 0, 1.0)
        with self.assertRaises(ValueError):
            CandidateSpec("grow", 0.5, 0.3, -1, 1.0)
        self.assertEqual(CANDIDATE_CONSERVATIVE.label, "conservative")


if __name__ == "__main__":
    unittest.main()
