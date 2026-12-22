from __future__ import annotations

from dataclasses import dataclass

# ルートボーン名（MMD標準の「全ての親」）
ROOT_BONE_NAME = "全ての親"
# 剛体の形状（PMX仕様の3種）
RIGID_SHAPES: frozenset[str] = frozenset({"sphere", "box", "capsule"})
# 剛体のボーン追従モード（0: ボーン追従、1: 物理演算、2: 物理+ボーン位置合わせ）
RIGID_MODES: frozenset[int] = frozenset({0, 1, 2})
# MMDのモーフパネル（0: システム、1: 眉、2: 目、3: 口、4: その他）
MORPH_PANELS: frozenset[int] = frozenset({1, 2, 3, 4})
# 衝突グループの最大値（0〜15）
MAX_COLLISION_GROUP = 15
# 非衝突グループマスクの最大値（16bit）
MAX_COLLISION_MASK = 0xFFFF

# MMD標準の主要ボーン（名前, 親名）。親なしはルートのみ。
# 本表は検証用の簡略階層であり、PMX上の完全な階層・表示設定ではない。
_STANDARD_BONES: tuple[tuple[str, str | None], ...] = (
    (ROOT_BONE_NAME, None),
    ("センター", ROOT_BONE_NAME),
    ("グルーブ", "センター"),
    ("腰", "センター"),
    ("上半身", "腰"),
    ("上半身2", "上半身"),
    ("首", "上半身2"),
    ("頭", "首"),
    ("左目", "頭"),
    ("右目", "頭"),
    ("左肩", "上半身2"),
    ("左腕", "左肩"),
    ("左ひじ", "左腕"),
    ("左手首", "左ひじ"),
    ("右肩", "上半身2"),
    ("右腕", "右肩"),
    ("右ひじ", "右腕"),
    ("右手首", "右ひじ"),
    ("下半身", "センター"),
    ("左足", "下半身"),
    ("左ひざ", "左足"),
    ("左足首", "左ひざ"),
    ("右足", "下半身"),
    ("右ひざ", "右足"),
    ("右足首", "右ひざ"),
)

# 必須のIKチェーン名（足IK）
REQUIRED_IK_NAMES: tuple[str, ...] = ("左足ＩＫ", "右足ＩＫ")

# 必須モーフ（名前, パネル）。まばたき・口母音・基本表情を最低限含める。
_REQUIRED_MORPHS: tuple[tuple[str, int], ...] = (
    ("まばたき", 2),
    ("笑い", 2),
    ("怒り", 2),
    ("悲しい", 2),
    ("驚き", 2),
    ("あ", 3),
    ("い", 3),
    ("う", 3),
    ("え", 3),
    ("お", 3),
)


# {
# 責務: [ BoneSpec: MMDボーン1本の名前と親ボーン名を保持する不変のデータ ]
# フィールド: [ name: ボーン名, parent: 親ボーン名（ルートはNone） ]
# 補足: [ 親子関係の妥当性（存在・循環・ルートの一意性）はmmd_rig_validationで検証する ]
# }
@dataclass(frozen=True)
class BoneSpec:
    name: str
    parent: str | None


# {
# 責務: [ MorphSpec: 頂点モーフ1つの名前とMMDパネルを保持する不変のデータ ]
# フィールド: [ name: モーフ名, panel: MMDパネル番号（1: 眉、2: 目、3: 口、4: その他） ]
# }
@dataclass(frozen=True)
class MorphSpec:
    name: str
    panel: int


# {
# 責務: [ IkChainSpec: 足IKなどのIKチェーン1本の定義を保持する不変のデータ ]
# フィールド: [ name: IK名, effector_bone: チェーン末端のボーン名, chain_length: チェーンを構成するボーン数, loop_count: IK反復回数 ]
# }
@dataclass(frozen=True)
class IkChainSpec:
    name: str
    effector_bone: str
    chain_length: int
    loop_count: int


# {
# 責務: [ RigidBodySpec: 物理演算用の剛体1つの設定値を保持する不変のデータ ]
# フィールド: [ name: 剛体名, bone: 追従先ボーン名, group: 衝突グループ（0〜15）, non_collision_mask: 非衝突グループマスク, shape: 形状（sphere/box/capsule）, size: 形状寸法（x, y, z）, mass: 質量, linear_damping: 移動減衰, angular_damping: 回転減衰, restitution: 反発, friction: 摩擦, mode: ボーン追従モード（0/1/2） ]
# }
@dataclass(frozen=True)
class RigidBodySpec:
    name: str
    bone: str
    group: int
    non_collision_mask: int
    shape: str
    size: tuple[float, float, float]
    mass: float
    linear_damping: float
    angular_damping: float
    restitution: float
    friction: float
    mode: int


# {
# 責務: [ JointSpec: 剛体同士を繋ぐジョイント1本の可動範囲とばね設定を保持する不変のデータ ]
# フィールド: [ name: ジョイント名, body_a: 接続元の剛体名, body_b: 接続先の剛体名, move_min: 移動下限（x, y, z）, move_max: 移動上限（x, y, z）, rotation_min: 回転下限（x, y, z, ラジアン）, rotation_max: 回転上限（x, y, z, ラジアン）, spring_move: 移動ばね係数（x, y, z）, spring_rotation: 回転ばね係数（x, y, z） ]
# }
@dataclass(frozen=True)
class JointSpec:
    name: str
    body_a: str
    body_b: str
    move_min: tuple[float, float, float]
    move_max: tuple[float, float, float]
    rotation_min: tuple[float, float, float]
    rotation_max: tuple[float, float, float]
    spring_move: tuple[float, float, float]
    spring_rotation: tuple[float, float, float]


# {
# 責務: [ MmdRigSpec: PMX生成前のリグ・モーフ・物理の仕様を1つにまとめる不変のデータ ]
# フィールド: [ bones: ボーン一覧, morphs: モーフ一覧, ik_chains: IKチェーン一覧, rigid_bodies: 剛体一覧, joints: ジョイント一覧 ]
# 処理: [ 1: 各一覧をtupleへ変換して不変にする ]
# 補足: [ 本データは検証と差分比較のための仕様であり、モデル生成・PMX書き出しは行わない ]
# }
@dataclass(frozen=True)
class MmdRigSpec:
    bones: tuple[BoneSpec, ...]
    morphs: tuple[MorphSpec, ...] = ()
    ik_chains: tuple[IkChainSpec, ...] = ()
    rigid_bodies: tuple[RigidBodySpec, ...] = ()
    joints: tuple[JointSpec, ...] = ()

    # {
    # 責務: [ __post_init__: 各一覧を不変のtupleへ変換する ]
    # 処理: [ 1: bonesをtupleにする, 2: morphsをtupleにする, 3: ik_chainsをtupleにする, 4: rigid_bodiesをtupleにする, 5: jointsをtupleにする ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "bones", tuple(self.bones))
        object.__setattr__(self, "morphs", tuple(self.morphs))
        object.__setattr__(self, "ik_chains", tuple(self.ik_chains))
        object.__setattr__(self, "rigid_bodies", tuple(self.rigid_bodies))
        object.__setattr__(self, "joints", tuple(self.joints))


# {
# 責務: [ standard_bone_specs: MMD標準の主要ボーン一覧を返す ]
# 処理: [ 1: 標準ボーン表から BoneSpec の tuple を作る ]
# 引数: [ なし ]
# 戻り値: [ tuple[BoneSpec, ...]: 親子順に並んだ標準ボーン一覧 ]
# }
def standard_bone_specs() -> tuple[BoneSpec, ...]:
    # 標準ボーン表を親子順のまま BoneSpec へ変換する
    return tuple(BoneSpec(name=name, parent=parent) for name, parent in _STANDARD_BONES)


# {
# 責務: [ required_morph_specs: 最低限必要なモーフ（まばたき・基本表情・あいうえお）一覧を返す ]
# 処理: [ 1: 必須モーフ表から MorphSpec の tuple を作る ]
# 引数: [ なし ]
# 戻り値: [ tuple[MorphSpec, ...]: 必須モーフの一覧 ]
# }
def required_morph_specs() -> tuple[MorphSpec, ...]:
    # 必須モーフ表を MorphSpec へ変換する
    return tuple(MorphSpec(name=name, panel=panel) for name, panel in _REQUIRED_MORPHS)
