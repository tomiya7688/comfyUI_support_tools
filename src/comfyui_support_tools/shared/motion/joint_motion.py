"""関節の時系列データを、骨のVMD相当の中間表現へ変換する純粋ロジック。

姿勢推定モデル・動画処理・GPUは使わない。入力は外部で得た関節位置の列とし、
出力は既存の VmdMotion（骨フレーム列）と骨ごとの信頼度列にする。
座標系は入力側で MMD 相当（Y軸上向き）に揃えている前提で、変換は行わない。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from comfyui_support_tools.shared.motion.vmd_format import (
    LINEAR_INTERPOLATION,
    VmdBoneFrame,
    VmdMotion,
)

# 入力として受け付ける関節名（MMD骨へ対応付ける最小の関節点）。
JOINT_NAMES: tuple[str, ...] = (
    "hip",
    "neck",
    "head",
    "l_shoulder",
    "l_elbow",
    "l_wrist",
    "r_shoulder",
    "r_elbow",
    "r_wrist",
    "l_hip",
    "l_knee",
    "l_ankle",
    "r_hip",
    "r_knee",
    "r_ankle",
)

# 信頼度がこの値未満の関節サンプルは欠損として扱い、補間で埋める。
DEFAULT_MIN_CONFIDENCE = 0.5

# 方向ベクトルの長さがこの値未満なら退化とみなす。
_DEGENERATE_EPSILON = 1e-9

# 単位四元数の「向きが同じ」「反対」を判定する許容差。
_ALIGNED_EPSILON = 1e-9


# {
#   責務: [JointSample: 1フレーム・1関節の観測値を表す]
#   フィールド: [frame: フレーム番号（0以上の整数）, joint: 関節名（JOINT_NAMESの要素）, position: 位置(x, y, z), confidence: 信頼度（0〜1）]
#   補足: [座標系はMMD相当（Y軸上向き）を前提とし、変換は行わない]
# }
@dataclass(frozen=True)
class JointSample:
    frame: int
    joint: str
    position: tuple[float, float, float]
    confidence: float


# {
#   責務: [BoneLink: 骨1本を、始点関節から終点関節への向きとして表す]
#   フィールド: [bone: MMD骨名, parent: 親骨名（ルートはNone）, start_joint: 骨の根元の関節名, end_joint: 骨の先端の関節名]
# }
@dataclass(frozen=True)
class BoneLink:
    bone: str
    parent: str | None
    start_joint: str
    end_joint: str


# {
#   責務: [BoneConfidence: 骨1本・1フレームの信頼度と補間の有無を表す]
#   フィールド: [frame: フレーム番号, bone: MMD骨名, confidence: 関節信頼度の最小値（補間フレームは0.0）, interpolated: 欠損を補間で埋めたかどうか]
# }
@dataclass(frozen=True)
class BoneConfidence:
    frame: int
    bone: str
    confidence: float
    interpolated: bool


# {
#   責務: [JointMotionResult: 変換結果（VMD相当のモーションと骨ごとの信頼度）を表す]
#   フィールド: [motion: 骨フレーム列を持つVmdMotion, confidences: 骨ごと・フレームごとの信頼度列]
# }
@dataclass(frozen=True)
class JointMotionResult:
    motion: VmdMotion
    confidences: tuple[BoneConfidence, ...]


# 既定の骨定義。親子順に並べ、親の回転を先に求められるようにする。
# 「センター」は回転を持たず、股関節の位置だけで移動量を表す。
DEFAULT_BONE_LINKS: tuple[BoneLink, ...] = (
    BoneLink("上半身", "センター", "hip", "neck"),
    BoneLink("首", "上半身", "neck", "head"),
    BoneLink("左腕", "上半身", "l_shoulder", "l_elbow"),
    BoneLink("左ひじ", "左腕", "l_elbow", "l_wrist"),
    BoneLink("右腕", "上半身", "r_shoulder", "r_elbow"),
    BoneLink("右ひじ", "右腕", "r_elbow", "r_wrist"),
    BoneLink("左足", "センター", "l_hip", "l_knee"),
    BoneLink("左ひざ", "左足", "l_knee", "l_ankle"),
    BoneLink("右足", "センター", "r_hip", "r_knee"),
    BoneLink("右ひざ", "右足", "r_knee", "r_ankle"),
)

# 移動量を持つ骨（センター）の名前と、その位置の基準関節。
ROOT_BONE = "センター"
ROOT_JOINT = "hip"


# {
#   責務: [_vec_sub: 2点間のベクトル（b - a）を求める]
#   処理: [1: 各成分の差を取る 2: タプルで返す]
#   引数: [a: 始点, b: 終点]
#   戻り値: [b - a のベクトル]
# }
def _vec_sub(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (b[0] - a[0], b[1] - a[1], b[2] - a[2])


# {
#   責務: [_vec_dot: 2つのベクトルの内積を求める]
#   処理: [1: 対応する成分の積を足し合わせる]
#   引数: [a: ベクトル, b: ベクトル]
#   戻り値: [内積]
# }
def _vec_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


# {
#   責務: [_vec_cross: 2つのベクトルの外積を求める]
#   処理: [1: 右手系の外積の式で各成分を求める]
#   引数: [a: ベクトル, b: ベクトル]
#   戻り値: [外積ベクトル]
# }
def _vec_cross(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


# {
#   責務: [_vec_normalize: ベクトルを単位長にする]
#   処理: [1: 長さを求める 2: 退化していれば例外にする 3: 長さで割る]
#   引数: [v: 正規化するベクトル, label: エラー表示用の名前]
#   戻り値: [単位長のベクトル]
#   エラー: [ValueError: 長さがほぼ0の場合]
# }
def _vec_normalize(v: tuple[float, float, float], label: str) -> tuple[float, float, float]:
    length = math.sqrt(_vec_dot(v, v))
    if length < _DEGENERATE_EPSILON:
        raise ValueError(f"{label} is degenerate (zero length)")
    return (v[0] / length, v[1] / length, v[2] / length)


# {
#   責務: [_quat_normalize: 四元数を単位長にする]
#   処理: [1: 4成分の長さを求める 2: 0なら例外にする 3: 長さで割る]
#   引数: [q: 四元数 (x, y, z, w)]
#   戻り値: [単位四元数]
#   エラー: [ValueError: 長さが0の場合]
# }
def _quat_normalize(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    length = math.sqrt(sum(c * c for c in q))
    if length < _DEGENERATE_EPSILON:
        raise ValueError("quaternion is degenerate (zero length)")
    return (q[0] / length, q[1] / length, q[2] / length, q[3] / length)


# {
#   責務: [_quat_multiply: 2つの四元数の積（Hamilton積）を求める]
#   処理: [1: 成分ごとの積和で結果を作る 2: タプルで返す]
#   引数: [a: 左側の四元数, b: 右側の四元数]
#   戻り値: [積の四元数 (x, y, z, w)]
# }
def _quat_multiply(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


# {
#   責務: [_quat_conjugate: 単位四元数の共役（逆回転）を求める]
#   処理: [1: 虚部の符号を反転する 2: 実部はそのまま返す]
#   引数: [q: 単位四元数 (x, y, z, w)]
#   戻り値: [共役四元数]
# }
def _quat_conjugate(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (-q[0], -q[1], -q[2], q[3])


# {
#   責務: [_shortest_arc: ある方向を別の方向へ向ける最短回転を四元数で求める]
#   処理: [
#     1: 両ベクトルを単位長にする
#     2: 内積が1に近ければ単位回転を返す
#     3: 内積が-1に近ければ直交軸まわりの180度回転を返す
#     4: それ以外は外積を虚部、1+内積を実部として正規化する
#   ]
#   引数: [source: 元の方向ベクトル, target: 向けたい方向ベクトル]
#   戻り値: [最短回転の単位四元数 (x, y, z, w)]
#   エラー: [ValueError: どちらかのベクトルが退化している場合]
# }
def _shortest_arc(
    source: tuple[float, float, float], target: tuple[float, float, float]
) -> tuple[float, float, float, float]:
    u = _vec_normalize(source, "source direction")
    v = _vec_normalize(target, "target direction")
    dot = _vec_dot(u, v)
    if dot >= 1.0 - _ALIGNED_EPSILON:
        return (0.0, 0.0, 0.0, 1.0)
    if dot <= -1.0 + _ALIGNED_EPSILON:
        # 反対向きは、uに直交する軸まわりの180度回転にする。
        orthogonal = _vec_cross(u, (1.0, 0.0, 0.0))
        if _vec_dot(orthogonal, orthogonal) < _ALIGNED_EPSILON:
            orthogonal = _vec_cross(u, (0.0, 1.0, 0.0))
        axis = _vec_normalize(orthogonal, "orthogonal axis")
        return (axis[0], axis[1], axis[2], 0.0)
    cross = _vec_cross(u, v)
    return _quat_normalize((cross[0], cross[1], cross[2], 1.0 + dot))


# {
#   責務: [_quat_nlerp: 2つの四元数を正規化線形補間する]
#   処理: [1: 内積が負なら反対側の符号を使い最短経路にする 2: 成分ごとに線形補間する 3: 単位長に正規化する]
#   引数: [a: 開始の四元数, b: 終了の四元数, t: 補間位置（0〜1）]
#   戻り値: [補間した単位四元数]
# }
def _quat_nlerp(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float], t: float
) -> tuple[float, float, float, float]:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    sign = -1.0 if dot < 0.0 else 1.0
    mixed = tuple((1.0 - t) * x + t * sign * y for x, y in zip(a, b, strict=True))
    return _quat_normalize(mixed)


# {
#   責務: [_lerp_vec: 2つの位置ベクトルを線形補間する]
#   処理: [1: 各成分を (1-t)a + tb で求める]
#   引数: [a: 開始の位置, b: 終了の位置, t: 補間位置（0〜1）]
#   戻り値: [補間した位置]
# }
def _lerp_vec(
    a: tuple[float, float, float], b: tuple[float, float, float], t: float
) -> tuple[float, float, float]:
    return tuple((1.0 - t) * x + t * y for x, y in zip(a, b, strict=True))


# {
#   責務: [_fill_track: 欠損フレームを前後の有効フレームから補間で埋める]
#   処理: [
#     1: 有効な値のフレーム番号を確認し、有効値が無ければ例外にする
#     2: 欠損フレームごとに前後の有効フレームを探す
#     3: 両側があればフレーム番号の比で補間し、片側だけなら最も近い値を保持する
#     4: 補間したフレームの印を立てて返す
#   ]
#   引数: [frames: フレーム番号の列, values: 有効値またはNoneの列, interpolate: (開始, 終了, t) から値を作る関数]
#   戻り値: [(補間後の値の列, 補間したかどうかの列)]
#   エラー: [ValueError: 有効な値が1つも無い場合]
# }
def _fill_track(frames, values, interpolate):
    valid = [i for i, value in enumerate(values) if value is not None]
    if not valid:
        raise ValueError("track has no reliable samples")
    filled = []
    interpolated = []
    for i, value in enumerate(values):
        if value is not None:
            filled.append(value)
            interpolated.append(False)
            continue
        before = [j for j in valid if j < i]
        after = [j for j in valid if j > i]
        if before and after:
            p, n = before[-1], after[0]
            t = (frames[i] - frames[p]) / (frames[n] - frames[p])
            filled.append(interpolate(values[p], values[n], t))
        elif before:
            filled.append(values[before[-1]])
        else:
            filled.append(values[after[0]])
        interpolated.append(True)
    return filled, interpolated


# {
#   責務: [_validate_samples: 関節サンプルの型・範囲・重複を検証する]
#   処理: [
#     1: フレーム番号が0以上の整数かを確認する
#     2: 関節名が既知かを確認する
#     3: 位置が有限の値かを確認する
#     4: 信頼度が0〜1かを確認する
#     5: 同じフレームと関節の重複を拒否する
#   ]
#   引数: [samples: 検証する関節サンプル列]
#   戻り値: []
#   エラー: [ValueError: 不正な値・未知の関節・重複がある場合]
# }
def _validate_samples(samples) -> None:
    seen: set[tuple[int, str]] = set()
    for sample in samples:
        if isinstance(sample.frame, bool) or not isinstance(sample.frame, int) or sample.frame < 0:
            raise ValueError(f"frame must be a non-negative integer: {sample.frame!r}")
        if sample.joint not in JOINT_NAMES:
            raise ValueError(f"unknown joint: {sample.joint!r}")
        if not all(math.isfinite(c) for c in sample.position):
            raise ValueError(f"position must be finite: {sample.position!r}")
        if not (math.isfinite(sample.confidence) and 0.0 <= sample.confidence <= 1.0):
            raise ValueError(f"confidence must be within 0..1: {sample.confidence!r}")
        key = (sample.frame, sample.joint)
        if key in seen:
            raise ValueError(
                f"duplicate sample for frame {sample.frame} and joint {sample.joint!r}"
            )
        seen.add(key)


# {
#   責務: [_validate_rest_pose: 基準姿勢が全関節を持ち、骨長が0でないことを検証する]
#   処理: [
#     1: 必要な全関節が基準姿勢にあるかを確認する
#     2: 各関節位置が有限かを確認する
#     3: 骨定義の始点と終点が同じ位置でないかを確認する
#   ]
#   引数: [rest_pose: 関節名から基準位置への辞書, bone_links: 骨定義の列]
#   戻り値: []
#   エラー: [ValueError: 関節の不足、非有限の値、退化した骨がある場合]
# }
def _validate_rest_pose(rest_pose, bone_links) -> None:
    missing = [joint for joint in JOINT_NAMES if joint not in rest_pose]
    if missing:
        raise ValueError(f"rest_pose is missing joints: {missing}")
    for joint, position in rest_pose.items():
        if not all(math.isfinite(c) for c in position):
            raise ValueError(f"rest_pose position must be finite: {joint!r}")
    for link in bone_links:
        _vec_normalize(
            _vec_sub(rest_pose[link.start_joint], rest_pose[link.end_joint]),
            f"rest bone {link.bone}",
        )


# {
#   責務: [_collect_reliable_joints: 信頼度の閾値を満たす関節サンプルを frame 別の辞書にする]
#   処理: [1: 閾値未満のサンプルを捨てる 2: フレーム番号と関節名で引けるように詰める]
#   引数: [samples: 関節サンプル列, min_confidence: 採用する最小信頼度]
#   戻り値: [{frame: {joint: (position, confidence)}}]
# }
def _collect_reliable_joints(samples, min_confidence: float):
    table: dict[int, dict[str, tuple[tuple[float, float, float], float]]] = {}
    for sample in samples:
        if sample.confidence < min_confidence:
            continue
        table.setdefault(sample.frame, {})[sample.joint] = (sample.position, sample.confidence)
    return table


# {
#   責務: [build_joint_motion: 関節の時系列から骨のVMD相当のモーションと信頼度列を作る]
#   処理: [
#     1: 入力と基準姿勢・スケールを検証する
#     2: 信頼度の閾値未満の関節を欠損として除く
#     3: 骨ごとに、基準方向から現在方向への最短回転（ワールド回転）を求める
#     4: 欠損フレームをワールド回転と移動量で前後のフレームから補間する
#     5: 親骨のワールド回転を使ってローカル回転へ変換し、符号の連続性をそろえる
#     6: 骨フレームと信頼度列を組み立てる
#   ]
#   引数: [
#     model_name: VMDに書くモデル名（Shift_JIS 20バイト以内）,
#     samples: 関節サンプル列,
#     rest_pose: 関節名から基準位置への辞書（全JOINT_NAMESを含む）,
#     min_confidence: 採用する最小信頼度（0〜1）,
#     scale: 移動量に掛ける倍率（正の有限値）,
#     bone_links: 骨定義の列（親が先に来る順序）
#   ]
#   戻り値: [骨フレームを持つVmdMotionと骨ごとの信頼度列を含むJointMotionResult]
#   エラー: [ValueError: 入力が不正、または有効なサンプルが1つも無い骨がある場合]
# }
def build_joint_motion(
    model_name: str,
    samples,
    rest_pose,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    scale: float = 1.0,
    bone_links: tuple[BoneLink, ...] = DEFAULT_BONE_LINKS,
) -> JointMotionResult:
    _validate_samples(samples)
    _validate_rest_pose(rest_pose, bone_links)
    if not (math.isfinite(scale) and scale > 0.0):
        raise ValueError(f"scale must be a positive finite number: {scale!r}")
    if not (math.isfinite(min_confidence) and 0.0 <= min_confidence <= 1.0):
        raise ValueError(f"min_confidence must be within 0..1: {min_confidence!r}")

    reliable = _collect_reliable_joints(samples, min_confidence)
    frames = sorted({sample.frame for sample in samples})
    if not frames:
        return JointMotionResult(motion=VmdMotion(model_name=model_name), confidences=())

    # 移動量（センター）: 基準関節からの差分にスケールを掛ける。
    root_positions = []
    root_confidences = []
    for frame in frames:
        entry = reliable.get(frame, {}).get(ROOT_JOINT)
        if entry is None:
            root_positions.append(None)
            root_confidences.append(None)
        else:
            position, confidence = entry
            # 基準位置から現在位置への差分（現在 - 基準）にスケールを掛ける。
            offset = _vec_sub(rest_pose[ROOT_JOINT], position)
            root_positions.append(tuple(c * scale for c in offset))
            root_confidences.append(confidence)
    root_filled, root_interpolated = _fill_track(frames, root_positions, _lerp_vec)

    # 各骨のワールド回転（基準方向 → 現在方向）を求め、欠損を補間する。
    world_rotations: dict[str, list] = {}
    bone_confidence_values: dict[str, list] = {}
    bone_interpolated: dict[str, list[bool]] = {}
    for link in bone_links:
        values = []
        confidences = []
        rest_direction = _vec_sub(rest_pose[link.start_joint], rest_pose[link.end_joint])
        for frame in frames:
            start = reliable.get(frame, {}).get(link.start_joint)
            end = reliable.get(frame, {}).get(link.end_joint)
            if start is None or end is None:
                values.append(None)
                confidences.append(None)
                continue
            current_direction = _vec_sub(start[0], end[0])
            try:
                rotation = _shortest_arc(rest_direction, current_direction)
            except ValueError:
                # 現在の骨長が0の場合は欠損として扱う。
                values.append(None)
                confidences.append(None)
                continue
            values.append(rotation)
            confidences.append(min(start[1], end[1]))
        filled, interpolated = _fill_track(frames, values, _quat_nlerp)
        world_rotations[link.bone] = filled
        bone_confidence_values[link.bone] = confidences
        bone_interpolated[link.bone] = interpolated

    # ローカル回転へ変換する。親の回転を逆にかけ、符号を前フレームとそろえる。
    identity = (0.0, 0.0, 0.0, 1.0)
    bone_frames: list[VmdBoneFrame] = []
    confidences_out: list[BoneConfidence] = []

    # センターは回転を持たず、移動量（位置）だけを書く。
    for index, frame in enumerate(frames):
        interpolated = root_interpolated[index]
        confidence = 0.0 if interpolated else root_confidences[index]
        bone_frames.append(
            VmdBoneFrame(
                name=ROOT_BONE,
                frame=frame,
                position=root_filled[index],
                rotation=identity,
                interpolation=LINEAR_INTERPOLATION,
            )
        )
        confidences_out.append(
            BoneConfidence(
                frame=frame, bone=ROOT_BONE, confidence=confidence, interpolated=interpolated
            )
        )

    for link in bone_links:
        previous = None
        for index, frame in enumerate(frames):
            world = world_rotations[link.bone][index]
            if link.parent is None or link.parent == ROOT_BONE:
                parent_world = identity
            else:
                parent_world = world_rotations[link.parent][index]
            local = _quat_multiply(_quat_conjugate(parent_world), world)
            if (
                previous is not None
                and sum(a * b for a, b in zip(previous, local, strict=True)) < 0.0
            ):
                local = tuple(-c for c in local)
            previous = local
            bone_frames.append(
                VmdBoneFrame(
                    name=link.bone,
                    frame=frame,
                    position=(0.0, 0.0, 0.0),
                    rotation=local,
                    interpolation=LINEAR_INTERPOLATION,
                )
            )
            interpolated = bone_interpolated[link.bone][index]
            confidence = 0.0 if interpolated else bone_confidence_values[link.bone][index]
            confidences_out.append(
                BoneConfidence(
                    frame=frame, bone=link.bone, confidence=confidence, interpolated=interpolated
                )
            )

    return JointMotionResult(
        motion=VmdMotion(model_name=model_name, bone_frames=tuple(bone_frames)),
        confidences=tuple(confidences_out),
    )
