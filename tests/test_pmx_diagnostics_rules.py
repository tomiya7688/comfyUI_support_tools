"""Tests for the PMX diagnosis extra rules (twist bones, non-colliding bodies) and severity summary."""

import unittest

from src.comfyui_support_tools.shared.pmx_diagnostics import (
    Category,
    DiagnosisReport,
    Finding,
    Severity,
    diagnose_pmx_model,
)
from src.comfyui_support_tools.shared.pmx_diagnostics_rules import (
    RuleOptions,
    diagnose_pmx_model_with_rules,
    summarize_report,
)
from src.comfyui_support_tools.shared.pmx_model import PmxBone, PmxModel, PmxRigidBody


# {
# 責務: [ _base_bones: 必須ボーンを含む最小のボーン列を作る ]
# 処理: [ 1: 必須ボーンを親子関係つきで並べる ]
# 引数: [ なし ]
# 戻り値: [ bones: ボーン列 ]
# }
def _base_bones() -> tuple[PmxBone, ...]:
    return (
        PmxBone("センター", None),
        PmxBone("上半身", 0),
        PmxBone("頭", 1),
        PmxBone("左腕", 1),
        PmxBone("右腕", 1),
        PmxBone("左足", 0),
        PmxBone("右足", 0),
    )


# {
# 責務: [ _codes: 報告に含まれる問題識別子の列を取り出す ]
# 処理: [ 1: 各問題のcodeを順に取り出す ]
# 引数: [ report: 診断結果 ]
# 戻り値: [ codes: 問題識別子の列 ]
# }
def _codes(report: DiagnosisReport) -> list[str]:
    return [f.code for f in report.findings]


# {
# 責務: [ PmxDiagnosticsRulesTest: 追加ルールと重大度集計の正常・異常ケースを検証する ]
# フィールド: [ なし ]
# }
class PmxDiagnosticsRulesTest(unittest.TestCase):
    # {
    # 責務: [ test_twist_bone_missing_is_warning: 捻りボーンが無ければ警告になることを確認する ]
    # 処理: [ 1: 捻りボーンを含まないモデルを作る, 2: 追加ルール付きで診断する, 3: 警告の内容を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_twist_bone_missing_is_warning(self) -> None:
        model = PmxModel(bones=_base_bones())
        report = diagnose_pmx_model_with_rules(model)
        twist = [f for f in report.findings if f.code == "RIG_TWIST_BONE_MISSING"]
        self.assertEqual(len(twist), 2)
        self.assertTrue(all(f.severity is Severity.WARNING for f in twist))
        self.assertTrue(all(f.category is Category.RIG for f in twist))
        self.assertFalse(report.has_errors)

    # {
    # 責務: [ test_twist_bone_present_has_no_finding: 期待する捻りボーンが揃っていれば検出されないことを確認する ]
    # 処理: [ 1: 捻りボーン付きのモデルを作る, 2: 追加ルール付きで診断する, 3: 捻り関連の問題が0件であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_twist_bone_present_has_no_finding(self) -> None:
        bones = _base_bones() + (PmxBone("左腕捩", 3), PmxBone("右腕捩", 4))
        report = diagnose_pmx_model_with_rules(PmxModel(bones=bones))
        self.assertNotIn("RIG_TWIST_BONE_MISSING", _codes(report))

    # {
    # 責務: [ test_custom_twist_names_are_used: 追加ルールの捻りボーン名を差し替えられることを確認する ]
    # 処理: [ 1: 任意の名前を指定する, 2: 指定名の欠落だけが検出されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_custom_twist_names_are_used(self) -> None:
        model = PmxModel(bones=_base_bones() + (PmxBone("左腕捩", 3),))
        report = diagnose_pmx_model_with_rules(
            model, rule_options=RuleOptions(twist_bone_names=("左腕捩", "左手捩"))
        )
        twist = [f for f in report.findings if f.code == "RIG_TWIST_BONE_MISSING"]
        self.assertEqual(len(twist), 1)
        self.assertIn("左手捩", twist[0].message)

    # {
    # 責務: [ test_body_colliding_with_all_groups_is_warning: 全グループと非衝突の剛体が警告になることを確認する ]
    # 処理: [ 1: 全ビットが立ったmaskの剛体を作る, 2: 診断する, 3: 警告と対象indexを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_body_colliding_with_all_groups_is_warning(self) -> None:
        bodies = (
            PmxRigidBody("髪", bone_index=2, group=1, non_collision_mask=0xFFFF),
            PmxRigidBody("体", bone_index=0, group=0, non_collision_mask=0x0001),
        )
        report = diagnose_pmx_model_with_rules(PmxModel(bones=_base_bones(), rigid_bodies=bodies))
        found = [f for f in report.findings if f.code == "PHYSICS_RIGID_NO_COLLISION"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, Severity.WARNING)
        self.assertEqual(found[0].target_index, 0)
        self.assertEqual(found[0].target_kind, "rigid_body")

    # {
    # 責務: [ test_non_int_mask_is_ignored: 整数でないmaskは非衝突の判定に使わないことを確認する ]
    # 処理: [ 1: 浮動小数・boolのmaskを持つ剛体を作る, 2: 診断する, 3: 非衝突の警告が出ないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_int_mask_is_ignored(self) -> None:
        bodies = (
            PmxRigidBody("a", bone_index=0, non_collision_mask=65535.0),
            PmxRigidBody("b", bone_index=0, non_collision_mask=True),
        )
        report = diagnose_pmx_model_with_rules(PmxModel(bones=_base_bones(), rigid_bodies=bodies))
        self.assertNotIn("PHYSICS_RIGID_NO_COLLISION", _codes(report))

    # {
    # 責務: [ test_standard_findings_are_kept: 追加ルールを加えても標準診断の結果が保たれることを確認する ]
    # 処理: [ 1: 標準診断で問題が出るモデルを作る, 2: 追加ルール付きで診断する, 3: 標準の問題が先頭に残ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_standard_findings_are_kept(self) -> None:
        model = PmxModel(bones=_base_bones()[:2])
        base = diagnose_pmx_model(model)
        report = diagnose_pmx_model_with_rules(model)
        self.assertEqual(report.findings[: len(base.findings)], base.findings)
        self.assertGreater(len(report.findings), len(base.findings))

    # {
    # 責務: [ test_summary_counts_by_category_and_severity: 集計が対象領域と重大度ごとの件数を返すことを確認する ]
    # 処理: [ 1: 複数領域・重大度の問題を持つ報告を作る, 2: 集計する, 3: 総数と絞り込み件数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_summary_counts_by_category_and_severity(self) -> None:
        report = DiagnosisReport(
            findings=(
                Finding(Category.RIG, Severity.ERROR, "A", "a"),
                Finding(Category.RIG, Severity.WARNING, "B", "b"),
                Finding(Category.WEIGHT, Severity.ERROR, "C", "c"),
                Finding(Category.PHYSICS, Severity.INFO, "D", "d"),
            )
        )
        summary = summarize_report(report)
        self.assertEqual(summary.total, 4)
        self.assertEqual(summary.count(), 4)
        self.assertEqual(summary.count(category=Category.RIG), 2)
        self.assertEqual(summary.count(severity=Severity.ERROR), 2)
        self.assertEqual(summary.count(category=Category.RIG, severity=Severity.WARNING), 1)
        self.assertEqual(summary.count(category=Category.MORPH), 0)

    # {
    # 責務: [ test_summary_of_empty_report_is_zero: 問題0件の報告の集計が0になることを確認する ]
    # 処理: [ 1: 空の報告を集計する, 2: 総数と件数が0であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_summary_of_empty_report_is_zero(self) -> None:
        summary = summarize_report(DiagnosisReport())
        self.assertEqual(summary.total, 0)
        self.assertEqual(summary.count(severity=Severity.ERROR), 0)


if __name__ == "__main__":
    unittest.main()
