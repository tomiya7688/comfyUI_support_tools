"""Tests for the MMD rig/morph/physics specification data model and validation (stage 1)."""

import unittest
from dataclasses import FrozenInstanceError, replace

from src.comfyui_support_tools.shared.mmd_rig_spec import (
    ROOT_BONE_NAME,
    BoneSpec,
    IkChainSpec,
    JointSpec,
    MmdRigSpec,
    MorphSpec,
    RigidBodySpec,
    required_morph_specs,
    standard_bone_specs,
)
from src.comfyui_support_tools.shared.mmd_rig_validation import (
    collect_rig_spec_errors,
    validate_rig_spec,
)


# {
# 責務: [ _valid_spec: 全項目が正しいMMDリグ仕様の基準値を作る ]
# 処理: [ 1: 標準ボーンと必須モーフを集める, 2: 足IKと剛体・ジョイントを1組ずつ追加する, 3: MmdRigSpecを作る ]
# 引数: [ なし ]
# 戻り値: [ MmdRigSpec: 誤りを含まない基準仕様 ]
# }
def _valid_spec() -> MmdRigSpec:
    rigid = RigidBodySpec(
        name="髪",
        bone="頭",
        group=1,
        non_collision_mask=0b10,
        shape="capsule",
        size=(0.5, 1.0, 0.5),
        mass=1.0,
        linear_damping=0.5,
        angular_damping=0.5,
        restitution=0.0,
        friction=0.5,
        mode=1,
    )
    anchor = replace(rigid, name="頭部固定", mode=0, mass=0.0)
    joint = JointSpec(
        name="髪ジョイント",
        body_a="頭部固定",
        body_b="髪",
        move_min=(0.0, 0.0, 0.0),
        move_max=(0.0, 0.0, 0.0),
        rotation_min=(-0.5, -0.5, -0.5),
        rotation_max=(0.5, 0.5, 0.5),
        spring_move=(0.0, 0.0, 0.0),
        spring_rotation=(1.0, 1.0, 1.0),
    )
    ik = (
        IkChainSpec(name="左足ＩＫ", effector_bone="左足首", chain_length=2, loop_count=40),
        IkChainSpec(name="右足ＩＫ", effector_bone="右足首", chain_length=2, loop_count=40),
    )
    return MmdRigSpec(
        bones=standard_bone_specs(),
        morphs=required_morph_specs(),
        ik_chains=ik,
        rigid_bodies=(anchor, rigid),
        joints=(joint,),
    )


# {
# 責務: [ StandardDataTest: 標準データ（ボーン表・必須モーフ表）の基本性質を検証する ]
# フィールド: [ なし ]
# }
class StandardDataTest(unittest.TestCase):
    # {
    # 責務: [ test_standard_bones_have_single_root_and_unique_names: 標準ボーンの名前が一意で、ルートが1つだけであることを検証する ]
    # 処理: [ 1: 名前の一意性を確認する, 2: ルートの一覧を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_standard_bones_have_single_root_and_unique_names(self):
        bones = standard_bone_specs()
        names = [bone.name for bone in bones]
        self.assertEqual(len(names), len(set(names)))
        roots = [bone.name for bone in bones if bone.parent is None]
        self.assertEqual(roots, [ROOT_BONE_NAME])

    # {
    # 責務: [ test_required_morphs_include_blink_and_vowels: 必須モーフにまばたきとあいうえおが含まれることを検証する ]
    # 処理: [ 1: 必須モーフ名の集合を作る, 2: 必要な名前が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_required_morphs_include_blink_and_vowels(self):
        names = {morph.name for morph in required_morph_specs()}
        self.assertTrue({"まばたき", "あ", "い", "う", "え", "お"} <= names)

    # {
    # 責務: [ test_spec_is_immutable_and_converts_lists_to_tuples: 仕様が不変で、一覧がtupleへ変換されることを検証する ]
    # 処理: [ 1: listで作った仕様のボーン一覧の型を確認する, 2: 属性への再代入がFrozenInstanceErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_spec_is_immutable_and_converts_lists_to_tuples(self):
        spec = MmdRigSpec(bones=list(standard_bone_specs()))
        self.assertIsInstance(spec.bones, tuple)
        with self.assertRaises(FrozenInstanceError):
            spec.bones = ()  # type: ignore[misc]


# {
# 責務: [ ValidSpecTest: 正しい仕様が誤りなしと判定されることを検証する ]
# フィールド: [ なし ]
# }
class ValidSpecTest(unittest.TestCase):
    # {
    # 責務: [ test_valid_spec_has_no_errors: 基準仕様の誤り一覧が空であることを検証する ]
    # 処理: [ 1: 基準仕様を検証する, 2: 誤り一覧が空であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_valid_spec_has_no_errors(self):
        self.assertEqual(collect_rig_spec_errors(_valid_spec()), ())

    # {
    # 責務: [ test_validate_passes_for_valid_spec: 基準仕様がvalidate_rig_specで例外にならないことを検証する ]
    # 処理: [ 1: 基準仕様をvalidate_rig_specへ渡す ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_validate_passes_for_valid_spec(self):
        validate_rig_spec(_valid_spec())


# {
# 責務: [ BoneValidationTest: ボーン階層（重複・親・ルート・循環・必須ボーン）の誤り検出を検証する ]
# フィールド: [ なし ]
# }
class BoneValidationTest(unittest.TestCase):
    # {
    # 責務: [ _with_bones: 基準仕様のボーン一覧だけを差し替えた仕様を作る ]
    # 処理: [ 1: 基準仕様を複製する, 2: ボーン一覧を差し替える ]
    # 引数: [ bones: 差し替えるボーン一覧 ]
    # 戻り値: [ MmdRigSpec: 差し替え後の仕様 ]
    # }
    def _with_bones(self, bones: tuple[BoneSpec, ...]) -> MmdRigSpec:
        return replace(_valid_spec(), bones=bones)

    # {
    # 責務: [ test_missing_required_bone_is_reported: 必須ボーンが欠けると誤りになることを検証する ]
    # 処理: [ 1: 左ひじを除いたボーン一覧で検証する, 2: 誤りに左ひじが含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_required_bone_is_reported(self):
        bones = tuple(b for b in standard_bone_specs() if b.name != "左ひじ")
        errors = collect_rig_spec_errors(self._with_bones(bones))
        self.assertTrue(any("左ひじ" in e for e in errors))

    # {
    # 責務: [ test_duplicate_bone_name_is_reported: ボーン名の重複が誤りになることを検証する ]
    # 処理: [ 1: 既存の頭を重複追加して検証する, 2: 誤りに重複の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_bone_name_is_reported(self):
        bones = standard_bone_specs() + (BoneSpec(name="頭", parent="首"),)
        errors = collect_rig_spec_errors(self._with_bones(bones))
        self.assertTrue(any("重複" in e for e in errors))

    # {
    # 責務: [ test_unknown_parent_is_reported: 存在しない親を指すボーンが誤りになることを検証する ]
    # 処理: [ 1: 存在しない親のボーンを追加して検証する, 2: 誤りに親の名前が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_parent_is_reported(self):
        bones = standard_bone_specs() + (BoneSpec(name="飾り", parent="存在しない"),)
        errors = collect_rig_spec_errors(self._with_bones(bones))
        self.assertTrue(any("存在しない" in e for e in errors))

    # {
    # 責務: [ test_cycle_is_reported: 親子関係の循環が誤りになることを検証する ]
    # 処理: [ 1: 互いが親になる2ボーンを追加して検証する, 2: 誤りに循環の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_cycle_is_reported(self):
        bones = standard_bone_specs() + (
            BoneSpec(name="循環A", parent="循環B"),
            BoneSpec(name="循環B", parent="循環A"),
        )
        errors = collect_rig_spec_errors(self._with_bones(bones))
        self.assertTrue(any("循環" in e for e in errors))

    # {
    # 責務: [ test_second_root_is_reported: ルートが2つあると誤りになることを検証する ]
    # 処理: [ 1: 親なしのボーンを追加して検証する, 2: 誤りにルートの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_second_root_is_reported(self):
        bones = standard_bone_specs() + (BoneSpec(name="別のルート", parent=None),)
        errors = collect_rig_spec_errors(self._with_bones(bones))
        self.assertTrue(any("ルート" in e for e in errors))


# {
# 責務: [ MorphValidationTest: モーフの必須性とパネル番号の誤り検出を検証する ]
# フィールド: [ なし ]
# }
class MorphValidationTest(unittest.TestCase):
    # {
    # 責務: [ test_missing_required_morph_is_reported: 必須モーフが欠けると誤りになることを検証する ]
    # 処理: [ 1: 笑いを除いたモーフ一覧で検証する, 2: 誤りに笑いが含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_required_morph_is_reported(self):
        morphs = tuple(m for m in required_morph_specs() if m.name != "笑い")
        errors = collect_rig_spec_errors(replace(_valid_spec(), morphs=morphs))
        self.assertTrue(any("笑い" in e for e in errors))

    # {
    # 責務: [ test_invalid_panel_is_reported: 許容外のパネル番号が誤りになることを検証する ]
    # 処理: [ 1: パネル9のモーフを追加して検証する, 2: 誤りにパネルの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_panel_is_reported(self):
        morphs = required_morph_specs() + (MorphSpec(name="独自", panel=9),)
        errors = collect_rig_spec_errors(replace(_valid_spec(), morphs=morphs))
        self.assertTrue(any("パネル" in e for e in errors))

    # {
    # 責務: [ test_bool_panel_is_rejected: bool値のパネル番号が誤りになることを検証する ]
    # 処理: [ 1: パネルにTrueを指定したモーフを追加して検証する, 2: 誤りにパネルの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bool_panel_is_rejected(self):
        morphs = required_morph_specs() + (MorphSpec(name="独自", panel=True),)
        errors = collect_rig_spec_errors(replace(_valid_spec(), morphs=morphs))
        self.assertTrue(any("パネル" in e for e in errors))


# {
# 責務: [ IkValidationTest: IKチェーンの必須性・末端ボーン・反復設定の誤り検出を検証する ]
# フィールド: [ なし ]
# }
class IkValidationTest(unittest.TestCase):
    # {
    # 責務: [ test_missing_required_ik_is_reported: 必須IKが欠けると誤りになることを検証する ]
    # 処理: [ 1: 左足ＩＫだけのIK一覧で検証する, 2: 誤りに右足ＩＫが含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_required_ik_is_reported(self):
        ik = (IkChainSpec(name="左足ＩＫ", effector_bone="左足首", chain_length=2, loop_count=40),)
        errors = collect_rig_spec_errors(replace(_valid_spec(), ik_chains=ik))
        self.assertTrue(any("右足ＩＫ" in e for e in errors))

    # {
    # 責務: [ test_unknown_effector_is_reported: 存在しない末端ボーンが誤りになることを検証する ]
    # 処理: [ 1: 存在しない末端ボーンのIKを含めて検証する, 2: 誤りに末端ボーン名が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_effector_is_reported(self):
        ik = (
            IkChainSpec(name="左足ＩＫ", effector_bone="無い骨", chain_length=2, loop_count=40),
            IkChainSpec(name="右足ＩＫ", effector_bone="右足首", chain_length=2, loop_count=40),
        )
        errors = collect_rig_spec_errors(replace(_valid_spec(), ik_chains=ik))
        self.assertTrue(any("無い骨" in e for e in errors))

    # {
    # 責務: [ test_zero_chain_length_and_loop_are_reported: チェーン長と反復回数が0だと誤りになることを検証する ]
    # 処理: [ 1: 両方0のIKを含めて検証する, 2: 誤りにチェーン長と反復回数の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_zero_chain_length_and_loop_are_reported(self):
        ik = (
            IkChainSpec(name="左足ＩＫ", effector_bone="左足首", chain_length=0, loop_count=0),
            IkChainSpec(name="右足ＩＫ", effector_bone="右足首", chain_length=2, loop_count=40),
        )
        errors = collect_rig_spec_errors(replace(_valid_spec(), ik_chains=ik))
        self.assertTrue(any("チェーン長" in e for e in errors))
        self.assertTrue(any("反復回数" in e for e in errors))


# {
# 責務: [ RigidBodyValidationTest: 剛体の参照・衝突設定・物理パラメータの範囲検証を確認する ]
# フィールド: [ なし ]
# }
class RigidBodyValidationTest(unittest.TestCase):
    # {
    # 責務: [ _with_rigid: 基準仕様の2つ目の剛体だけを差し替えた仕様を作る ]
    # 処理: [ 1: 基準剛体の項目を指定値で差し替える, 2: 基準仕様の剛体一覧を入れ替えた仕様を作る ]
    # 引数: [ changes: 差し替える項目と値 ]
    # 戻り値: [ MmdRigSpec: 差し替え後の仕様 ]
    # }
    def _with_rigid(self, **changes) -> MmdRigSpec:
        base = _valid_spec()
        body = replace(base.rigid_bodies[1], **changes)
        return replace(base, rigid_bodies=(base.rigid_bodies[0], body))

    # {
    # 責務: [ test_unknown_bone_is_reported: 存在しない追従ボーンが誤りになることを検証する ]
    # 処理: [ 1: 追従ボーンを存在しない名前にして検証する, 2: 誤りにボーン名が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_bone_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(bone="存在しない骨"))
        self.assertTrue(any("存在しない骨" in e for e in errors))

    # {
    # 責務: [ test_group_out_of_range_is_reported: 衝突グループが範囲外だと誤りになることを検証する ]
    # 処理: [ 1: グループを16にして検証する, 2: 誤りに衝突グループの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_group_out_of_range_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(group=16))
        self.assertTrue(any("衝突グループ" in e for e in errors))

    # {
    # 責務: [ test_mask_out_of_range_is_reported: 非衝突マスクが範囲外だと誤りになることを検証する ]
    # 処理: [ 1: マスクを0x10000にして検証する, 2: 誤りに非衝突マスクの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_mask_out_of_range_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(non_collision_mask=0x10000))
        self.assertTrue(any("非衝突マスク" in e for e in errors))

    # {
    # 責務: [ test_unknown_shape_and_mode_are_reported: 許容外の形状とモードが誤りになることを検証する ]
    # 処理: [ 1: 形状cone・モード3で検証する, 2: 誤りに形状とモードの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_shape_and_mode_are_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(shape="cone", mode=3))
        self.assertTrue(any("形状" in e for e in errors))
        self.assertTrue(any("モード" in e for e in errors))

    # {
    # 責務: [ test_bool_mode_is_reported: 剛体のモードにboolを指定すると誤りになることを検証する ]
    # 処理: [ 1: モードをTrueとFalseにしてそれぞれ検証する, 2: 誤りにモードの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bool_mode_is_reported(self):
        for value in (True, False):
            with self.subTest(mode=value):
                errors = collect_rig_spec_errors(self._with_rigid(mode=value))
                self.assertTrue(any("モード" in e for e in errors))

    # {
    # 責務: [ test_non_positive_size_is_reported: 寸法に0以下があると誤りになることを検証する ]
    # 処理: [ 1: 寸法のy成分を0にして検証する, 2: 誤りに寸法の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_positive_size_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(size=(0.5, 0.0, 0.5)))
        self.assertTrue(any("寸法" in e for e in errors))

    # {
    # 責務: [ test_size_with_wrong_length_is_reported: 寸法が3要素でないと誤りになることを検証する ]
    # 処理: [ 1: 2要素の寸法で検証する, 2: 誤りに3要素の指定の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_size_with_wrong_length_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(size=(0.5, 0.5)))
        self.assertTrue(any("3要素" in e for e in errors))

    # {
    # 責務: [ test_damping_out_of_unit_range_is_reported: 減衰が0〜1の外だと誤りになることを検証する ]
    # 処理: [ 1: 移動減衰を1.5にして検証する, 2: 誤りに移動減衰の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_damping_out_of_unit_range_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(linear_damping=1.5))
        self.assertTrue(any("移動減衰" in e for e in errors))

    # {
    # 責務: [ test_negative_mass_is_reported: 負の質量が誤りになることを検証する ]
    # 処理: [ 1: 質量を-1.0にして検証する, 2: 誤りに質量の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_negative_mass_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(mass=-1.0))
        self.assertTrue(any("質量" in e for e in errors))

    # {
    # 責務: [ test_nan_mass_is_reported: NaNの質量が誤りになることを検証する ]
    # 処理: [ 1: 質量をNaNにして検証する, 2: 誤りに質量の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_nan_mass_is_reported(self):
        errors = collect_rig_spec_errors(self._with_rigid(mass=float("nan")))
        self.assertTrue(any("質量" in e for e in errors))


# {
# 責務: [ JointValidationTest: ジョイントの接続先・可動範囲・ばね係数の誤り検出を検証する ]
# フィールド: [ なし ]
# }
class JointValidationTest(unittest.TestCase):
    # {
    # 責務: [ _with_joint: 基準仕様のジョイントだけを差し替えた仕様を作る ]
    # 処理: [ 1: 基準ジョイントの項目を指定値で差し替える, 2: ジョイント一覧を入れ替えた仕様を作る ]
    # 引数: [ changes: 差し替える項目と値 ]
    # 戻り値: [ MmdRigSpec: 差し替え後の仕様 ]
    # }
    def _with_joint(self, **changes) -> MmdRigSpec:
        joint = replace(_valid_spec().joints[0], **changes)
        return replace(_valid_spec(), joints=(joint,))

    # {
    # 責務: [ test_unknown_body_is_reported: 存在しない接続先剛体が誤りになることを検証する ]
    # 処理: [ 1: 接続先を存在しない剛体名にして検証する, 2: 誤りに剛体名が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_body_is_reported(self):
        errors = collect_rig_spec_errors(self._with_joint(body_b="無い剛体"))
        self.assertTrue(any("無い剛体" in e for e in errors))

    # {
    # 責務: [ test_min_greater_than_max_is_reported: 回転の下限が上限を超えると誤りになることを検証する ]
    # 処理: [ 1: x軸の回転下限を0.6にして検証する, 2: 誤りに回転下限の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_min_greater_than_max_is_reported(self):
        errors = collect_rig_spec_errors(self._with_joint(rotation_min=(0.6, 0.0, 0.0)))
        self.assertTrue(any("回転下限" in e for e in errors))

    # {
    # 責務: [ test_negative_spring_is_reported: 負の移動ばねが誤りになることを検証する ]
    # 処理: [ 1: 移動ばねのx成分を-1.0にして検証する, 2: 誤りに移動ばねの内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_negative_spring_is_reported(self):
        errors = collect_rig_spec_errors(self._with_joint(spring_move=(-1.0, 0.0, 0.0)))
        self.assertTrue(any("移動ばね" in e for e in errors))

    # {
    # 責務: [ test_non_finite_limit_is_reported: 無限大の上限が誤りになることを検証する ]
    # 処理: [ 1: 移動上限のx成分を無限大にして検証する, 2: 誤りに有限な実数の内容が含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_finite_limit_is_reported(self):
        errors = collect_rig_spec_errors(self._with_joint(move_max=(float("inf"), 0.0, 0.0)))
        self.assertTrue(any("有限な実数" in e for e in errors))

    # {
    # 責務: [ test_both_invalid_limits_are_reported: 上下限が両方不正なとき両方の誤りが収集されることを検証する ]
    # 処理: [ 1: 移動下限のx成分をNaN、移動上限のx成分を無限大にして検証する, 2: 誤りに移動下限と移動上限の内容がそれぞれ含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_both_invalid_limits_are_reported(self):
        errors = collect_rig_spec_errors(
            self._with_joint(move_min=(float("nan"), 0.0, 0.0), move_max=(float("inf"), 0.0, 0.0))
        )
        self.assertTrue(any("移動下限" in e and "有限な実数" in e for e in errors))
        self.assertTrue(any("移動上限" in e and "有限な実数" in e for e in errors))


# {
# 責務: [ ErrorAggregationTest: 誤りが全件まとめて例外に含まれることを検証する ]
# フィールド: [ なし ]
# }
class ErrorAggregationTest(unittest.TestCase):
    # {
    # 責務: [ test_validate_raises_with_all_errors: 複数の誤りがValueErrorの本文に全件含まれることを検証する ]
    # 処理: [ 1: モーフを空にし、ジョイントの接続先を不正にして検証する, 2: 例外本文に両方の誤りが含まれるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_validate_raises_with_all_errors(self):
        spec = replace(_valid_spec(), morphs=())
        spec = replace(spec, joints=(replace(spec.joints[0], body_b="無い剛体"),))
        with self.assertRaises(ValueError) as ctx:
            validate_rig_spec(spec)
        message = str(ctx.exception)
        self.assertIn("笑い", message)
        self.assertIn("無い剛体", message)


if __name__ == "__main__":
    unittest.main()
