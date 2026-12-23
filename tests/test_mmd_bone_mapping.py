"""Tests for the MMD bone mapping verification against the rig spec (stage 2)."""

import unittest

from src.comfyui_support_tools.shared.mmd_bone_mapping import (
    collect_bone_mapping_errors,
    validate_bone_mapping,
)
from src.comfyui_support_tools.shared.mmd_rig_spec import (
    BoneSpec,
    MmdRigSpec,
    standard_bone_specs,
)


# {
# 責務: [ _identity_case: 元モデルがMMD標準ボーンと同名・同階層の場合の、元ボーン一覧と全対応を作る ]
# 処理: [ 1: 標準ボーンを元ボーン一覧とする, 2: 同名同士の対応の組を作る ]
# 引数: [ なし ]
# 戻り値: [ tuple[tuple[BoneSpec, ...], list[tuple[str, str]]]: 元ボーン一覧と対応の組 ]
# }
def _identity_case() -> tuple[tuple[BoneSpec, ...], list[tuple[str, str]]]:
    source = standard_bone_specs()
    return source, [(bone.name, bone.name) for bone in source]


# {
# 責務: [ _spec: 照合先として標準ボーンだけを持つMmdRigSpecを作る ]
# 処理: [ 1: 標準ボーン一覧をボーンとして持つMmdRigSpecを作る ]
# 引数: [ なし ]
# 戻り値: [ MmdRigSpec: 標準ボーンのみのリグ仕様 ]
# }
def _spec() -> MmdRigSpec:
    return MmdRigSpec(bones=standard_bone_specs())


# {
# 責務: [ ValidMappingTest: 正しい対応がエラーなく通ることを確認する ]
# フィールド: [ なし: unittestのcase状態は各testで作る ]
# }
class ValidMappingTest(unittest.TestCase):
    """正しい対応がエラーなく通ることを確認する。"""

    # {
    # 責務: [ test_identity_mapping_has_no_errors: 同名・同階層の対応で誤りが出ないことを確認する ]
    # 処理: [ 1: 同名対応の元ボーンと対応を作る, 2: 誤りが空であることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_identity_mapping_has_no_errors(self):
        source, mapping = _identity_case()
        self.assertEqual(collect_bone_mapping_errors(source, mapping, _spec()), ())

    # {
    # 責務: [ test_renamed_source_bones_with_same_hierarchy_pass: 元ボーン名が違っても祖先関係が保たれれば通ることを確認する ]
    # 処理: [ 1: 元ボーン名と親子関係に接頭辞を付ける, 2: 誤りが空であることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_renamed_source_bones_with_same_hierarchy_pass(self):
        # 元モデルの名前が違っても、階層がMMD仕様の祖先関係を保てば正しい
        source, mapping = _identity_case()
        # 元ボーン名だけに接頭辞を付け、親子関係も同じ接頭辞で付け替える
        renamed = tuple(
            BoneSpec(
                name=f"src_{bone.name}",
                parent=None if bone.parent is None else f"src_{bone.parent}",
            )
            for bone in source
        )
        renamed_mapping = [(f"src_{source_name}", target) for source_name, target in mapping]
        self.assertEqual(collect_bone_mapping_errors(renamed, renamed_mapping, _spec()), ())

    # {
    # 責務: [ test_extra_unmapped_source_bone_is_allowed: 対応しない余分な元ボーンが誤りにならないことを確認する ]
    # 処理: [ 1: 余分な元ボーンを加える, 2: 誤りが空であることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_extra_unmapped_source_bone_is_allowed(self):
        # 対応しない余分な元ボーン（例: 装飾用）は誤りではない
        source, mapping = _identity_case()
        extra = source + (BoneSpec(name="飾り", parent="頭"),)
        self.assertEqual(collect_bone_mapping_errors(extra, mapping, _spec()), ())

    # {
    # 責務: [ test_validate_passes_for_valid_mapping: 正しい対応でvalidate_bone_mappingが例外を出さないことを確認する ]
    # 処理: [ 1: 正しい対応を作る, 2: validate_bone_mappingを実行する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_validate_passes_for_valid_mapping(self):
        source, mapping = _identity_case()
        validate_bone_mapping(source, mapping, _spec())


# {
# 責務: [ CoverageTest: 必須の標準ボーンへの対応の有無を確認する ]
# フィールド: [ なし: unittestのcase状態は各testで作る ]
# }
class CoverageTest(unittest.TestCase):
    """必須の標準ボーンへの対応の有無を確認する。"""

    # {
    # 責務: [ test_unmapped_required_bone_is_reported: 必須ボーンの対応漏れが報告されることを確認する ]
    # 処理: [ 1: 左ひじの対応を除く, 2: 必須ボーン左ひじの誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_unmapped_required_bone_is_reported(self):
        source, mapping = _identity_case()
        without_elbow = [pair for pair in mapping if pair[1] != "左ひじ"]
        errors = collect_bone_mapping_errors(source, without_elbow, _spec())
        self.assertTrue(any("必須ボーン「左ひじ」" in e for e in errors))

    # {
    # 責務: [ test_empty_mapping_reports_every_required_bone: 対応が空のとき全ての必須ボーンが報告されることを確認する ]
    # 処理: [ 1: 空の対応で誤りを集める, 2: 誤りの件数が標準ボーン数と一致することを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_empty_mapping_reports_every_required_bone(self):
        source, _ = _identity_case()
        errors = collect_bone_mapping_errors(source, [], _spec())
        self.assertEqual(len(errors), len(standard_bone_specs()))


# {
# 責務: [ NameValidationTest: 対応の名前（元・先）の存在と重複を確認する ]
# フィールド: [ なし: unittestのcase状態は各testで作る ]
# }
class NameValidationTest(unittest.TestCase):
    """対応の名前（元・先）の存在と重複を確認する。"""

    # {
    # 責務: [ test_unknown_source_name_is_reported: 存在しない元ボーン名が報告されることを確認する ]
    # 処理: [ 1: 存在しない元ボーンの対応を加える, 2: 対応元の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_unknown_source_name_is_reported(self):
        source, mapping = _identity_case()
        mapping.append(("存在しない骨", "頭"))
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("対応元「存在しない骨」" in e for e in errors))

    # {
    # 責務: [ test_unknown_target_name_is_reported: 存在しない対応先名が報告されることを確認する ]
    # 処理: [ 1: 対応先の頭を未知の名前に置き換える, 2: 対応先の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_unknown_target_name_is_reported(self):
        source, mapping = _identity_case()
        mapping = [(s, "未知の骨" if t == "頭" else t) for s, t in mapping]
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("対応先「未知の骨」" in e for e in errors))

    # {
    # 責務: [ test_duplicate_source_mapping_is_reported: 同じ元ボーンへの対応が重複したとき報告されることを確認する ]
    # 処理: [ 1: 元ボーン頭の対応を追加する, 2: 重複の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_duplicate_source_mapping_is_reported(self):
        source, mapping = _identity_case()
        mapping.append(("頭", "左目"))
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("対応元「頭」への対応が重複" in e for e in errors))

    # {
    # 責務: [ test_duplicate_target_mapping_is_reported: 同じMMDボーンへの対応が重複したとき報告されることを確認する ]
    # 処理: [ 1: 右目の対応先を頭に置き換える, 2: 重複の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_duplicate_target_mapping_is_reported(self):
        source, mapping = _identity_case()
        mapping = [(s, "頭" if t == "右目" else t) for s, t in mapping]
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("MMDボーン「頭」への対応が" in e for e in errors))

    # {
    # 責務: [ test_duplicate_source_bone_name_is_reported: 元モデルのボーン名が重複したとき報告されることを確認する ]
    # 処理: [ 1: 既存の元ボーンを重複して加える, 2: ボーン名の重複の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_duplicate_source_bone_name_is_reported(self):
        source, mapping = _identity_case()
        errors = collect_bone_mapping_errors(source + (source[1],), mapping, _spec())
        self.assertTrue(any("元モデルのボーン名が重複" in e for e in errors))


# {
# 責務: [ HierarchyValidationTest: 対応済みの親子関係がMMD仕様の祖先関係を保つかを確認する ]
# フィールド: [ なし: unittestのcase状態は各testで作る ]
# }
class HierarchyValidationTest(unittest.TestCase):
    """対応済みの親子関係が、MMD仕様の祖先関係を保つかを確認する。"""

    # {
    # 責務: [ test_swapped_targets_break_ancestor_relation: 対応先を入れ替えて祖先関係が壊れたとき報告されることを確認する ]
    # 処理: [ 1: 左ひじと右ひじの対応先を入れ替える, 2: 親子関係の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_swapped_targets_break_ancestor_relation(self):
        # 左ひじの元の子（左手首）は左ひじへ、元の親（左腕）は左腕へ対応させたまま、
        # 左ひじと右ひじを入れ替えると、親の対応先「左腕」は右ひじの祖先ではなくなる
        source, mapping = _identity_case()
        swapped = []
        for s, t in mapping:
            if t == "左ひじ":
                t = "右ひじ"
            elif t == "右ひじ":
                t = "左ひじ"
            swapped.append((s, t))
        errors = collect_bone_mapping_errors(source, swapped, _spec())
        self.assertTrue(
            any(
                "ボーン「右ひじ」の親「右腕」" in e or "ボーン「左ひじ」の親「左腕」" in e
                for e in errors
            )
        )

    # {
    # 責務: [ test_parent_on_other_branch_is_reported: 親の対応先が別の枝にあるとき報告されることを確認する ]
    # 処理: [ 1: 頭を右腕へ、目を左目へ対応させる, 2: 親の対応先の誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_parent_on_other_branch_is_reported(self):
        # 元の「頭」を左目の対応先にすると、元の子「左目」は祖先関係を満たさない
        source = (
            BoneSpec(name="全ての親", parent=None),
            BoneSpec(name="頭", parent="全ての親"),
            BoneSpec(name="目", parent="頭"),
        )
        mapping = [(bone.name, bone.name) for bone in standard_bone_specs()]
        mapping = [(s, t) for s, t in mapping if s in {"全ての親"}]
        mapping += [("頭", "右腕"), ("目", "左目")]
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("ボーン「目」の親「頭」の対応先「右腕」" in e for e in errors))

    # {
    # 責務: [ test_unmapped_parent_skips_hierarchy_check: 未対応の親があるとき親子の確認を省き対応漏れだけを報告することを確認する ]
    # 処理: [ 1: 左腕の対応を除く, 2: 親子の誤りがなく必須ボーンの誤りがあることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_unmapped_parent_skips_hierarchy_check(self):
        # 元の親が未対応なら、親子の確認は行わずに対応の欠落だけを報告する
        source, mapping = _identity_case()
        without_parent = [pair for pair in mapping if pair[0] != "左腕"]
        errors = collect_bone_mapping_errors(source, without_parent, _spec())
        self.assertFalse(any("の親「左腕」" in e for e in errors))
        self.assertTrue(any("必須ボーン「左腕」" in e for e in errors))


# {
# 責務: [ ErrorAggregationTest: 誤りの全件収集と例外化を確認する ]
# フィールド: [ なし: unittestのcase状態は各testで作る ]
# }
class ErrorAggregationTest(unittest.TestCase):
    """誤りの全件収集と例外化を確認する。"""

    # {
    # 責務: [ test_validate_raises_with_all_errors: validate_bone_mappingが全ての誤りを含む例外を出すことを確認する ]
    # 処理: [ 1: 左ひじの対応を除き不明な対応を加える, 2: 例外メッセージに全ての誤りが含まれることを確認する ]
    # 引数: [ self: unittestのテストケース ]
    # 戻り値: [ None: 検証結果はassertで表す ]
    # }
    def test_validate_raises_with_all_errors(self):
        source, mapping = _identity_case()
        mapping = [pair for pair in mapping if pair[1] != "左ひじ"]
        mapping.append(("存在しない骨", "頭"))
        with self.assertRaises(ValueError) as ctx:
            validate_bone_mapping(source, mapping, _spec())
        message = str(ctx.exception)
        self.assertIn("対応元「存在しない骨」", message)
        self.assertIn("必須ボーン「左ひじ」", message)


if __name__ == "__main__":
    unittest.main()
