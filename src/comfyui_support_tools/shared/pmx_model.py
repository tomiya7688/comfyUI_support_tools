from __future__ import annotations

from dataclasses import dataclass


# {
# 責務: [ PmxWeight: 1頂点に対する1ボーンの影響度を保持する ]
# フィールド: [ bone_index: 影響するボーンのindex, weight: 影響度（通常は0〜1） ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxWeight:
    bone_index: int
    weight: float


# {
# 責務: [ PmxVertex: 頂点1件と、その頂点に掛かるウェイト列を保持する ]
# フィールド: [ weights: 影響ボーンとウェイトの列（空ならウェイト未設定） ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxVertex:
    weights: tuple[PmxWeight, ...] = ()


# {
# 責務: [ PmxBone: ボーン1件の名前と親子関係を保持する ]
# フィールド: [ name: ボーン名, parent_index: 親ボーンのindex（None は親なし） ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxBone:
    name: str
    parent_index: int | None = None


# {
# 責務: [ PmxIk: IKボーン1件（対象・反復回数・角度制限・リンク列）を保持する ]
# フィールド: [ bone_index: IKボーンのindex, target_index: IKの目標ボーンのindex, loop_count: 反復回数, angle_limit: 1回あたりの角度制限（ラジアン）, link_bone_indices: IKリンクのボーンindex列（末端側から順） ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxIk:
    bone_index: int
    target_index: int
    loop_count: int
    angle_limit: float
    link_bone_indices: tuple[int, ...] = ()


# {
# 責務: [ PmxVertexOffset: 頂点モーフの1頂点分の移動量を保持する ]
# フィールド: [ vertex_index: 対象頂点のindex, offset: 移動量（x, y, z） ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxVertexOffset:
    vertex_index: int
    offset: tuple[float, float, float]


# {
# 責務: [ PmxMorph: 頂点モーフ1件の名前と移動量列を保持する ]
# フィールド: [ name: モーフ名, offsets: 頂点移動量の列 ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxMorph:
    name: str
    offsets: tuple[PmxVertexOffset, ...] = ()


# {
# 責務: [ PmxRigidBody: 剛体1件の物理パラメータを保持する ]
# フィールド: [ name: 剛体名, bone_index: 追従ボーンのindex（None は なし）, group: 衝突グループ（0〜15）, non_collision_mask: 非衝突グループの bit mask, shape_type: 形状（0 球 / 1 箱 / 2 カプセル）, size: 形状寸法（x, y, z）, mass: 質量, linear_damping: 移動減衰, angular_damping: 回転減衰, mode: 物理演算種別（0 ボーン追従 / 1 物理 / 2 物理+ボーン）, restitution: 反発係数, friction: 摩擦係数 ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxRigidBody:
    name: str
    bone_index: int | None = None
    group: int = 0
    non_collision_mask: int = 0
    shape_type: int = 0
    size: tuple[float, float, float] = (1.0, 1.0, 1.0)
    mass: float = 1.0
    linear_damping: float = 0.0
    angular_damping: float = 0.0
    mode: int = 1
    restitution: float = 0.0
    friction: float = 0.5


# {
# 責務: [ PmxJoint: 剛体同士を結ぶジョイント1件の可動域とばね定数を保持する ]
# フィールド: [ name: ジョイント名, rigid_a_index: 接続側Aの剛体index, rigid_b_index: 接続側Bの剛体index, position_min: 移動下限（x, y, z）, position_max: 移動上限（x, y, z）, rotation_min: 回転下限（x, y, z）, rotation_max: 回転上限（x, y, z）, spring_position: 移動ばね定数（x, y, z）, spring_rotation: 回転ばね定数（x, y, z） ]
# 処理: []
# }
@dataclass(frozen=True)
class PmxJoint:
    name: str
    rigid_a_index: int
    rigid_b_index: int
    position_min: tuple[float, float, float] = (0.0, 0.0, 0.0)
    position_max: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_min: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_max: tuple[float, float, float] = (0.0, 0.0, 0.0)
    spring_position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    spring_rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)


# {
# 責務: [ PmxModel: 既存PMXの診断対象となる内部データ（ボーン・ウェイト・モーフ・剛体・ジョイント）をまとめて保持する ]
# フィールド: [ bones: ボーン列, vertices: 頂点列, iks: IK列, morphs: モーフ列, rigid_bodies: 剛体列, joints: ジョイント列 ]
# 処理: []
# 補足: [ 各データ型は検証を行わない。不正な参照や値も診断対象として保持するため、読込側の検証は行わない前提で設計する ]
# }
@dataclass(frozen=True)
class PmxModel:
    bones: tuple[PmxBone, ...] = ()
    vertices: tuple[PmxVertex, ...] = ()
    iks: tuple[PmxIk, ...] = ()
    morphs: tuple[PmxMorph, ...] = ()
    rigid_bodies: tuple[PmxRigidBody, ...] = ()
    joints: tuple[PmxJoint, ...] = ()
