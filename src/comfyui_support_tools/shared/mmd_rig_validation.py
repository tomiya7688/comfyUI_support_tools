from __future__ import annotations

import math
from collections.abc import Sequence

from .mmd_rig_spec import (
    MAX_COLLISION_GROUP,
    MAX_COLLISION_MASK,
    MORPH_PANELS,
    REQUIRED_IK_NAMES,
    RIGID_MODES,
    RIGID_SHAPES,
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


# {
# 責務: [ is_real_number: 値が有限な実数（boolを除く）かを判定する ]
# 処理: [ 1: boolを除外する, 2: int または float かを確認する, 3: NaNと無限大を除外する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 有限な実数なら True ]
# }
def is_real_number(value: object) -> bool:
    # boolはintの派生だが数値として扱わない
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    # NaNと無限大は仕様値として不正
    return math.isfinite(value)


# {
# 責務: [ check_triple: 3要素の実数の組であることを検証し、誤りを errors へ追加する ]
# 処理: [ 1: 要素数が3かを確認する, 2: 各要素が有限な実数かを確認する ]
# 引数: [ label: エラーメッセージに出す項目名, value: 検証する3要素の組, errors: 誤りを追加するリスト ]
# 戻り値: [ bool: 正しければ True ]
# }
def check_triple(label: str, value: Sequence[object], errors: list[str]) -> bool:
    # 要素数が3でなければ以降の判定を行わない
    if len(value) != 3:
        errors.append(f"{label}は3要素で指定してください")
        return False
    # 各要素の数値性を確認する
    if not all(is_real_number(v) for v in value):
        errors.append(f"{label}は有限な実数で指定してください")
        return False
    return True


# {
# 責務: [ check_bones: ボーン一覧の名前・親子関係・ルート・必須ボーンを検証する ]
# 処理: [ 1: 名前の一意性を確認する, 2: ルートが1つで名前が一致するか確認する, 3: 親が存在するか確認する, 4: 各ボーンがルートへ循環なく到達するか確認する, 5: 必須の標準ボーンが揃っているか確認する ]
# 引数: [ bones: 検証するボーン一覧 ]
# 戻り値: [ list[str]: 検出した誤りのメッセージ一覧 ]
# }
def check_bones(bones: Sequence[BoneSpec]) -> list[str]:
    errors: list[str] = []
    # 名前の一覧と重複を確認する
    names = [bone.name for bone in bones]
    if len(set(names)) != len(names):
        errors.append("ボーン名が重複しています")
    if any(not name for name in names):
        errors.append("ボーン名は空文字にできません")
    # 親を持たないボーンはルートだけであるべき
    roots = [bone.name for bone in bones if bone.parent is None]
    if roots != [ROOT_BONE_NAME]:
        errors.append(f"ルートは「{ROOT_BONE_NAME}」の1つだけにしてください: {roots}")
    # 親の存在を確認する
    parent_of = {bone.name: bone.parent for bone in bones}
    for bone in bones:
        if bone.parent is not None and bone.parent not in parent_of:
            errors.append(f"ボーン「{bone.name}」の親「{bone.parent}」が存在しません")
    # 各ボーンを親へ辿り、循環なくルートへ届くか確認する
    for bone in bones:
        seen: set[str] = set()
        current = bone.name
        while True:
            parent = parent_of.get(current)
            # ルートに到達、または存在しない親は別の誤りとして報告済み
            if parent is None or parent not in parent_of:
                break
            # 同じボーンを再訪したら循環
            if current in seen:
                errors.append(f"ボーン「{bone.name}」の親子関係に循環があります")
                break
            seen.add(current)
            current = parent
    # 必須の標準ボーンが揃っているか確認する
    for standard in standard_bone_specs():
        if standard.name not in parent_of:
            errors.append(f"必須ボーン「{standard.name}」がありません")
    return errors


# {
# 責務: [ check_morphs: モーフ一覧の名前・パネル・必須モーフを検証する ]
# 処理: [ 1: 名前の空と重複を確認する, 2: パネル番号が許容値か確認する, 3: 必須モーフが揃っているか確認する ]
# 引数: [ morphs: 検証するモーフ一覧 ]
# 戻り値: [ list[str]: 検出した誤りのメッセージ一覧 ]
# }
def check_morphs(morphs: Sequence[MorphSpec]) -> list[str]:
    errors: list[str] = []
    names = [morph.name for morph in morphs]
    if any(not name for name in names):
        errors.append("モーフ名は空文字にできません")
    if len(set(names)) != len(names):
        errors.append("モーフ名が重複しています")
    # パネル番号が許容値かを確認する
    for morph in morphs:
        if isinstance(morph.panel, bool) or morph.panel not in MORPH_PANELS:
            errors.append(f"モーフ「{morph.name}」のパネル番号が不正です: {morph.panel}")
    # 必須モーフが揃っているかを確認する
    for required in required_morph_specs():
        if required.name not in names:
            errors.append(f"必須モーフ「{required.name}」がありません")
    return errors


# {
# 責務: [ check_ik_chains: IKチェーン一覧の名前・参照ボーン・反復設定を検証する ]
# 処理: [ 1: 名前の重複を確認する, 2: 必須IKが揃っているか確認する, 3: 末端ボーンの存在を確認する, 4: チェーン長と反復回数が1以上か確認する ]
# 引数: [ ik_chains: 検証するIKチェーン一覧, bone_names: 存在するボーン名の集合 ]
# 戻り値: [ list[str]: 検出した誤りのメッセージ一覧 ]
# }
def check_ik_chains(ik_chains: Sequence[IkChainSpec], bone_names: set[str]) -> list[str]:
    errors: list[str] = []
    names = [ik.name for ik in ik_chains]
    if len(set(names)) != len(names):
        errors.append("IK名が重複しています")
    for required in REQUIRED_IK_NAMES:
        if required not in names:
            errors.append(f"必須IK「{required}」がありません")
    for ik in ik_chains:
        if ik.effector_bone not in bone_names:
            errors.append(f"IK「{ik.name}」の末端ボーン「{ik.effector_bone}」が存在しません")
        # 整数かつ1以上であることを確認する（boolは除外）
        if (
            isinstance(ik.chain_length, bool)
            or not isinstance(ik.chain_length, int)
            or ik.chain_length < 1
        ):
            errors.append(f"IK「{ik.name}」のチェーン長は1以上の整数で指定してください")
        if (
            isinstance(ik.loop_count, bool)
            or not isinstance(ik.loop_count, int)
            or ik.loop_count < 1
        ):
            errors.append(f"IK「{ik.name}」の反復回数は1以上の整数で指定してください")
    return errors


# {
# 責務: [ check_rigid_bodies: 剛体一覧の参照ボーン・衝突設定・物理パラメータを検証する ]
# 処理: [ 1: 名前の重複を確認する, 2: 追従ボーンの存在を確認する, 3: 衝突グループとマスクの範囲を確認する, 4: 形状・モード・寸法・質量・係数の範囲を確認する ]
# 引数: [ rigid_bodies: 検証する剛体一覧, bone_names: 存在するボーン名の集合 ]
# 戻り値: [ list[str]: 検出した誤りのメッセージ一覧 ]
# }
def check_rigid_bodies(rigid_bodies: Sequence[RigidBodySpec], bone_names: set[str]) -> list[str]:
    errors: list[str] = []
    names = [body.name for body in rigid_bodies]
    if len(set(names)) != len(names):
        errors.append("剛体名が重複しています")
    for body in rigid_bodies:
        label = f"剛体「{body.name}」"
        if body.bone not in bone_names:
            errors.append(f"{label}の追従ボーン「{body.bone}」が存在しません")
        if not _is_int_in_range(body.group, 0, MAX_COLLISION_GROUP):
            errors.append(
                f"{label}の衝突グループは0〜{MAX_COLLISION_GROUP}の整数で指定してください"
            )
        if not _is_int_in_range(body.non_collision_mask, 0, MAX_COLLISION_MASK):
            errors.append(f"{label}の非衝突マスクは0〜{MAX_COLLISION_MASK}の整数で指定してください")
        if body.shape not in RIGID_SHAPES:
            errors.append(f"{label}の形状が不正です: {body.shape}")
        # boolはTrue==1・False==0として集合に含まれてしまうため明示的に除外する
        if isinstance(body.mode, bool) or body.mode not in RIGID_MODES:
            errors.append(f"{label}のモードが不正です: {body.mode}")
        # 寸法は3要素の正の実数であること
        if check_triple(f"{label}の寸法", body.size, errors):
            if any(v <= 0 for v in body.size):
                errors.append(f"{label}の寸法は正の値で指定してください")
        # 質量と係数の範囲を確認する
        if not is_real_number(body.mass) or body.mass < 0:
            errors.append(f"{label}の質量は0以上の実数で指定してください")
        for field_name, value in (
            ("移動減衰", body.linear_damping),
            ("回転減衰", body.angular_damping),
            ("反発", body.restitution),
            ("摩擦", body.friction),
        ):
            if not is_real_number(value) or not 0 <= value <= 1:
                errors.append(f"{label}の{field_name}は0〜1の実数で指定してください")
    return errors


# {
# 責務: [ check_joints: ジョイント一覧の接続先・可動範囲・ばね係数を検証する ]
# 処理: [ 1: 名前の重複を確認する, 2: 接続先の剛体が存在するか確認する, 3: 移動・回転の上下限を3要素で確認し下限が上限以下か確認する, 4: ばね係数が0以上か確認する ]
# 引数: [ joints: 検証するジョイント一覧, body_names: 存在する剛体名の集合 ]
# 戻り値: [ list[str]: 検出した誤りのメッセージ一覧 ]
# }
def check_joints(joints: Sequence[JointSpec], body_names: set[str]) -> list[str]:
    errors: list[str] = []
    names = [joint.name for joint in joints]
    if len(set(names)) != len(names):
        errors.append("ジョイント名が重複しています")
    for joint in joints:
        label = f"ジョイント「{joint.name}」"
        for side, body in (("接続元", joint.body_a), ("接続先", joint.body_b)):
            if body not in body_names:
                errors.append(f"{label}の{side}剛体「{body}」が存在しません")
        # 上限・下限が3要素であり、各軸で下限が上限以下であること
        for lo_name, lo, hi_name, hi in (
            ("移動下限", joint.move_min, "移動上限", joint.move_max),
            ("回転下限", joint.rotation_min, "回転上限", joint.rotation_max),
        ):
            # 上下限を独立に検査してから大小を比較し、両方の誤りを全件収集する
            lo_ok = check_triple(f"{label}の{lo_name}", lo, errors)
            hi_ok = check_triple(f"{label}の{hi_name}", hi, errors)
            if lo_ok and hi_ok:
                if any(low > high for low, high in zip(lo, hi, strict=True)):
                    errors.append(f"{label}の{lo_name}が{hi_name}を超えています")
        # ばね係数は0以上の3要素
        for spring_name, spring in (
            ("移動ばね", joint.spring_move),
            ("回転ばね", joint.spring_rotation),
        ):
            if check_triple(f"{label}の{spring_name}", spring, errors) and any(
                v < 0 for v in spring
            ):
                errors.append(f"{label}の{spring_name}は0以上で指定してください")
    return errors


# {
# 責務: [ _is_int_in_range: 値が指定範囲内の整数（boolを除く）かを判定する ]
# 処理: [ 1: boolとintを除外する, 2: 下限と上限の範囲を確認する ]
# 引数: [ value: 判定する値, low: 下限（含む）, high: 上限（含む） ]
# 戻り値: [ bool: 範囲内の整数なら True ]
# }
def _is_int_in_range(value: object, low: int, high: int) -> bool:
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return low <= value <= high


# {
# 責務: [ collect_rig_spec_errors: リグ・モーフ・物理の仕様をすべて検証し、検出した誤りを全件返す ]
# 処理: [ 1: ボーンを検証する, 2: モーフを検証する, 3: IKをボーン名に対して検証する, 4: 剛体をボーン名に対して検証する, 5: ジョイントを剛体名に対して検証する ]
# 引数: [ spec: 検証するMmdRigSpec ]
# 戻り値: [ tuple[str, ...]: 誤りのメッセージ一覧（正しければ空） ]
# }
def collect_rig_spec_errors(spec: MmdRigSpec) -> tuple[str, ...]:
    bone_names = {bone.name for bone in spec.bones}
    body_names = {body.name for body in spec.rigid_bodies}
    errors: list[str] = []
    errors += check_bones(spec.bones)
    errors += check_morphs(spec.morphs)
    errors += check_ik_chains(spec.ik_chains, bone_names)
    errors += check_rigid_bodies(spec.rigid_bodies, bone_names)
    errors += check_joints(spec.joints, body_names)
    return tuple(errors)


# {
# 責務: [ validate_rig_spec: 仕様が正しいことを確認し、誤りがあれば例外として通知する ]
# 処理: [ 1: collect_rig_spec_errorsで全誤りを集める, 2: 誤りがあれば改行区切りの1つのValueErrorにまとめる ]
# 引数: [ spec: 検証するMmdRigSpec ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 1件以上の誤りがある場合（全誤りを本文に含む） ]
# }
def validate_rig_spec(spec: MmdRigSpec) -> None:
    errors = collect_rig_spec_errors(spec)
    if errors:
        raise ValueError("\n".join(errors))
