from __future__ import annotations

from collections.abc import Mapping, Sequence

from .mmd_rig_spec import BoneSpec, MmdRigSpec, standard_bone_specs


# {
# 責務: [ _spec_parent_map: MMDリグ仕様のボーン名から親ボーン名への対応を作る ]
# 処理: [ 1: 各ボーンの名前と親名を辞書にまとめる ]
# 引数: [ spec: 参照するMmdRigSpec ]
# 戻り値: [ dict[str, str | None]: ボーン名から親名（ルートはNone）への対応 ]
# }
def _spec_parent_map(spec: MmdRigSpec) -> dict[str, str | None]:
    # 仕様の親子関係を辞書にする（同名が無い前提は仕様側の検証で扱う）
    return {bone.name: bone.parent for bone in spec.bones}


# {
# 責務: [ _is_spec_ancestor: MMDリグ仕様上で、候補のボーンが対象ボーンの祖先かを判定する ]
# 処理: [ 1: 対象の親から順にルート方向へ辿る, 2: 候補と一致したらTrueを返す, 3: ルート・未知のボーン・循環に達したらFalseを返す ]
# 引数: [ parent_of: ボーン名から親名への対応, ancestor: 祖先の候補のボーン名, bone: 対象のボーン名 ]
# 戻り値: [ bool: 祖先であれば True ]
# }
def _is_spec_ancestor(parent_of: Mapping[str, str | None], ancestor: str, bone: str) -> bool:
    # 循環しても止まるように、訪問済みのボーンを記録する
    seen: set[str] = set()
    current = parent_of.get(bone)
    while current is not None and current not in seen:
        if current == ancestor:
            return True
        seen.add(current)
        current = parent_of.get(current)
    return False


# {
# 責務: [ collect_bone_mapping_errors: 元モデルのボーンとMMDボーンの対応を、リグ仕様に照らして検証し、検出した誤りを全件返す ]
# 処理: [ 1: 元ボーン名の重複を確認する, 2: 対応の存在・重複（元・先）を確認する, 3: 対応済みの親子関係がMMD仕様の祖先関係を保つか確認する, 4: 必須の標準ボーンすべてに対応があるか確認する ]
# 引数: [ source_bones: 元モデルのボーン一覧（名前と親）, mapping: 元ボーン名とMMDボーン名の対応の組の並び, spec: 照合先のMmdRigSpec ]
# 戻り値: [ tuple[str, ...]: 誤りのメッセージ一覧（正しければ空） ]
# }
def collect_bone_mapping_errors(
    source_bones: Sequence[BoneSpec],
    mapping: Sequence[tuple[str, str]],
    spec: MmdRigSpec,
) -> tuple[str, ...]:
    errors: list[str] = []
    source_names = [bone.name for bone in source_bones]
    source_set = set(source_names)
    # 元モデルのボーン名は一意であるべき
    if len(source_set) != len(source_names):
        errors.append("元モデルのボーン名が重複しています")
    source_parent = {bone.name: bone.parent for bone in source_bones}
    parent_of = _spec_parent_map(spec)
    # 対応の存在と重複を確認し、有効な対応だけを残す
    mapped: dict[str, str] = {}
    target_to_source: dict[str, str] = {}
    for source_name, target_name in mapping:
        if source_name not in source_set:
            errors.append(f"対応元「{source_name}」が元モデルのボーンにありません")
            continue
        if source_name in mapped:
            errors.append(f"対応元「{source_name}」への対応が重複しています")
            continue
        if target_name not in parent_of:
            errors.append(f"対応先「{target_name}」がMMDリグ仕様にありません")
            continue
        if target_name in target_to_source:
            errors.append(
                f"MMDボーン「{target_name}」への対応が「{target_to_source[target_name]}」と重複しています"
            )
            continue
        mapped[source_name] = target_name
        target_to_source[target_name] = source_name
    # 対応済みの親子関係は、MMD仕様上でも祖先関係として保たれている必要がある
    for source_name, target_name in mapped.items():
        parent_name = source_parent.get(source_name)
        # 親が無い、または親が未対応ならこの確認は行わない
        if parent_name is None or parent_name not in mapped:
            continue
        parent_target = mapped[parent_name]
        if not _is_spec_ancestor(parent_of, parent_target, target_name):
            errors.append(
                f"ボーン「{source_name}」の親「{parent_name}」の対応先「{parent_target}」は、対応先「{target_name}」の祖先ではありません"
            )
    # 必須の標準ボーンすべてに、元モデルのボーンが対応している必要がある
    for standard in standard_bone_specs():
        if standard.name not in target_to_source:
            errors.append(f"必須ボーン「{standard.name}」に対応する元のボーンがありません")
    return tuple(errors)


# {
# 責務: [ validate_bone_mapping: ボーン対応が正しいことを確認し、誤りがあれば例外として通知する ]
# 処理: [ 1: collect_bone_mapping_errorsで全誤りを集める, 2: 誤りがあれば改行区切りの1つのValueErrorにまとめる ]
# 引数: [ source_bones: 元モデルのボーン一覧, mapping: 元ボーン名とMMDボーン名の対応の組の並び, spec: 照合先のMmdRigSpec ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 1件以上の誤りがある場合（全誤りを本文に含む） ]
# }
def validate_bone_mapping(
    source_bones: Sequence[BoneSpec],
    mapping: Sequence[tuple[str, str]],
    spec: MmdRigSpec,
) -> None:
    errors = collect_bone_mapping_errors(source_bones, mapping, spec)
    if errors:
        raise ValueError("\n".join(errors))
