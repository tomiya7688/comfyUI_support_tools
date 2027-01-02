"""人物構造の人体整合性検査（Character Generator 段階1）の純粋関数テスト。"""

import unittest
from dataclasses import FrozenInstanceError, replace

from src.comfyui_support_tools.shared.anatomy_check import (
    DEFAULT_RATIO_RULES,
    SEVERITY_CRITICAL,
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    AnatomyIssue,
    BodyStructure,
    RatioRule,
    check_anatomy,
    check_finger_counts,
    check_left_right_sides,
    check_limb_connections,
    check_limb_counts,
    check_symmetry,
    check_torso_order,
    highest_severity,
    is_real_pair,
    validate_structure,
)


# {
# 責務: [ healthy_joints: 全規則を満たす直立・正面の関節座標を作る ]
# 処理: [ 1: 胴体・左右の肩・肘・手首・腰・膝・足首の座標を並べる ]
# 引数: [ なし ]
# 戻り値: [ dict[str, tuple[float, float]]: 関節名から座標への対応 ]
# }
def healthy_joints() -> dict[str, tuple[float, float]]:
    return {
        "head": (0.0, 0.0),
        "neck": (0.0, 1.0),
        "pelvis": (0.0, 4.0),
        "left_shoulder": (-1.0, 1.0),
        "right_shoulder": (1.0, 1.0),
        "left_elbow": (-1.5, 2.5),
        "right_elbow": (1.5, 2.5),
        "left_wrist": (-1.8, 4.0),
        "right_wrist": (1.8, 4.0),
        "left_hip": (-0.6, 4.0),
        "right_hip": (0.6, 4.0),
        "left_knee": (-0.7, 6.0),
        "right_knee": (0.7, 6.0),
        "left_ankle": (-0.7, 8.0),
        "right_ankle": (0.7, 8.0),
    }


# {
# 責務: [ healthy_structure: 全規則を満たす人物構造を作る ]
# 処理: [ 1: 健全な関節座標を取得する, 2: 肢2本・脚2本・指5本の本数を設定する ]
# 引数: [ なし ]
# 戻り値: [ BodyStructure: 健全な人物構造 ]
# }
def healthy_structure() -> BodyStructure:
    return BodyStructure(
        joints=healthy_joints(),
        limb_counts={"arm": 2, "leg": 2},
        finger_counts={"left_hand": 5, "right_hand": 5},
    )


# {
# 責務: [ AnatomyCheckTest: 人体整合性検査の純粋関数の振る舞いを検証する ]
# フィールド: [ なし（unittest.TestCase の既定状態のみを使う） ]
# }
class AnatomyCheckTest(unittest.TestCase):
    # {
    # 責務: [ test_healthy_structure_has_no_issues: 正常な構造が問題を返さないことを検証する ]
    # 処理: [ 1: 健全な構造を検査する, 2: 問題が空であり重大度が None であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_healthy_structure_has_no_issues(self) -> None:
        # 正常な構造は問題を1つも返さない
        self.assertEqual(check_anatomy(healthy_structure()), ())
        self.assertIsNone(highest_severity(check_anatomy(healthy_structure())))

    # {
    # 責務: [ test_empty_structure_has_no_issues: 欠損した値が検査対象外になることを検証する ]
    # 処理: [ 1: 空の人物構造を検査する, 2: 問題が空であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_empty_structure_has_no_issues(self) -> None:
        # 欠損した値は検査対象外となり、問題として報告されない
        self.assertEqual(check_anatomy(BodyStructure()), ())

    # {
    # 責務: [ test_wrong_arm_count_is_critical: 腕の本数異常が critical になることを検証する ]
    # 処理: [ 1: 腕3本の本数を検査する, 2: 問題の符号・重大度・対象を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_wrong_arm_count_is_critical(self) -> None:
        # 腕が3本なら critical の本数異常になる
        issues = check_limb_counts({"arm": 3, "leg": 2})
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "limb_count")
        self.assertEqual(issues[0].severity, SEVERITY_CRITICAL)
        self.assertEqual(issues[0].subjects, ("arm",))

    # {
    # 責務: [ test_wrong_leg_count_is_critical_through_check_anatomy: 総合検査で脚の本数異常が critical になることを検証する ]
    # 処理: [ 1: 脚1本の構造を作る, 2: 総合検査の最大重大度を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_wrong_leg_count_is_critical_through_check_anatomy(self) -> None:
        # 脚が1本の構造を総合検査すると critical が含まれる
        structure = replace(healthy_structure(), limb_counts={"arm": 2, "leg": 1})
        issues = check_anatomy(structure)
        self.assertEqual(highest_severity(issues), SEVERITY_CRITICAL)

    # {
    # 責務: [ test_six_fingers_is_major: 指6本が major の指本数異常になることを検証する ]
    # 処理: [ 1: 左手の指6本を検査する, 2: 問題の符号・重大度・対象を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_six_fingers_is_major(self) -> None:
        # 指が6本なら major の指本数異常になる
        issues = check_finger_counts({"left_hand": 6, "right_hand": 5})
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "finger_count")
        self.assertEqual(issues[0].severity, SEVERITY_MAJOR)
        self.assertEqual(issues[0].subjects, ("left_hand",))

    # {
    # 責務: [ test_reversed_torso_order_is_major: 頭が首より下にあると胴体順序の異常になることを検証する ]
    # 処理: [ 1: 頭のyを首より下に変える, 2: 胴体順序の検査結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_reversed_torso_order_is_major(self) -> None:
        # 頭が首より下にあると、胴体の関節順序の異常になる
        joints = healthy_joints()
        joints["head"] = (0.0, 2.0)
        issues = check_torso_order(joints)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "torso_order")
        self.assertEqual(issues[0].severity, SEVERITY_MAJOR)

    # {
    # 責務: [ test_left_and_right_on_same_side_is_minor: 左右が中心線の同じ側にあると混線の minor になることを検証する ]
    # 処理: [ 1: 右肘を左肘と同じ側へ移す, 2: 左右判定の結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_left_and_right_on_same_side_is_minor(self) -> None:
        # 左肘と右肘が中心線の同じ側にあると、左右の混線として minor を返す
        joints = healthy_joints()
        joints["right_elbow"] = (-1.5, 2.5)
        issues = check_left_right_sides(joints)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "left_right_mixup")
        self.assertEqual(issues[0].severity, SEVERITY_MINOR)

    # {
    # 責務: [ test_side_check_skipped_without_midline: 中心線が無い場合に左右判定を行わないことを検証する ]
    # 処理: [ 1: 首と骨盤を取り除く, 2: 左右判定の結果が空であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_side_check_skipped_without_midline(self) -> None:
        # 首も骨盤も無い場合は中心線が定まらず、左右判定は行わない
        joints = healthy_joints()
        del joints["neck"]
        del joints["pelvis"]
        joints["right_elbow"] = (-1.5, 2.5)
        self.assertEqual(check_left_right_sides(joints), ())

    # {
    # 責務: [ test_collapsed_limb_is_major: 肘と手首の重なりが連結の潰れとして major になることを検証する ]
    # 処理: [ 1: 左手首を左肘と同じ座標へ移す, 2: 連結検査の結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_collapsed_limb_is_major(self) -> None:
        # 肘と手首が同じ座標に重なると、連結の潰れとして major を返す
        joints = healthy_joints()
        joints["left_wrist"] = joints["left_elbow"]
        issues = check_limb_connections(joints)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "limb_collapsed")
        self.assertEqual(issues[0].severity, SEVERITY_MAJOR)

    # {
    # 責務: [ test_asymmetric_arm_length_is_minor: 左右の肢の長さ差が minor の対称性違反になることを検証する ]
    # 処理: [ 1: 左手首を下へ伸ばして前腕を長くする, 2: 対称性検査の符号と重大度を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_asymmetric_arm_length_is_minor(self) -> None:
        # 左の前腕が右の約3倍なら左右対称性の違反として minor を返す
        joints = healthy_joints()
        joints["left_wrist"] = (-1.5, 2.5 + 4.5)
        issues = check_symmetry(joints)
        codes = [issue.code for issue in issues]
        self.assertIn("symmetry", codes)
        self.assertTrue(all(issue.severity == SEVERITY_MINOR for issue in issues))

    # {
    # 責務: [ test_ratio_out_of_range_is_minor: 頭と胴長の比が範囲外なら minor になることを検証する ]
    # 処理: [ 1: 首を頭の近くへ移して頭と胴長の比を小さくする, 2: 比率範囲外の問題が minor で含まれることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_ratio_out_of_range_is_minor(self) -> None:
        # 頭が胴長に対して極端に大きいと、比率範囲外として minor を返す
        joints = healthy_joints()
        joints["head"] = (0.0, 0.0)
        joints["neck"] = (0.0, 0.5)
        issues = check_anatomy(
            BodyStructure(joints=joints, limb_counts={}, finger_counts={}),
        )
        ratio_issues = [issue for issue in issues if issue.code == "ratio_range"]
        self.assertTrue(
            any(issue.subjects == ("head", "neck", "neck", "pelvis") for issue in ratio_issues)
        )
        self.assertTrue(all(issue.severity == SEVERITY_MINOR for issue in ratio_issues))

    # {
    # 責務: [ test_custom_ratio_rule_is_applied: 呼び出し側が指定した比率規則だけが適用されることを検証する ]
    # 処理: [ 1: 範囲外になる独自の比率規則を作る, 2: 規則を指定して検査し問題が1件だけ出ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_custom_ratio_rule_is_applied(self) -> None:
        # 呼び出し側が指定した比率規則だけが適用される
        rule = RatioRule("テスト比", ("head", "neck"), ("neck", "pelvis"), 0.5, 0.6)
        issues = check_anatomy(healthy_structure(), ratio_rules=(rule,))
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "ratio_range")

    # {
    # 責務: [ test_default_rules_cover_head_and_shoulder_ratios: 既定の比率規則に主要な比が含まれることを検証する ]
    # 処理: [ 1: 既定規則の名前集合を作る, 2: 頭・肩幅・腰幅の比が含まれることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_default_rules_cover_head_and_shoulder_ratios(self) -> None:
        # 既定の比率規則に頭・肩幅・腰幅の比が含まれる
        names = {rule.name for rule in DEFAULT_RATIO_RULES}
        self.assertIn("頭と胴長の比", names)
        self.assertIn("肩幅と胴長の比", names)
        self.assertIn("腰幅と胴長の比", names)

    # {
    # 責務: [ test_invalid_joint_values_raise: 不正な関節座標が ValueError になることを検証する ]
    # 処理: [ 1: NaN・bool・要素数不正・文字列の座標を順に作る, 2: 各座標で総合検査が ValueError を送出することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_invalid_joint_values_raise(self) -> None:
        # NaN・bool・要素数不正の座標は ValueError になる
        bad_values = [
            (float("nan"), 0.0),
            (True, 0.0),
            (0.0,),
            "ab",
        ]
        for value in bad_values:
            with self.subTest(value=value):
                structure = BodyStructure(joints={"head": value})  # type: ignore[dict-item]
                with self.assertRaises(ValueError):
                    check_anatomy(structure)

    # {
    # 責務: [ test_invalid_counts_raise: 不正な本数が ValueError になることを検証する ]
    # 処理: [ 1: 負の数・bool・小数の本数を順に作る, 2: 各本数で検証が ValueError を送出することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_invalid_counts_raise(self) -> None:
        # 負の数・bool・小数の本数は ValueError になる
        for counts in ({"arm": -1}, {"arm": True}, {"leg": 2.0}):
            with self.subTest(counts=counts):
                with self.assertRaises(ValueError):
                    validate_structure(BodyStructure(limb_counts=counts))  # type: ignore[arg-type]

    # {
    # 責務: [ test_is_real_pair: 有限な実数2要素の組だけが真になることを検証する ]
    # 処理: [ 1: 正しい組と不正な組を用意する, 2: 判定結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_is_real_pair(self) -> None:
        # 有限な実数2要素の組だけを真とする
        self.assertTrue(is_real_pair((1, 2.5)))
        self.assertTrue(is_real_pair([0.0, -3]))
        self.assertFalse(is_real_pair((1.0, float("inf"))))
        self.assertFalse(is_real_pair((1.0,)))
        self.assertFalse(is_real_pair(None))

    # {
    # 責務: [ test_highest_severity_picks_most_severe: 最も重い重大度が選ばれることを検証する ]
    # 処理: [ 1: 3段階の重大度を持つ問題を作る, 2: 最大と先頭1件の重大度を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_highest_severity_picks_most_severe(self) -> None:
        # 複数の問題があれば最も重い重大度を返す
        issues = (
            AnatomyIssue("a", SEVERITY_MINOR, "x", ()),
            AnatomyIssue("b", SEVERITY_CRITICAL, "y", ()),
            AnatomyIssue("c", SEVERITY_MAJOR, "z", ()),
        )
        self.assertEqual(highest_severity(issues), SEVERITY_CRITICAL)
        self.assertEqual(highest_severity(issues[:1]), SEVERITY_MINOR)

    # {
    # 責務: [ test_input_structure_is_not_mutated: 検査が入力の関節座標を変更しないことを検証する ]
    # 処理: [ 1: 検査前の関節座標を複製する, 2: 検査後も座標が同じであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_input_structure_is_not_mutated(self) -> None:
        # 検査しても入力の関節座標は変わらない
        structure = healthy_structure()
        before = dict(structure.joints)
        check_anatomy(structure)
        self.assertEqual(dict(structure.joints), before)

    # {
    # 責務: [ test_structure_and_issue_are_frozen: 構造と問題が不変であることを検証する ]
    # 処理: [ 1: 人物構造の本数へ代入を試みる, 2: 問題の重大度へ代入を試みる, 3: どちらも FrozenInstanceError になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None: 検証のみを行う ]
    # }
    def test_structure_and_issue_are_frozen(self) -> None:
        # 構造と問題は不変のデータとして扱う
        with self.assertRaises(FrozenInstanceError):
            healthy_structure().limb_counts = {}  # type: ignore[misc]
        issue = AnatomyIssue("a", SEVERITY_MINOR, "x", ())
        with self.assertRaises(FrozenInstanceError):
            issue.severity = SEVERITY_CRITICAL  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
