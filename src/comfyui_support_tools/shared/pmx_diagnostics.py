from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from .pmx_model import PmxBone, PmxIk, PmxJoint, PmxModel, PmxRigidBody

# 既定の必須ボーン名（MMDの標準的な上半身・下半身の骨格）
DEFAULT_REQUIRED_BONE_NAMES: tuple[str, ...] = (
    "センター",
    "上半身",
    "頭",
    "左腕",
    "右腕",
    "左足",
    "右足",
)
# 剛体の衝突グループの有効範囲の上限（0〜15）
_MAX_RIGID_GROUP = 15
# 剛体の非衝突マスクの有効範囲の上限（16衝突グループ分のbit maskなので0〜65535）
_MAX_NON_COLLISION_MASK = 65535
# 剛体の形状種別の有効値（0 球 / 1 箱 / 2 カプセル）
_VALID_SHAPE_TYPES = (0, 1, 2)
# 剛体の物理演算種別の有効値（0 ボーン追従 / 1 物理 / 2 物理+ボーン）
_VALID_RIGID_MODES = (0, 1, 2)


# {
# 責務: [ Severity: 診断結果の重大度を表す ]
# フィールド: [ ERROR: 修復が必要な問題, WARNING: 注意が必要な問題, INFO: 参考情報 ]
# 処理: []
# }
class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


# {
# 責務: [ Category: 診断結果の対象領域（Rig・Weight・Morph・Physics）を表す ]
# フィールド: [ RIG: ボーン階層・IK, WEIGHT: ボーンウェイト, MORPH: モーフ, PHYSICS: 剛体・ジョイント ]
# 処理: []
# }
class Category(str, Enum):
    RIG = "rig"
    WEIGHT = "weight"
    MORPH = "morph"
    PHYSICS = "physics"


# {
# 責務: [ Finding: 診断で検出した問題1件を表現する ]
# フィールド: [ category: 対象領域, severity: 重大度, code: 問題の識別子, message: 日本語の説明, target_kind: 対象の種別（bone / vertex / morph / ik / rigid_body / joint）, target_index: 対象のindex（特定できない場合はNone） ]
# 処理: []
# }
@dataclass(frozen=True)
class Finding:
    category: Category
    severity: Severity
    code: str
    message: str
    target_kind: str = ""
    target_index: int | None = None


# {
# 責務: [ DiagnosisOptions: 診断の閾値と必須ボーン名を保持する ]
# フィールド: [ required_bone_names: 存在必須のボーン名, max_influences: 1頂点あたりの許容ボーン影響数, weight_sum_tolerance: ウェイト合計の許容誤差, max_ik_loop_count: IKの許容反復回数の上限, max_morph_offset: モーフ移動量の許容上限（モデル単位）, max_spring_stiffness: ジョイントばね定数の許容上限 ]
# 処理: []
# 補足: [ 閾値は経験則の初期値であり、物理パラメータ探索の段階で調整する前提 ]
# }
@dataclass(frozen=True)
class DiagnosisOptions:
    required_bone_names: tuple[str, ...] = DEFAULT_REQUIRED_BONE_NAMES
    max_influences: int = 4
    weight_sum_tolerance: float = 1e-3
    max_ik_loop_count: int = 100
    max_morph_offset: float = 100.0
    max_spring_stiffness: float = 1000.0


# {
# 責務: [ DiagnosisReport: 診断全体の結果（検出問題の列）を保持し、集計の問い合わせに答える ]
# フィールド: [ findings: 検出した問題の列 ]
# 処理: [ 1: エラーの有無を判定する, 2: 重大度ごとの件数を数える, 3: 対象領域で絞り込む ]
# }
@dataclass(frozen=True)
class DiagnosisReport:
    findings: tuple[Finding, ...] = ()

    # {
    # 責務: [ has_errors: エラー重大度の問題が1件以上あるかを返す ]
    # 処理: [ 1: 重大度を確認する, 2: 有無を返す ]
    # 引数: [ なし ]
    # 戻り値: [ has_errors: エラーがあればtrue ]
    # }
    @property
    def has_errors(self) -> bool:
        return any(f.severity is Severity.ERROR for f in self.findings)

    # {
    # 責務: [ count: 指定した重大度の問題件数を返す ]
    # 処理: [ 1: 重大度が一致する問題を数える ]
    # 引数: [ severity: 数える重大度 ]
    # 戻り値: [ count: 件数 ]
    # }
    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity is severity)

    # {
    # 責務: [ by_category: 指定した対象領域の問題だけを取り出す ]
    # 処理: [ 1: 対象領域が一致する問題を順序を保って集める ]
    # 引数: [ category: 対象領域 ]
    # 戻り値: [ findings: 該当する問題の列 ]
    # }
    def by_category(self, category: Category) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.category is category)


# {
# 責務: [ _finding: 問題1件のFindingを組み立てる ]
# 処理: [ 1: 引数をFindingへ詰める ]
# 引数: [ category: 対象領域, severity: 重大度, code: 問題の識別子, message: 日本語の説明, target_kind: 対象の種別, target_index: 対象のindex ]
# 戻り値: [ finding: 組み立てた問題 ]
# }
def _finding(
    category: Category,
    severity: Severity,
    code: str,
    message: str,
    target_kind: str = "",
    target_index: int | None = None,
) -> Finding:
    return Finding(category, severity, code, message, target_kind, target_index)


# {
# 責務: [ _is_index: 値が有効なindex（boolでない整数で0以上count未満）か判定する ]
# 処理: [ 1: 整数かつbool以外かを確認する, 2: 範囲内かを確認する ]
# 引数: [ value: 検査する値, count: 要素数 ]
# 戻り値: [ valid: 有効なindexならtrue ]
# }
def _is_index(value: object, count: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < count


# {
# 責務: [ _is_finite_number: 値が有限の実数（boolでない）か判定する ]
# 処理: [ 1: 数値型かを確認する, 2: 有限かを確認する, 3: 浮動小数点に変換できない巨大な整数は非有限として扱う ]
# 引数: [ value: 検査する値 ]
# 戻り値: [ valid: 有限の実数ならtrue ]
# }
def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # 浮動小数点の範囲を超える整数は有限の値として扱えないため、不正として報告させる
        return False


# {
# 責務: [ _is_finite_vec3: 値が要素3つの有限実数の組か判定する ]
# 処理: [ 1: 長さが3かを確認する, 2: 各要素が有限の実数かを確認する ]
# 引数: [ value: 検査する値 ]
# 戻り値: [ valid: 有効な3次元ベクトルならtrue ]
# }
def _is_finite_vec3(value: object) -> bool:
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        return False
    return all(_is_finite_number(v) for v in value)


# {
# 責務: [ _find_cycle_bones: 親子関係の循環に含まれるボーンのindex集合を求める ]
# 処理: [ 1: 各ボーンから親をたどる, 2: 同じ経路を再訪した場合に循環部分を記録する, 3: 処理済みの経路は再探索しない ]
# 引数: [ parents: 各ボーンの有効な親index（無効・親なしはNone） ]
# 戻り値: [ cycle_bones: 循環に含まれるボーンindexの集合 ]
# }
def _find_cycle_bones(parents: list[int | None]) -> set[int]:
    cycle_bones: set[int] = set()
    done: set[int] = set()
    for start in range(len(parents)):
        path: list[int] = []
        position: dict[int, int] = {}
        node: int | None = start
        while node is not None and node not in done:
            if node in position:
                # 同じ経路を再訪した場合、その地点から末尾までが循環
                cycle_bones.update(path[position[node] :])
                break
            position[node] = len(path)
            path.append(node)
            node = parents[node]
        done.update(path)
    return cycle_bones


# {
# 責務: [ _diagnose_bone_hierarchy: ボーン名・必須ボーン・親参照・循環を診断する ]
# 処理: [ 1: 重複ボーン名を検出する, 2: 必須ボーンの欠落を検出する, 3: 不正な親参照を検出する, 4: 親子関係の循環を検出する ]
# 引数: [ bones: ボーン列, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_bone_hierarchy(
    bones: tuple[PmxBone, ...], options: DiagnosisOptions
) -> list[Finding]:
    findings: list[Finding] = []
    bone_count = len(bones)
    cat = Category.RIG

    seen_names: set[str] = set()
    for index, bone in enumerate(bones):
        if bone.name in seen_names:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_BONE_NAME_DUPLICATE",
                    f"ボーン名が重複しています: {bone.name}",
                    "bone",
                    index,
                )
            )
        seen_names.add(bone.name)

    for required in options.required_bone_names:
        if required not in seen_names:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_REQUIRED_BONE_MISSING",
                    f"必須ボーンがありません: {required}",
                    "bone",
                )
            )

    # 循環検出には、範囲外・自己参照を除いた有効な親だけを渡す
    valid_parents: list[int | None] = []
    for index, bone in enumerate(bones):
        parent = bone.parent_index
        if parent is None:
            valid_parents.append(None)
        elif not _is_index(parent, bone_count) or parent == index:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_PARENT_INVALID",
                    f"親ボーンの参照が不正です: {bone.name} -> {parent}",
                    "bone",
                    index,
                )
            )
            valid_parents.append(None)
        else:
            valid_parents.append(parent)

    for index in sorted(_find_cycle_bones(valid_parents)):
        findings.append(
            _finding(
                cat,
                Severity.ERROR,
                "RIG_HIERARCHY_CYCLE",
                f"親子関係が循環しています: {bones[index].name}",
                "bone",
                index,
            )
        )
    return findings


# {
# 責務: [ _diagnose_iks: IKの参照・リンク・反復回数・角度制限を診断する ]
# 処理: [ 1: IKボーンと目標の参照を検査する, 2: リンクの有無と参照を検査する, 3: 反復回数と角度制限を検査する ]
# 引数: [ iks: IK列, bone_count: ボーン数, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_iks(
    iks: tuple[PmxIk, ...], bone_count: int, options: DiagnosisOptions
) -> list[Finding]:
    findings: list[Finding] = []
    cat = Category.RIG
    for index, ik in enumerate(iks):
        if not _is_index(ik.bone_index, bone_count):
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_IK_BONE_INVALID",
                    f"IKボーンの参照が不正です: {ik.bone_index}",
                    "ik",
                    index,
                )
            )
        if not _is_index(ik.target_index, bone_count):
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_IK_TARGET_INVALID",
                    f"IK目標ボーンの参照が不正です: {ik.target_index}",
                    "ik",
                    index,
                )
            )
        if not ik.link_bone_indices:
            findings.append(
                _finding(cat, Severity.ERROR, "RIG_IK_EMPTY_LINKS", "IKリンクが空です", "ik", index)
            )
        elif not all(_is_index(link, bone_count) for link in ik.link_bone_indices):
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_IK_LINK_INVALID",
                    "IKリンクに範囲外のボーン参照があります",
                    "ik",
                    index,
                )
            )
        loop = ik.loop_count
        loop_valid = (
            not isinstance(loop, bool)
            and isinstance(loop, int)
            and 1 <= loop <= options.max_ik_loop_count
        )
        if not loop_valid:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_IK_LOOP_COUNT_INVALID",
                    f"IK反復回数が許容範囲外です: {loop}",
                    "ik",
                    index,
                )
            )
        if not _is_finite_number(ik.angle_limit) or ik.angle_limit < 0:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "RIG_IK_ANGLE_LIMIT_INVALID",
                    f"IK角度制限が不正です: {ik.angle_limit}",
                    "ik",
                    index,
                )
            )
    return findings


# {
# 責務: [ _diagnose_rig: ボーン階層・必須ボーン・IKの整合性を診断する ]
# 処理: [ 1: ボーン階層を診断する, 2: IKを診断する ]
# 引数: [ model: 診断対象のPMX, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_rig(model: PmxModel, options: DiagnosisOptions) -> tuple[Finding, ...]:
    bones_part = _diagnose_bone_hierarchy(model.bones, options)
    iks_part = _diagnose_iks(model.iks, len(model.bones), options)
    return tuple(bones_part + iks_part)


# {
# 責務: [ _diagnose_weights: 頂点ごとのボーンウェイトの欠落・過多・値・合計を診断する ]
# 処理: [ 1: ウェイト未設定の頂点を検出する, 2: 影響ボーン数の超過を検出する, 3: 各ウェイトのindexと値を検査する, 4: 同一ボーンの重複を検出する, 5: 合計が1からずれていないかを検査する ]
# 引数: [ model: 診断対象のPMX, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_weights(model: PmxModel, options: DiagnosisOptions) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    bone_count = len(model.bones)
    cat = Category.WEIGHT

    for index, vertex in enumerate(model.vertices):
        weights = vertex.weights
        if not weights:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "WEIGHT_UNWEIGHTED",
                    "頂点にウェイトが設定されていません",
                    "vertex",
                    index,
                )
            )
            continue
        if len(weights) > options.max_influences:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "WEIGHT_TOO_MANY_INFLUENCES",
                    f"影響ボーン数が上限{options.max_influences}を超えています: {len(weights)}",
                    "vertex",
                    index,
                )
            )

        total = 0.0
        values_valid = True
        seen_bones: set[int] = set()
        for w in weights:
            bone_valid = _is_index(w.bone_index, bone_count)
            if not bone_valid:
                findings.append(
                    _finding(
                        cat,
                        Severity.ERROR,
                        "WEIGHT_BONE_INDEX_INVALID",
                        f"ウェイトのボーン参照が不正です: {w.bone_index}",
                        "vertex",
                        index,
                    )
                )
            elif w.bone_index in seen_bones:
                findings.append(
                    _finding(
                        cat,
                        Severity.WARNING,
                        "WEIGHT_DUPLICATE_BONE",
                        f"同一頂点に同じボーンが重複しています: {w.bone_index}",
                        "vertex",
                        index,
                    )
                )
            if bone_valid:
                seen_bones.add(w.bone_index)

            if not _is_finite_number(w.weight) or not 0 <= w.weight <= 1:
                values_valid = False
                findings.append(
                    _finding(
                        cat,
                        Severity.ERROR,
                        "WEIGHT_VALUE_INVALID",
                        f"ウェイト値が0〜1の範囲外です: {w.weight}",
                        "vertex",
                        index,
                    )
                )
            else:
                total += w.weight

        # 値が不正な場合は合計の判定が意味を持たないので省略する
        if not values_valid:
            continue
        if total == 0:
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "WEIGHT_UNWEIGHTED",
                    "ウェイト合計が0のため、頂点が動きません",
                    "vertex",
                    index,
                )
            )
        elif abs(total - 1.0) > options.weight_sum_tolerance:
            findings.append(
                _finding(
                    cat,
                    Severity.WARNING,
                    "WEIGHT_SUM_MISMATCH",
                    f"ウェイト合計が1からずれています: {total:.6f}",
                    "vertex",
                    index,
                )
            )

    return tuple(findings)


# {
# 責務: [ _diagnose_morphs: 頂点モーフの参照・移動量の値・大きさ・名前の重複を診断する ]
# 処理: [ 1: モーフ名の重複と空のモーフを検出する, 2: 各移動量の頂点indexと値を検査する, 3: 移動量の大きさが上限を超えないかを検査する ]
# 引数: [ model: 診断対象のPMX, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_morphs(model: PmxModel, options: DiagnosisOptions) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    vertex_count = len(model.vertices)
    cat = Category.MORPH
    seen_names: set[str] = set()

    for index, morph in enumerate(model.morphs):
        if morph.name in seen_names:
            findings.append(
                _finding(
                    cat,
                    Severity.WARNING,
                    "MORPH_NAME_DUPLICATE",
                    f"モーフ名が重複しています: {morph.name}",
                    "morph",
                    index,
                )
            )
        seen_names.add(morph.name)
        if not morph.offsets:
            findings.append(
                _finding(
                    cat,
                    Severity.INFO,
                    "MORPH_EMPTY",
                    f"移動量が空のモーフです: {morph.name}",
                    "morph",
                    index,
                )
            )
        for offset in morph.offsets:
            if not _is_index(offset.vertex_index, vertex_count):
                findings.append(
                    _finding(
                        cat,
                        Severity.ERROR,
                        "MORPH_VERTEX_INDEX_INVALID",
                        f"モーフの頂点参照が不正です: {offset.vertex_index}",
                        "morph",
                        index,
                    )
                )
            if not _is_finite_vec3(offset.offset):
                findings.append(
                    _finding(
                        cat,
                        Severity.ERROR,
                        "MORPH_OFFSET_INVALID",
                        f"モーフの移動量が不正です: {morph.name}",
                        "morph",
                        index,
                    )
                )
                continue
            # 整数のままだと巨大な値で平方根計算がOverflowErrorになるため、浮動小数点で計算する
            magnitude = math.sqrt(sum(float(v) * float(v) for v in offset.offset))
            if magnitude > options.max_morph_offset:
                findings.append(
                    _finding(
                        cat,
                        Severity.ERROR,
                        "MORPH_OFFSET_EXPLOSION",
                        f"モーフの移動量が上限{options.max_morph_offset}を超えています: {magnitude:.3f}",
                        "morph",
                        index,
                    )
                )

    return tuple(findings)


# {
# 責務: [ _diagnose_rigid_body: 剛体1件の参照・形状・質量・寸法・反発係数・摩擦係数・減衰の値を診断する ]
# 処理: [ 1: 追従ボーンの参照を検査する, 2: 衝突グループ・非衝突マスク・形状・演算種別を検査する, 3: 質量・寸法・反発係数・摩擦係数・減衰を検査する ]
# 引数: [ body: 診断対象の剛体, index: 剛体のindex, bone_count: ボーン数 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_rigid_body(body: PmxRigidBody, index: int, bone_count: int) -> list[Finding]:
    findings: list[Finding] = []
    cat = Category.PHYSICS
    kind = "rigid_body"

    # {
    # 責務: [ add: 剛体の問題を1件追加する ]
    # 処理: [ 1: 剛体の対象indexを付けてFindingを作る, 2: 結果の列へ追加する ]
    # 引数: [ code: 問題の識別子, message: 日本語の説明 ]
    # 戻り値: [ なし ]
    # }
    def add(code: str, message: str) -> None:
        findings.append(_finding(cat, Severity.ERROR, code, message, kind, index))

    if body.bone_index is not None and not _is_index(body.bone_index, bone_count):
        add("PHYSICS_RIGID_BONE_INVALID", f"剛体の追従ボーン参照が不正です: {body.bone_index}")
    group_valid = (
        not isinstance(body.group, bool)
        and isinstance(body.group, int)
        and 0 <= body.group <= _MAX_RIGID_GROUP
    )
    if not group_valid:
        add("PHYSICS_RIGID_GROUP_INVALID", f"剛体の衝突グループが範囲外です: {body.group}")
    # 非衝突マスクは16衝突グループ分のbit maskなので、0〜65535の整数だけを有効とする（boolは整数扱いしない）
    mask_valid = (
        not isinstance(body.non_collision_mask, bool)
        and isinstance(body.non_collision_mask, int)
        and 0 <= body.non_collision_mask <= _MAX_NON_COLLISION_MASK
    )
    if not mask_valid:
        add(
            "PHYSICS_RIGID_NON_COLLISION_INVALID",
            f"剛体の非衝突マスクが0〜65535の整数ではありません: {body.non_collision_mask}",
        )
    if body.shape_type not in _VALID_SHAPE_TYPES:
        add("PHYSICS_RIGID_SHAPE_INVALID", f"剛体の形状種別が不正です: {body.shape_type}")
    if body.mode not in _VALID_RIGID_MODES:
        add("PHYSICS_RIGID_MODE_INVALID", f"剛体の演算種別が不正です: {body.mode}")
    if not _is_finite_number(body.mass) or body.mass < 0:
        add("PHYSICS_RIGID_MASS_INVALID", f"剛体の質量が不正です: {body.mass}")
    # 形状ごとに使う寸法成分だけを検査する（球は size[0]、カプセルは size[0] と size[1]、それ以外は3成分すべて）
    size_valid = _is_finite_vec3(body.size)
    if size_valid:
        if body.shape_type == 0:
            used_size = body.size[:1]
        elif body.shape_type == 2:
            used_size = body.size[:2]
        else:
            used_size = body.size
        size_valid = all(v > 0 for v in used_size)
    if not size_valid:
        add("PHYSICS_RIGID_SIZE_INVALID", f"剛体の寸法が不正です: {body.size}")
    if not _is_finite_number(body.restitution) or body.restitution < 0:
        add("PHYSICS_RIGID_RESTITUTION_INVALID", f"剛体の反発係数が不正です: {body.restitution}")
    if not _is_finite_number(body.friction) or body.friction < 0:
        add("PHYSICS_RIGID_FRICTION_INVALID", f"剛体の摩擦係数が不正です: {body.friction}")
    for label, value in (("移動減衰", body.linear_damping), ("回転減衰", body.angular_damping)):
        if not _is_finite_number(value) or not 0 <= value <= 1:
            add("PHYSICS_RIGID_DAMPING_INVALID", f"剛体の{label}が0〜1の範囲外です: {value}")

    return findings


# {
# 責務: [ _diagnose_joint: ジョイント1件の剛体参照・可動域・ばね定数を診断する ]
# 処理: [ 1: 接続先剛体の参照と同一剛体を検査する, 2: 可動域の値と順序を検査する, 3: ばね定数の値と上限を検査する ]
# 引数: [ joint: 診断対象のジョイント, index: ジョイントのindex, body_count: 剛体数, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_joint(
    joint: PmxJoint, index: int, body_count: int, options: DiagnosisOptions
) -> list[Finding]:
    findings: list[Finding] = []
    cat = Category.PHYSICS
    kind = "joint"

    a_valid = _is_index(joint.rigid_a_index, body_count)
    b_valid = _is_index(joint.rigid_b_index, body_count)
    if not a_valid or not b_valid:
        findings.append(
            _finding(
                cat,
                Severity.ERROR,
                "PHYSICS_JOINT_BODY_INVALID",
                f"ジョイントの剛体参照が不正です: {joint.rigid_a_index}, {joint.rigid_b_index}",
                kind,
                index,
            )
        )
    elif joint.rigid_a_index == joint.rigid_b_index:
        findings.append(
            _finding(
                cat,
                Severity.WARNING,
                "PHYSICS_JOINT_SAME_BODY",
                f"ジョイントが同一の剛体を結んでいます: {joint.rigid_a_index}",
                kind,
                index,
            )
        )

    for label, lower, upper in (
        ("移動", joint.position_min, joint.position_max),
        ("回転", joint.rotation_min, joint.rotation_max),
    ):
        if not _is_finite_vec3(lower) or not _is_finite_vec3(upper):
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "PHYSICS_JOINT_LIMIT_INVALID",
                    f"ジョイントの{label}可動域が不正です",
                    kind,
                    index,
                )
            )
        elif any(lo > hi for lo, hi in zip(lower, upper, strict=True)):
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "PHYSICS_JOINT_LIMIT_INVERTED",
                    f"ジョイントの{label}可動域の下限が上限を超えています",
                    kind,
                    index,
                )
            )

    for label, spring in (
        ("移動", joint.spring_position),
        ("回転", joint.spring_rotation),
    ):
        if not _is_finite_vec3(spring) or any(v < 0 for v in spring):
            findings.append(
                _finding(
                    cat,
                    Severity.ERROR,
                    "PHYSICS_JOINT_SPRING_INVALID",
                    f"ジョイントの{label}ばね定数が不正です: {spring}",
                    kind,
                    index,
                )
            )
        elif max(spring) > options.max_spring_stiffness:
            findings.append(
                _finding(
                    cat,
                    Severity.WARNING,
                    "PHYSICS_SPRING_EXCESSIVE",
                    f"ジョイントの{label}ばね定数が上限{options.max_spring_stiffness}を超えています: {max(spring)}",
                    kind,
                    index,
                )
            )
    return findings


# {
# 責務: [ _diagnose_physics: 剛体とジョイントの物理パラメータを診断する ]
# 処理: [ 1: 各剛体の値を検査する, 2: 各ジョイントを検査する ]
# 引数: [ model: 診断対象のPMX, options: 診断の閾値 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_physics(model: PmxModel, options: DiagnosisOptions) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    bone_count = len(model.bones)
    body_count = len(model.rigid_bodies)
    for index, body in enumerate(model.rigid_bodies):
        findings.extend(_diagnose_rigid_body(body, index, bone_count))
    for index, joint in enumerate(model.joints):
        findings.extend(_diagnose_joint(joint, index, body_count, options))
    return tuple(findings)


# {
# 責務: [ diagnose_pmx_model: 既存PMXの内部データを診断し、問題の一覧を返す ]
# 処理: [ 1: 閾値を確定する, 2: rig・weight・morph・physicsの各診断を実行する, 3: 結果を1つの報告にまとめる ]
# 引数: [ model: 診断対象のPMX内部データ（変更しない）, options: 診断の閾値、Noneなら既定値 ]
# 戻り値: [ report: 診断結果 ]
# 補足: [ 純粋関数であり、入力モデルを変更せず、ファイルの読み書きも行わない ]
# }
def diagnose_pmx_model(model: PmxModel, options: DiagnosisOptions | None = None) -> DiagnosisReport:
    active = options if options is not None else DiagnosisOptions()
    findings = (
        *_diagnose_rig(model, active),
        *_diagnose_weights(model, active),
        *_diagnose_morphs(model, active),
        *_diagnose_physics(model, active),
    )
    return DiagnosisReport(findings=findings)
