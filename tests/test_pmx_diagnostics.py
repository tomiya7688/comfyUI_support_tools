"""Tests for the PMX internal-data diagnosis (rig, weight, morph, physics)."""

import copy
import dataclasses
import math
import unittest

from src.comfyui_support_tools.shared.pmx_diagnostics import (
    Category,
    DiagnosisOptions,
    DiagnosisReport,
    Finding,
    Severity,
    diagnose_pmx_model,
)
from src.comfyui_support_tools.shared.pmx_model import (
    PmxBone,
    PmxIk,
    PmxJoint,
    PmxModel,
    PmxMorph,
    PmxRigidBody,
    PmxVertex,
    PmxVertexOffset,
    PmxWeight,
)


# {
# 責務: [ _valid_model: 診断で問題が出ない正常なPMXの内部データを作る ]
# 処理: [ 1: 必須ボーンを含む階層を作る, 2: ウェイト合計が1の頂点を作る, 3: 正常なIK・モーフ・剛体・ジョイントを作る ]
# 引数: [ なし ]
# 戻り値: [ model: 正常なPmxModel ]
# }
def _valid_model() -> PmxModel:
    bones = (
        PmxBone("センター", None),
        PmxBone("上半身", 0),
        PmxBone("頭", 1),
        PmxBone("左腕", 1),
        PmxBone("右腕", 1),
        PmxBone("左足", 0),
        PmxBone("右足", 0),
    )
    vertices = (
        PmxVertex((PmxWeight(1, 1.0),)),
        PmxVertex((PmxWeight(3, 0.5), PmxWeight(4, 0.5))),
        PmxVertex((PmxWeight(5, 0.25), PmxWeight(6, 0.75))),
    )
    iks = (
        PmxIk(bone_index=6, target_index=5, loop_count=40, angle_limit=0.5, link_bone_indices=(5,)),
    )
    morphs = (PmxMorph("微笑", (PmxVertexOffset(0, (0.1, 0.0, 0.0)),)),)
    rigid_bodies = (
        PmxRigidBody(
            "髪",
            bone_index=2,
            group=1,
            shape_type=2,
            size=(0.5, 1.0, 0.5),
            mass=1.0,
            linear_damping=0.5,
            angular_damping=0.5,
            mode=1,
        ),
        PmxRigidBody(
            "髪先", bone_index=2, group=1, shape_type=0, size=(0.3, 0.3, 0.3), mass=0.5, mode=1
        ),
    )
    joints = (PmxJoint("髪ジョイント", 0, 1, spring_position=(10.0, 10.0, 10.0)),)
    return PmxModel(
        bones=bones,
        vertices=vertices,
        iks=iks,
        morphs=morphs,
        rigid_bodies=rigid_bodies,
        joints=joints,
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
# 責務: [ _replace_model: 正常モデルの一部を差し替えたモデルを作る ]
# 処理: [ 1: 指定した項目だけを差し替える ]
# 引数: [ base: 元のPmxModel, changes: 差し替える項目 ]
# 戻り値: [ model: 差し替え後のPmxModel ]
# }
def _replace_model(base: PmxModel, **changes: object) -> PmxModel:
    values = {
        "bones": base.bones,
        "vertices": base.vertices,
        "iks": base.iks,
        "morphs": base.morphs,
        "rigid_bodies": base.rigid_bodies,
        "joints": base.joints,
    }
    values.update(changes)
    return PmxModel(**values)


# {
# 責務: [ PmxDiagnosticsTest: 既存PMX診断の正常・異常ケースを検証する ]
# フィールド: [ なし ]
# }
class PmxDiagnosticsTest(unittest.TestCase):
    # {
    # 責務: [ test_normal_model_has_no_findings: 正常なモデルは問題0件になることを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_normal_model_has_no_findings(self) -> None:
        report = diagnose_pmx_model(_valid_model())
        self.assertEqual(report.findings, ())
        self.assertFalse(report.has_errors)

    # {
    # 責務: [ test_empty_model_has_no_findings: 空のモデルでは例外にならず問題0件になることを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_model_has_no_findings(self) -> None:
        options = DiagnosisOptions(required_bone_names=())
        self.assertEqual(diagnose_pmx_model(PmxModel(), options).findings, ())

    # {
    # 責務: [ test_duplicate_bone_name_is_detected: 重複ボーン名を2件目以降の位置で検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_bone_name_is_detected(self) -> None:
        model = _valid_model()
        bones = (*model.bones, PmxBone("頭", 0))
        report = diagnose_pmx_model(_replace_model(model, bones=bones))
        duplicates = [f for f in report.findings if f.code == "RIG_BONE_NAME_DUPLICATE"]
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(duplicates[0].target_index, len(bones) - 1)
        self.assertEqual(duplicates[0].severity, Severity.ERROR)

    # {
    # 責務: [ test_missing_required_bone_is_detected: 必須ボーンが無い場合に欠落を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_required_bone_is_detected(self) -> None:
        model = _valid_model()
        bones = tuple(b for b in model.bones if b.name != "左足")
        report = diagnose_pmx_model(_replace_model(model, bones=bones))
        self.assertIn("RIG_REQUIRED_BONE_MISSING", _codes(report))

    # {
    # 責務: [ test_required_bone_names_are_configurable: 必須ボーン名をオプションで差し替えられることを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_required_bone_names_are_configurable(self) -> None:
        options = DiagnosisOptions(required_bone_names=("存在しないボーン",))
        report = diagnose_pmx_model(_valid_model(), options)
        self.assertEqual(_codes(report), ["RIG_REQUIRED_BONE_MISSING"])

    # {
    # 責務: [ test_invalid_parent_index_is_detected: 範囲外と自己参照の親indexを検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_parent_index_is_detected(self) -> None:
        model = _valid_model()
        bones = list(model.bones)
        bones[2] = PmxBone("頭", 99)
        bones[3] = PmxBone("左腕", 3)
        report = diagnose_pmx_model(_replace_model(model, bones=tuple(bones)))
        invalid = [f.target_index for f in report.findings if f.code == "RIG_PARENT_INVALID"]
        self.assertEqual(invalid, [2, 3])

    # {
    # 責務: [ test_hierarchy_cycle_is_detected: 親子関係の循環を検出し、循環しない親子は対象にしないことを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_hierarchy_cycle_is_detected(self) -> None:
        model = _valid_model()
        bones = list(model.bones)
        # 上半身(1)と頭(2)が互いを親にする循環
        bones[1] = PmxBone("上半身", 2)
        report = diagnose_pmx_model(_replace_model(model, bones=tuple(bones)))
        cycles = [f.target_index for f in report.findings if f.code == "RIG_HIERARCHY_CYCLE"]
        self.assertEqual(cycles, [1, 2])
        self.assertNotIn(0, cycles)

    # {
    # 責務: [ test_ik_invalid_references_are_detected: IKの範囲外参照と空リンクを検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ik_invalid_references_are_detected(self) -> None:
        bad_iks = (
            PmxIk(
                bone_index=99,
                target_index=5,
                loop_count=10,
                angle_limit=0.5,
                link_bone_indices=(5,),
            ),
            PmxIk(
                bone_index=6,
                target_index=-1,
                loop_count=10,
                angle_limit=0.5,
                link_bone_indices=(5,),
            ),
            PmxIk(
                bone_index=6, target_index=5, loop_count=10, angle_limit=0.5, link_bone_indices=()
            ),
            PmxIk(
                bone_index=6,
                target_index=5,
                loop_count=10,
                angle_limit=0.5,
                link_bone_indices=(5, 42),
            ),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), iks=bad_iks))
        codes = _codes(report)
        self.assertIn("RIG_IK_BONE_INVALID", codes)
        self.assertIn("RIG_IK_TARGET_INVALID", codes)
        self.assertIn("RIG_IK_EMPTY_LINKS", codes)
        self.assertIn("RIG_IK_LINK_INVALID", codes)

    # {
    # 責務: [ test_ik_loop_and_angle_limit_are_checked: IKの反復回数と角度制限の許容範囲を確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ik_loop_and_angle_limit_are_checked(self) -> None:
        bad_iks = (
            PmxIk(
                bone_index=6, target_index=5, loop_count=0, angle_limit=0.5, link_bone_indices=(5,)
            ),
            PmxIk(
                bone_index=6,
                target_index=5,
                loop_count=101,
                angle_limit=0.5,
                link_bone_indices=(5,),
            ),
            PmxIk(
                bone_index=6,
                target_index=5,
                loop_count=10,
                angle_limit=-0.1,
                link_bone_indices=(5,),
            ),
            PmxIk(
                bone_index=6,
                target_index=5,
                loop_count=10,
                angle_limit=math.nan,
                link_bone_indices=(5,),
            ),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), iks=bad_iks))
        codes = _codes(report)
        self.assertEqual(codes.count("RIG_IK_LOOP_COUNT_INVALID"), 2)
        self.assertEqual(codes.count("RIG_IK_ANGLE_LIMIT_INVALID"), 2)

    # {
    # 責務: [ test_unweighted_vertex_is_detected: ウェイト未設定と合計0の頂点を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unweighted_vertex_is_detected(self) -> None:
        model = _valid_model()
        vertices = (*model.vertices, PmxVertex(()), PmxVertex((PmxWeight(1, 0.0),)))
        report = diagnose_pmx_model(_replace_model(model, vertices=vertices))
        unweighted = [f.target_index for f in report.findings if f.code == "WEIGHT_UNWEIGHTED"]
        self.assertEqual(unweighted, [3, 4])
        self.assertTrue(report.has_errors)

    # {
    # 責務: [ test_too_many_influences_is_detected: 影響ボーン数が上限を超える頂点を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_too_many_influences_is_detected(self) -> None:
        five = tuple(PmxWeight(i, 0.2) for i in range(5))
        model = _replace_model(_valid_model(), vertices=(PmxVertex(five),))
        report = diagnose_pmx_model(model)
        self.assertIn("WEIGHT_TOO_MANY_INFLUENCES", _codes(report))

    # {
    # 責務: [ test_weight_bone_index_invalid_is_detected: ウェイトの範囲外ボーン参照を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weight_bone_index_invalid_is_detected(self) -> None:
        model = _replace_model(_valid_model(), vertices=(PmxVertex((PmxWeight(-1, 1.0),)),))
        report = diagnose_pmx_model(model)
        self.assertEqual(_codes(report), ["WEIGHT_BONE_INDEX_INVALID"])

    # {
    # 責務: [ test_weight_value_invalid_is_detected: 負・1超・NaNのウェイト値を検出し、合計判定を省略することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weight_value_invalid_is_detected(self) -> None:
        vertices = (
            PmxVertex((PmxWeight(1, -0.5), PmxWeight(2, 1.5))),
            PmxVertex((PmxWeight(1, math.nan),)),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), vertices=vertices))
        self.assertEqual(_codes(report).count("WEIGHT_VALUE_INVALID"), 3)
        self.assertNotIn("WEIGHT_SUM_MISMATCH", _codes(report))

    # {
    # 責務: [ test_weight_sum_mismatch_is_warning: ウェイト合計が1からずれた頂点を警告として検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weight_sum_mismatch_is_warning(self) -> None:
        model = _replace_model(
            _valid_model(), vertices=(PmxVertex((PmxWeight(1, 0.5), PmxWeight(2, 0.2))),)
        )
        report = diagnose_pmx_model(model)
        self.assertEqual(_codes(report), ["WEIGHT_SUM_MISMATCH"])
        self.assertEqual(report.findings[0].severity, Severity.WARNING)
        self.assertFalse(report.has_errors)

    # {
    # 責務: [ test_duplicate_bone_in_vertex_is_warning: 同一頂点で同じボーンが重複する場合に警告することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_bone_in_vertex_is_warning(self) -> None:
        model = _replace_model(
            _valid_model(), vertices=(PmxVertex((PmxWeight(1, 0.5), PmxWeight(1, 0.5))),)
        )
        report = diagnose_pmx_model(model)
        self.assertEqual(_codes(report), ["WEIGHT_DUPLICATE_BONE"])
        self.assertEqual(report.findings[0].severity, Severity.WARNING)

    # {
    # 責務: [ test_morph_vertex_index_invalid_is_detected: モーフの範囲外頂点参照を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_morph_vertex_index_invalid_is_detected(self) -> None:
        morphs = (PmxMorph("壊れ", (PmxVertexOffset(999, (0.0, 0.0, 0.0)),)),)
        report = diagnose_pmx_model(_replace_model(_valid_model(), morphs=morphs))
        self.assertEqual(_codes(report), ["MORPH_VERTEX_INDEX_INVALID"])

    # {
    # 責務: [ test_morph_explosion_is_detected: 移動量が上限を超えるモーフを検出し、上限内は検出しないことを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_morph_explosion_is_detected(self) -> None:
        morphs = (
            PmxMorph("爆発", (PmxVertexOffset(0, (300.0, 0.0, 0.0)),)),
            PmxMorph("範囲内", (PmxVertexOffset(0, (99.0, 0.0, 0.0)),)),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), morphs=morphs))
        self.assertEqual(_codes(report), ["MORPH_OFFSET_EXPLOSION"])
        self.assertEqual(report.findings[0].target_index, 0)

    # {
    # 責務: [ test_morph_offset_non_finite_is_detected: 非有限値と次元不正の移動量を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_morph_offset_non_finite_is_detected(self) -> None:
        morphs = (
            PmxMorph("NaN", (PmxVertexOffset(0, (math.nan, 0.0, 0.0)),)),
            PmxMorph("次元", (PmxVertexOffset(0, (1.0, 2.0)),)),  # type: ignore[arg-type]
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), morphs=morphs))
        self.assertEqual(_codes(report), ["MORPH_OFFSET_INVALID", "MORPH_OFFSET_INVALID"])

    # {
    # 責務: [ test_morph_name_duplicate_and_empty_are_reported: モーフ名の重複と空モーフを報告することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_morph_name_duplicate_and_empty_are_reported(self) -> None:
        morphs = (PmxMorph("笑顔"), PmxMorph("笑顔"))
        report = diagnose_pmx_model(_replace_model(_valid_model(), morphs=morphs))
        self.assertEqual(_codes(report), ["MORPH_EMPTY", "MORPH_NAME_DUPLICATE", "MORPH_EMPTY"])
        self.assertEqual(report.count(Severity.INFO), 2)
        self.assertFalse(report.has_errors)

    # {
    # 責務: [ test_rigid_body_invalid_values_are_detected: 剛体の参照・形状・質量・寸法・減衰の不正を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rigid_body_invalid_values_are_detected(self) -> None:
        bodies = (
            PmxRigidBody("参照", bone_index=99),
            PmxRigidBody("群", group=16),
            PmxRigidBody("形状", shape_type=7),
            PmxRigidBody("演算", mode=5),
            PmxRigidBody("質量", mass=-1.0),
            PmxRigidBody("寸法", shape_type=1, size=(1.0, 0.0, 1.0)),
            PmxRigidBody("減衰", linear_damping=1.5),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), rigid_bodies=bodies))
        self.assertEqual(
            _codes(report),
            [
                "PHYSICS_RIGID_BONE_INVALID",
                "PHYSICS_RIGID_GROUP_INVALID",
                "PHYSICS_RIGID_SHAPE_INVALID",
                "PHYSICS_RIGID_MODE_INVALID",
                "PHYSICS_RIGID_MASS_INVALID",
                "PHYSICS_RIGID_SIZE_INVALID",
                "PHYSICS_RIGID_DAMPING_INVALID",
            ],
        )
        self.assertEqual([f.target_index for f in report.findings], list(range(7)))

    # {
    # 責務: [ test_rigid_body_non_collision_mask_out_of_range_is_detected: 剛体の非衝突マスクが範囲外・非整数の時に検出することを確認する ]
    # 処理: [ 1: 範囲外・非整数・bool の非衝突マスクを持つ剛体を作る, 2: 診断を実行する, 3: 各剛体が指摘されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rigid_body_non_collision_mask_out_of_range_is_detected(self) -> None:
        bodies = (
            PmxRigidBody("範囲外", non_collision_mask=65536),
            PmxRigidBody("負数", non_collision_mask=-1),
            PmxRigidBody("小数", non_collision_mask=1.5),
            PmxRigidBody("真偽", non_collision_mask=True),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), rigid_bodies=bodies))
        self.assertEqual(_codes(report), ["PHYSICS_RIGID_NON_COLLISION_INVALID"] * 4)
        self.assertEqual([f.target_index for f in report.findings], [0, 1, 2, 3])

    # {
    # 責務: [ test_rigid_body_non_collision_mask_valid_range_is_accepted: 非衝突マスクの有効範囲の両端が指摘されないことを確認する ]
    # 処理: [ 1: 0と65535の非衝突マスクを持つ剛体を作る, 2: 診断を実行する, 3: 非衝突マスクの指摘が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rigid_body_non_collision_mask_valid_range_is_accepted(self) -> None:
        bodies = (
            PmxRigidBody("下限", non_collision_mask=0),
            PmxRigidBody("上限", non_collision_mask=65535),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), rigid_bodies=bodies))
        self.assertNotIn("PHYSICS_RIGID_NON_COLLISION_INVALID", _codes(report))

    # {
    # 責務: [ test_rigid_body_restitution_and_friction_non_finite_are_detected: 剛体の反発係数・摩擦係数の非有限値を検出することを確認する ]
    # 処理: [ 1: 反発係数NaNと摩擦係数infの剛体を作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rigid_body_restitution_and_friction_non_finite_are_detected(self) -> None:
        bodies = (
            PmxRigidBody("反発", restitution=math.nan),
            PmxRigidBody("摩擦", friction=math.inf),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), rigid_bodies=bodies))
        self.assertEqual(
            _codes(report),
            [
                "PHYSICS_RIGID_RESTITUTION_INVALID",
                "PHYSICS_RIGID_FRICTION_INVALID",
            ],
        )
        self.assertEqual([f.target_index for f in report.findings], [0, 1])

    # {
    # 責務: [ test_rigid_body_sphere_uses_only_first_size_component: 球は size[0] のみで寸法を判定することを確認する ]
    # 処理: [ 1: size[1] と size[2] が0の有効な球を作る, 2: 診断を実行する, 3: 寸法の問題が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rigid_body_sphere_uses_only_first_size_component(self) -> None:
        bodies = (PmxRigidBody("球", shape_type=0, size=(1.0, 0.0, 0.0)),)
        report = diagnose_pmx_model(_replace_model(_valid_model(), rigid_bodies=bodies))
        self.assertNotIn("PHYSICS_RIGID_SIZE_INVALID", _codes(report))

    # {
    # 責務: [ test_rigid_body_capsule_uses_only_radius_and_height: カプセルは size[0] と size[1] のみで寸法を判定することを確認する ]
    # 処理: [ 1: size[2] が0の有効なカプセルを作る, 2: 診断を実行する, 3: 寸法の問題が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rigid_body_capsule_uses_only_radius_and_height(self) -> None:
        bodies = (PmxRigidBody("カプセル", shape_type=2, size=(1.0, 2.0, 0.0)),)
        report = diagnose_pmx_model(_replace_model(_valid_model(), rigid_bodies=bodies))
        self.assertNotIn("PHYSICS_RIGID_SIZE_INVALID", _codes(report))

    # {
    # 責務: [ test_joint_invalid_values_are_detected: ジョイントの剛体参照・可動域・ばね定数の不正を検出することを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_joint_invalid_values_are_detected(self) -> None:
        joints = (
            PmxJoint("参照", rigid_a_index=0, rigid_b_index=9),
            PmxJoint("同一", rigid_a_index=0, rigid_b_index=0),
            PmxJoint("反転", 0, 1, position_min=(1.0, 0.0, 0.0), position_max=(0.0, 0.0, 0.0)),
            PmxJoint("ばね負", 0, 1, spring_rotation=(-1.0, 0.0, 0.0)),
            PmxJoint("ばね過大", 0, 1, spring_position=(5000.0, 0.0, 0.0)),
        )
        report = diagnose_pmx_model(_replace_model(_valid_model(), joints=joints))
        self.assertEqual(
            _codes(report),
            [
                "PHYSICS_JOINT_BODY_INVALID",
                "PHYSICS_JOINT_SAME_BODY",
                "PHYSICS_JOINT_LIMIT_INVERTED",
                "PHYSICS_JOINT_SPRING_INVALID",
                "PHYSICS_SPRING_EXCESSIVE",
            ],
        )
        self.assertEqual(report.findings[1].severity, Severity.WARNING)

    # {
    # 責務: [ test_options_override_thresholds: 閾値オプションで判定が変わることを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_options_override_thresholds(self) -> None:
        options = DiagnosisOptions(max_influences=2, max_morph_offset=10.0)
        model = _replace_model(
            _valid_model(),
            vertices=(PmxVertex(tuple(PmxWeight(i, 1 / 3) for i in range(3))),),
            morphs=(PmxMorph("大", (PmxVertexOffset(0, (20.0, 0.0, 0.0)),)),),
        )
        codes = _codes(diagnose_pmx_model(model, options))
        self.assertIn("WEIGHT_TOO_MANY_INFLUENCES", codes)
        self.assertIn("MORPH_OFFSET_EXPLOSION", codes)

    # {
    # 責務: [ test_report_queries_filter_findings: 報告の集計・対象領域での絞り込みを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_report_queries_filter_findings(self) -> None:
        model = _replace_model(_valid_model(), vertices=(PmxVertex(()),), morphs=(PmxMorph("空"),))
        report = diagnose_pmx_model(model)
        self.assertEqual(len(report.by_category(Category.WEIGHT)), 1)
        self.assertEqual(report.count(Severity.ERROR), 1)
        self.assertEqual(report.count(Severity.INFO), 1)
        self.assertEqual(report.by_category(Category.PHYSICS), ())

    # {
    # {
    # 責務: [ test_input_model_is_not_modified: 診断が入力モデルを変更しないことを確認する ]
    # 処理: [ 1: 問題を含む入力モデルを作り診断前の複製を取る, 2: 診断を実行して問題が検出されることを確認する, 3: 診断後の入力モデルが複製と一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_input_model_is_not_modified(self) -> None:
        morphs = (PmxMorph("爆発", (PmxVertexOffset(0, (300.0, 0.0, 0.0)),)),)
        model = _replace_model(_valid_model(), morphs=morphs)
        snapshot = copy.deepcopy(model)
        report = diagnose_pmx_model(model)
        # 誤りを含む経路（エラー検出）も通ったことを確認し、そのうえで入力が変化していないことを見る
        self.assertTrue(report.has_errors)
        self.assertEqual(model, snapshot)
        self.assertEqual(model.morphs, snapshot.morphs)

    # {
    # 責務: [ test_huge_integer_values_are_reported_without_exception: 浮動小数点に変換できない巨大な整数が例外にならず不正として報告されることを確認する ]
    # 処理: [ 1: 各項目に10の400乗の整数を入れた入力を作る, 2: 各入力で診断を実行する, 3: 期待する問題識別子が検出されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_huge_integer_values_are_reported_without_exception(self) -> None:
        huge = 10**400
        base = _valid_model()
        body = base.rigid_bodies[0]
        joint = base.joints[0]
        ik = base.iks[0]
        cases = (
            (
                "ウェイト",
                _replace_model(base, vertices=(PmxVertex((PmxWeight(1, huge),)),)),
                "WEIGHT_VALUE_INVALID",
            ),
            (
                "モーフ移動量",
                _replace_model(
                    base, morphs=(PmxMorph("巨大", (PmxVertexOffset(0, (10**200, 0.0, 0.0)),)),)
                ),
                "MORPH_OFFSET_EXPLOSION",
            ),
            (
                "剛体の質量",
                _replace_model(
                    base, rigid_bodies=(dataclasses.replace(body, mass=huge), base.rigid_bodies[1])
                ),
                "PHYSICS_RIGID_MASS_INVALID",
            ),
            (
                "剛体の摩擦",
                _replace_model(
                    base,
                    rigid_bodies=(dataclasses.replace(body, friction=huge), base.rigid_bodies[1]),
                ),
                "PHYSICS_RIGID_FRICTION_INVALID",
            ),
            (
                "剛体の減衰",
                _replace_model(
                    base,
                    rigid_bodies=(
                        dataclasses.replace(body, linear_damping=huge),
                        base.rigid_bodies[1],
                    ),
                ),
                "PHYSICS_RIGID_DAMPING_INVALID",
            ),
            (
                "剛体の寸法",
                _replace_model(
                    base,
                    rigid_bodies=(
                        dataclasses.replace(body, size=(huge, 1.0, 1.0)),
                        base.rigid_bodies[1],
                    ),
                ),
                "PHYSICS_RIGID_SIZE_INVALID",
            ),
            (
                "ジョイントのばね",
                _replace_model(
                    base, joints=(dataclasses.replace(joint, spring_position=(huge, 0.0, 0.0)),)
                ),
                "PHYSICS_JOINT_SPRING_INVALID",
            ),
            (
                "IK角度制限",
                _replace_model(base, iks=(dataclasses.replace(ik, angle_limit=huge),)),
                "RIG_IK_ANGLE_LIMIT_INVALID",
            ),
        )
        for label, model, code in cases:
            with self.subTest(label=label):
                report = diagnose_pmx_model(model)
                self.assertIn(code, _codes(report))
                self.assertTrue(report.has_errors)

    # {
    # 責務: [ test_finding_is_immutable: 問題データが不変で、既定値を持つことを確認する ]
    # 処理: [ 1: 入力モデルを作る, 2: 診断を実行する, 3: 検出結果を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_finding_is_immutable(self) -> None:
        finding = Finding(Category.RIG, Severity.ERROR, "X", "説明")
        self.assertEqual(finding.target_kind, "")
        self.assertIsNone(finding.target_index)
        with self.assertRaises(AttributeError):
            finding.code = "Y"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
