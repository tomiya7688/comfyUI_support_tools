"""Tests for the Prompt Stability Guard pure core (risk analysis and adjustment proposals)."""

import unittest

from src.comfyui_support_tools.shared.prompt_stability_guard import (
    MAX_SAFE_WEIGHT,
    MAX_TAG_COUNT,
    SuggestedAdjustment,
    analyze_prompt_risk,
    build_adjusted_prompt,
    parse_prompt,
)


# {
# 責務: [ _rules: 検出項目のルール識別子を順に取り出す ]
# 処理: [ 1: 各項目のrule_idを取り出す, 2: 出現順の一覧にする ]
# 引数: [ report: 解析結果のPromptRiskReport ]
# 戻り値: [ list[str]: ルール識別子の一覧 ]
# }
def _rules(report) -> list[str]:
    return [finding.rule_id for finding in report.findings]


# {
# 責務: [ ParsePromptTest: parse_promptのタグ分解・重み・正規化を検証する ]
# フィールド: [ なし ]
# }
class ParsePromptTest(unittest.TestCase):
    # {
    # 責務: [ test_splits_top_level_commas_and_keeps_raw_text: 括弧の外のカンマで分割し元の文字列を保つことを検証する ]
    # 処理: [ 1: 3タグのプロンプトを解析する, 2: 元の文字列と正規化結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_splits_top_level_commas_and_keeps_raw_text(self):
        tokens = parse_prompt("1girl, (smile:1.2), [blue_hair]")
        self.assertEqual([t.raw for t in tokens], ["1girl", "(smile:1.2)", "[blue_hair]"])
        self.assertEqual([t.text for t in tokens], ["1girl", "smile", "blue hair"])

    # {
    # 責務: [ test_explicit_weight_overrides_bracket_depth: 明示的な重みが括弧の段数より優先されることを検証する ]
    # 処理: [ 1: 明示重み・二重丸括弧・角括弧のタグを解析する, 2: 各重みを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_explicit_weight_overrides_bracket_depth(self):
        tokens = parse_prompt("(smile:1.3), ((hands)), [face]")
        self.assertEqual(tokens[0].weight, 1.3)
        self.assertEqual(tokens[1].weight, 1.21)
        self.assertEqual(tokens[2].weight, round(1 / 1.1, 4))

    # {
    # 責務: [ test_empty_elements_are_dropped_and_indices_are_renumbered: 空の要素を除き位置を振り直すことを検証する ]
    # 処理: [ 1: 空要素を含むプロンプトを解析する, 2: 残った1タグと位置0を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_elements_are_dropped_and_indices_are_renumbered(self):
        tokens = parse_prompt(" , (), 1girl,, ")
        self.assertEqual(len(tokens), 1)
        self.assertEqual(tokens[0].index, 0)
        self.assertEqual(tokens[0].text, "1girl")

    # {
    # 責務: [ test_non_string_is_rejected: 文字列以外の入力がValueErrorになることを検証する ]
    # 処理: [ 1: None を渡す, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_string_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_prompt(None)  # type: ignore[arg-type]


# {
# 責務: [ AnalyzePromptRiskTest: analyze_prompt_riskの項目検出・根拠・提案・全体リスクを検証する ]
# フィールド: [ なし ]
# }
class AnalyzePromptRiskTest(unittest.TestCase):
    # {
    # 責務: [ test_simple_sfw_single_character_has_no_findings: 単純なSFWプロンプトに項目が出ないことを検証する ]
    # 処理: [ 1: 単純なSFWプロンプトを解析する, 2: 全体リスク・項目・提案・モードを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_simple_sfw_single_character_has_no_findings(self):
        report = analyze_prompt_risk("1girl, smile, outdoors", "sfw")
        self.assertEqual(report.overall_risk, "low")
        self.assertEqual(report.findings, ())
        self.assertEqual(report.suggested_adjustments, ())
        self.assertEqual(report.content_mode, "sfw")

    # {
    # 責務: [ test_same_rules_apply_to_nsfw_mode: NSFWモードでも同じ共通ルールが適用されることを検証する ]
    # 処理: [ 1: NSFWモードで単純なプロンプトを解析する, 2: モードと項目を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_rules_apply_to_nsfw_mode(self):
        report = analyze_prompt_risk("1girl, smile", "nsfw")
        self.assertEqual(report.content_mode, "nsfw")
        self.assertEqual(report.findings, ())

    # {
    # 責務: [ test_duplicate_tags_are_reported_with_evidence_and_removal_proposal: 重複の項目・根拠・削除提案を検証する ]
    # 処理: [ 1: 大文字小文字違いの重複を含むプロンプトを解析する, 2: 対象位置・根拠・削除提案を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_tags_are_reported_with_evidence_and_removal_proposal(self):
        report = analyze_prompt_risk("1girl, smile, Smile", "sfw")
        self.assertEqual(_rules(report), ["duplicate_tag"])
        finding = report.findings[0]
        self.assertEqual(finding.token_indices, (1, 2))
        self.assertIn("2 回", finding.evidence[0])
        adjustment = report.suggested_adjustments[0]
        self.assertEqual(adjustment.action, "remove_duplicate")
        self.assertEqual(adjustment.token_indices, (2,))
        self.assertFalse(adjustment.requires_confirmation)

    # {
    # 責務: [ test_contradictory_tags_are_high_risk_and_propose_later_term_removal: 矛盾の高リスク判定と後出し側の削除提案を検証する ]
    # 処理: [ 1: standingとsittingを含むプロンプトを解析する, 2: 全体リスク・後出し側の提案・確認必須を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_contradictory_tags_are_high_risk_and_propose_later_term_removal(self):
        report = analyze_prompt_risk("standing, 1girl, sitting", "sfw")
        self.assertIn("contradictory_tags", _rules(report))
        self.assertEqual(report.overall_risk, "high")
        adjustment = next(
            a for a in report.suggested_adjustments if a.action == "remove_contradiction_term"
        )
        self.assertEqual(adjustment.token_indices, (2,))
        self.assertTrue(adjustment.requires_confirmation)

    # {
    # 責務: [ test_two_contradictions_make_risk_extreme: highの項目が2件以上で全体リスクがextremeになることを検証する ]
    # 処理: [ 1: 矛盾が2組あるプロンプトを解析する, 2: 全体リスクがextremeであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_two_contradictions_make_risk_extreme(self):
        report = analyze_prompt_risk("standing, sitting, day, night", "nsfw")
        self.assertEqual(report.overall_risk, "extreme")

    # {
    # 責務: [ test_excessive_weight_is_clamped_to_safe_weight: 過剰な重みが上限への縮小提案になることを検証する ]
    # 処理: [ 1: 重み2.0のタグを含むプロンプトを解析する, 2: 操作・置換後の文字列・確認必須を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_excessive_weight_is_clamped_to_safe_weight(self):
        report = analyze_prompt_risk("(hands:2.0), 1girl", "sfw")
        self.assertEqual(_rules(report), ["excessive_weight"])
        adjustment = report.suggested_adjustments[0]
        self.assertEqual(adjustment.action, "clamp_weight")
        self.assertEqual(adjustment.replacement_raw, f"(hands:{MAX_SAFE_WEIGHT})")
        self.assertTrue(adjustment.requires_confirmation)

    # {
    # 責務: [ test_duplicate_and_weight_on_same_tag_do_not_overlap_adjustments: 重複削除の対象に重み縮小の提案を重ねないことを検証する ]
    # 処理: [ 1: 2回目が過剰な重みを持つプロンプトを解析する, 2: 提案が削除のみで、重み項目は残ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_and_weight_on_same_tag_do_not_overlap_adjustments(self):
        # 2回目の「hands」は重複削除の対象なので、重み縮小の提案は重ねて出さない
        report = analyze_prompt_risk("hands, (hands:2.0)", "sfw")
        actions = [a.action for a in report.suggested_adjustments]
        self.assertEqual(actions, ["remove_duplicate"])
        self.assertIn("excessive_weight", _rules(report))

    # {
    # 責務: [ test_weight_clamp_is_proposed_for_first_occurrence_when_duplicate_is_removed: 削除されない先頭の過剰な重みには縮小提案が出ることを検証する ]
    # 処理: [ 1: 先頭が過剰な重みを持つ重複のプロンプトを解析する, 2: 提案の操作順を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weight_clamp_is_proposed_for_first_occurrence_when_duplicate_is_removed(self):
        report = analyze_prompt_risk("(hands:2.0), hands:2.0", "sfw")
        actions = [a.action for a in report.suggested_adjustments]
        self.assertEqual(actions, ["remove_duplicate", "clamp_weight"])

    # {
    # 責務: [ test_character_count_over_limit_is_reported: 人物数の合計が上限を超えると項目になることを検証する ]
    # 処理: [ 1: 2girls と 2boys を含むプロンプトを解析する, 2: 項目と根拠の人数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_character_count_over_limit_is_reported(self):
        report = analyze_prompt_risk("2girls, 2boys", "sfw")
        self.assertEqual(_rules(report), ["too_many_characters"])
        self.assertIn("4 人", report.findings[0].evidence[0])

    # {
    # 責務: [ test_character_count_at_limit_is_accepted: 人物数の合計が上限ちょうどなら項目が出ないことを検証する ]
    # 処理: [ 1: 1girl と 2boys のプロンプトを解析する, 2: 項目が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_character_count_at_limit_is_accepted(self):
        report = analyze_prompt_risk("1girl, 2boys", "sfw")
        self.assertEqual(report.findings, ())

    # {
    # 責務: [ test_detail_overload_is_reported: 細部指定の同時過多を項目として検出することを検証する ]
    # 処理: [ 1: 細部指定を3件含むプロンプトを解析する, 2: detail_overloadの項目を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detail_overload_is_reported(self):
        report = analyze_prompt_risk("hands, face, full body, 1girl", "sfw")
        self.assertIn("detail_overload", _rules(report))

    # {
    # 責務: [ test_composition_conflict_is_reported: 視点・構図の同時指定を競合として検出することを検証する ]
    # 処理: [ 1: 2つの視点タグを含むプロンプトを解析する, 2: composition_conflictの項目を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_composition_conflict_is_reported(self):
        report = analyze_prompt_risk("from above, from below", "sfw")
        self.assertIn("composition_conflict", _rules(report))

    # {
    # 責務: [ test_tag_density_over_limit_is_reported_as_review_only: タグ数の超過を確認用の提案として返すことを検証する ]
    # 処理: [ 1: 目安を1件超えるタグ列を解析する, 2: tag_densityの項目と空の対象位置の確認提案を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_tag_density_over_limit_is_reported_as_review_only(self):
        prompt = ", ".join(f"tag{i}" for i in range(MAX_TAG_COUNT + 1))
        report = analyze_prompt_risk(prompt, "sfw")
        self.assertEqual(_rules(report), ["tag_density"])
        self.assertEqual(report.suggested_adjustments[0].action, "review_tags")
        self.assertEqual(report.suggested_adjustments[0].token_indices, ())

    # {
    # 責務: [ test_only_low_findings_keep_overall_risk_low: 低重大度の項目だけなら全体リスクがlowのままであることを検証する ]
    # 処理: [ 1: 重複のみのプロンプトを解析する, 2: 全体リスクがlowであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_only_low_findings_keep_overall_risk_low(self):
        report = analyze_prompt_risk("smile, smile", "sfw")
        self.assertEqual(report.overall_risk, "low")

    # {
    # 責務: [ test_medium_finding_sets_overall_risk_medium: 中重大度の項目で全体リスクがmediumになることを検証する ]
    # 処理: [ 1: 人物数超過のプロンプトを解析する, 2: 全体リスクがmediumであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_medium_finding_sets_overall_risk_medium(self):
        report = analyze_prompt_risk("2girls, 2boys", "sfw")
        self.assertEqual(report.overall_risk, "medium")

    # {
    # 責務: [ test_invalid_content_mode_is_rejected: 許容されない内容モードがValueErrorになることを検証する ]
    # 処理: [ 1: "all" を内容モードとして渡す, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_content_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_prompt_risk("1girl", "all")

    # {
    # 責務: [ test_non_string_prompt_is_rejected: 文字列以外のプロンプトがValueErrorになることを検証する ]
    # 処理: [ 1: 数値を渡す, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_string_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_prompt_risk(123, "sfw")  # type: ignore[arg-type]

    # {
    # 責務: [ test_analysis_is_deterministic: 同じ入力から同じ解析結果が得られることを検証する ]
    # 処理: [ 1: 複数の項目を含むプロンプトを2回解析する, 2: 2つの結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_analysis_is_deterministic(self):
        prompt = "standing, sitting, (hands:2.0), hands, 2girls, 2boys, smile, smile"
        first = analyze_prompt_risk(prompt, "nsfw")
        second = analyze_prompt_risk(prompt, "nsfw")
        self.assertEqual(first, second)


# {
# 責務: [ BuildAdjustedPromptTest: build_adjusted_promptの採用済み提案の適用結果を検証する ]
# フィールド: [ なし ]
# }
class BuildAdjustedPromptTest(unittest.TestCase):
    # {
    # 責務: [ test_applies_duplicate_removal_and_weight_clamp: 重複削除と重み縮小が同時に適用されることを検証する ]
    # 処理: [ 1: 重複と過剰な重みを含むプロンプトを解析して提案を得る, 2: 提案を適用し、調整後の文字列を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_applies_duplicate_removal_and_weight_clamp(self):
        prompt = "1girl, smile, Smile, (hands:2.0)"
        report = analyze_prompt_risk(prompt, "sfw")
        adjusted = build_adjusted_prompt(prompt, report.suggested_adjustments)
        self.assertEqual(adjusted, "1girl, smile, (hands:1.5)")

    # {
    # 責務: [ test_applies_contradiction_removal_when_adopted: 採用された矛盾の削除提案が適用されることを検証する ]
    # 処理: [ 1: 矛盾するプロンプトを解析して提案を得る, 2: 提案を適用し、後出し側が消えることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_applies_contradiction_removal_when_adopted(self):
        prompt = "standing, 1girl, sitting"
        report = analyze_prompt_risk(prompt, "sfw")
        adjusted = build_adjusted_prompt(prompt, report.suggested_adjustments)
        self.assertEqual(adjusted, "standing, 1girl")

    # {
    # 責務: [ test_review_only_proposals_do_not_change_text: 確認用の提案だけでは文字列が変わらないことを検証する ]
    # 処理: [ 1: 人物数超過のプロンプトを解析する, 2: 提案を適用し、元の文字列と同じであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_review_only_proposals_do_not_change_text(self):
        prompt = "2girls, 2boys, smile"
        report = analyze_prompt_risk(prompt, "sfw")
        self.assertEqual(
            build_adjusted_prompt(prompt, report.suggested_adjustments), "2girls, 2boys, smile"
        )

    # {
    # 責務: [ test_no_adoption_keeps_original_tags: 提案を1つも採用しなければ元のタグが保たれることを検証する ]
    # 処理: [ 1: 矛盾するプロンプトに空の提案を適用する, 2: 元の文字列と同じであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_no_adoption_keeps_original_tags(self):
        prompt = "standing, 1girl, sitting"
        self.assertEqual(build_adjusted_prompt(prompt, []), "standing, 1girl, sitting")

    # {
    # 責務: [ test_overlapping_adjustments_are_rejected: 同じタグへの複数の調整がValueErrorになることを検証する ]
    # 処理: [ 1: 同じ位置を対象にする削除提案を2つ作る, 2: 適用してValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_overlapping_adjustments_are_rejected(self):
        prompt = "smile, smile"
        duplicate = SuggestedAdjustment("remove_duplicate", (1,), False, "", None)
        with self.assertRaises(ValueError):
            build_adjusted_prompt(prompt, [duplicate, duplicate])

    # {
    # 責務: [ test_out_of_range_index_is_rejected: 範囲外の位置がValueErrorになることを検証する ]
    # 処理: [ 1: 存在しない位置の削除提案を作る, 2: 適用してValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_index_is_rejected(self):
        bad = SuggestedAdjustment("remove_duplicate", (5,), False, "", None)
        with self.assertRaises(ValueError):
            build_adjusted_prompt("smile", [bad])

    # {
    # 責務: [ test_unknown_action_is_rejected: 未知の操作がValueErrorになることを検証する ]
    # 処理: [ 1: 未知の操作の提案を作る, 2: 適用してValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_action_is_rejected(self):
        bad = SuggestedAdjustment("rewrite_all", (0,), False, "", None)
        with self.assertRaises(ValueError):
            build_adjusted_prompt("smile", [bad])

    # {
    # 責務: [ test_clamp_without_replacement_is_rejected: 置換後の文字列がない重み縮小がValueErrorになることを検証する ]
    # 処理: [ 1: 置換後の文字列がないclamp_weightの提案を作る, 2: 適用してValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_clamp_without_replacement_is_rejected(self):
        bad = SuggestedAdjustment("clamp_weight", (0,), True, "", None)
        with self.assertRaises(ValueError):
            build_adjusted_prompt("(smile:2.0)", [bad])


if __name__ == "__main__":
    unittest.main()
