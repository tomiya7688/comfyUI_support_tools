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


class ValidMappingTest(unittest.TestCase):
    """正しい対応がエラーなく通ることを確認する。"""

    def test_identity_mapping_has_no_errors(self):
        source, mapping = _identity_case()
        self.assertEqual(collect_bone_mapping_errors(source, mapping, _spec()), ())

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

    def test_extra_unmapped_source_bone_is_allowed(self):
        # 対応しない余分な元ボーン（例: 装飾用）は誤りではない
        source, mapping = _identity_case()
        extra = source + (BoneSpec(name="飾り", parent="頭"),)
        self.assertEqual(collect_bone_mapping_errors(extra, mapping, _spec()), ())

    def test_validate_passes_for_valid_mapping(self):
        source, mapping = _identity_case()
        validate_bone_mapping(source, mapping, _spec())


class CoverageTest(unittest.TestCase):
    """必須の標準ボーンへの対応の有無を確認する。"""

    def test_unmapped_required_bone_is_reported(self):
        source, mapping = _identity_case()
        without_elbow = [pair for pair in mapping if pair[1] != "左ひじ"]
        errors = collect_bone_mapping_errors(source, without_elbow, _spec())
        self.assertTrue(any("必須ボーン「左ひじ」" in e for e in errors))

    def test_empty_mapping_reports_every_required_bone(self):
        source, _ = _identity_case()
        errors = collect_bone_mapping_errors(source, [], _spec())
        self.assertEqual(len(errors), len(standard_bone_specs()))


class NameValidationTest(unittest.TestCase):
    """対応の名前（元・先）の存在と重複を確認する。"""

    def test_unknown_source_name_is_reported(self):
        source, mapping = _identity_case()
        mapping.append(("存在しない骨", "頭"))
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("対応元「存在しない骨」" in e for e in errors))

    def test_unknown_target_name_is_reported(self):
        source, mapping = _identity_case()
        mapping = [(s, "未知の骨" if t == "頭" else t) for s, t in mapping]
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("対応先「未知の骨」" in e for e in errors))

    def test_duplicate_source_mapping_is_reported(self):
        source, mapping = _identity_case()
        mapping.append(("頭", "左目"))
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("対応元「頭」への対応が重複" in e for e in errors))

    def test_duplicate_target_mapping_is_reported(self):
        source, mapping = _identity_case()
        mapping = [(s, "頭" if t == "右目" else t) for s, t in mapping]
        errors = collect_bone_mapping_errors(source, mapping, _spec())
        self.assertTrue(any("MMDボーン「頭」への対応が" in e for e in errors))

    def test_duplicate_source_bone_name_is_reported(self):
        source, mapping = _identity_case()
        errors = collect_bone_mapping_errors(source + (source[1],), mapping, _spec())
        self.assertTrue(any("元モデルのボーン名が重複" in e for e in errors))


class HierarchyValidationTest(unittest.TestCase):
    """対応済みの親子関係が、MMD仕様の祖先関係を保つかを確認する。"""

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
        self.assertTrue(any("ボーン「右ひじ」の親「右腕」" in e or "ボーン「左ひじ」の親「左腕」" in e for e in errors))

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

    def test_unmapped_parent_skips_hierarchy_check(self):
        # 元の親が未対応なら、親子の確認は行わずに対応の欠落だけを報告する
        source, mapping = _identity_case()
        without_parent = [pair for pair in mapping if pair[0] != "左腕"]
        errors = collect_bone_mapping_errors(source, without_parent, _spec())
        self.assertFalse(any("の親「左腕」" in e for e in errors))
        self.assertTrue(any("必須ボーン「左腕」" in e for e in errors))


class ErrorAggregationTest(unittest.TestCase):
    """誤りの全件収集と例外化を確認する。"""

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
