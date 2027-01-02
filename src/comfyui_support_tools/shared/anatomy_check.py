"""人物構造の数値（関節座標・本数）からルールで人体の整合性を検査する純粋関数群（Character Generator 段階1）。

画像生成・検出モデル・GUIは扱わず、与えられた数値だけを入力にする。
出力を拒否する判定は行わず、問題の一覧と重大度を返すのみとする。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

# 重大度（後の段階で hard reject 候補を選ぶための値。本モジュールは判定のみ行う）
SEVERITY_CRITICAL: Final = "critical"
SEVERITY_MAJOR: Final = "major"
SEVERITY_MINOR: Final = "minor"
# 重大度の大小比較に使う順位
SEVERITY_RANK: Final[Mapping[str, int]] = {
    SEVERITY_MINOR: 1,
    SEVERITY_MAJOR: 2,
    SEVERITY_CRITICAL: 3,
}

# 人として期待する肢の本数（キーは BodyStructure.limb_counts のキー）
EXPECTED_LIMB_COUNTS: Final[Mapping[str, int]] = {"arm": 2, "leg": 2}
# 手1本あたりの期待指本数
EXPECTED_FINGER_COUNT: Final = 5
HAND_KEYS: Final = ("left_hand", "right_hand")
# 胴体の関節を上から下へ並べた順序（直立を前提とする）
TORSO_ORDER: Final = ("head", "neck", "pelvis")
# 左右対応を持つ関節名の組
LEFT_RIGHT_PAIRS: Final = (
    ("left_shoulder", "right_shoulder"),
    ("left_elbow", "right_elbow"),
    ("left_wrist", "right_wrist"),
    ("left_hip", "right_hip"),
    ("left_knee", "right_knee"),
    ("left_ankle", "right_ankle"),
)
# 肢の区間（近位関節, 遠位関節）。左右それぞれに適用する
LIMB_SEGMENTS: Final = (
    ("shoulder", "elbow"),
    ("elbow", "wrist"),
    ("hip", "knee"),
    ("knee", "ankle"),
)
# 左右の区間長の比（大きい方/小さい方）の許容上限。ヒューリスティックな既定値
SYMMETRY_TOLERANCE: Final = 1.6
# 距離がこれ未満の2点は重なっているとみなす
COINCIDENT_EPSILON: Final = 1e-6


# {
# 責務: [ BodyStructure: 人物1体の関節座標と肢・指の本数を保持する不変のデータ ]
# フィールド: [ joints: 関節名から (x, y) への対応（画像座標、yは下向きが正）, limb_counts: 肢種別（arm/leg）から本数への対応, finger_counts: 手のキー（left_hand/right_hand）から指本数への対応 ]
# 補足: [ 値が欠けている関節・本数は検査対象外とし、問題として報告しない ]
# }
@dataclass(frozen=True)
class BodyStructure:
    joints: Mapping[str, tuple[float, float]] = field(default_factory=dict)
    limb_counts: Mapping[str, int] = field(default_factory=dict)
    finger_counts: Mapping[str, int] = field(default_factory=dict)


# {
# 責務: [ RatioRule: 2組の関節間距離の比が許容範囲に入るかを定義する不変のデータ ]
# フィールド: [ name: 表示用の比の名前, numerator: 分子の関節間距離の関節組, denominator: 分母の関節間距離の関節組, low: 比の下限（含む）, high: 比の上限（含む） ]
# }
@dataclass(frozen=True)
class RatioRule:
    name: str
    numerator: tuple[str, str]
    denominator: tuple[str, str]
    low: float
    high: float


# {
# 責務: [ AnatomyIssue: 検出した人体の不整合1件を保持する不変のデータ ]
# フィールド: [ code: 検査規則の識別子, severity: 重大度（critical/major/minor）, message: 日本語の説明, subjects: 関係する関節名・項目名の組 ]
# }
@dataclass(frozen=True)
class AnatomyIssue:
    code: str
    severity: str
    message: str
    subjects: tuple[str, ...]


# 標準の比率規則（左右それぞれの上腕/前腕、大腿/下腿、肩幅/胴長、腰幅/胴長、頭/胴長）
DEFAULT_RATIO_RULES: Final[tuple[RatioRule, ...]] = tuple(
    rule
    for side in ("left", "right")
    for rule in (
        RatioRule(
            f"{side}の上腕と前腕の比",
            (f"{side}_shoulder", f"{side}_elbow"),
            (f"{side}_elbow", f"{side}_wrist"),
            0.6,
            1.5,
        ),
        RatioRule(
            f"{side}の大腿と下腿の比",
            (f"{side}_hip", f"{side}_knee"),
            (f"{side}_knee", f"{side}_ankle"),
            0.6,
            1.6,
        ),
    )
) + (
    RatioRule(
        "肩幅と胴長の比",
        ("left_shoulder", "right_shoulder"),
        ("neck", "pelvis"),
        0.3,
        1.0,
    ),
    RatioRule(
        "腰幅と胴長の比",
        ("left_hip", "right_hip"),
        ("neck", "pelvis"),
        0.2,
        0.8,
    ),
    RatioRule(
        "頭と胴長の比",
        ("head", "neck"),
        ("neck", "pelvis"),
        0.15,
        0.6,
    ),
)


# {
# 責務: [ is_real_pair: 関節座標が有限な実数の2要素の組かを判定する ]
# 処理: [ 1: 要素数が2かを確認する, 2: 各要素がboolを除く有限な実数かを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 正しければ True ]
# }
def is_real_pair(value: object) -> bool:
    # タプルやリスト以外、または要素数が2でなければ不正
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        return False
    # bool は int の派生だが座標としては扱わない
    return all(
        isinstance(item, (int, float)) and not isinstance(item, bool) and math.isfinite(item)
        for item in value
    )


# {
# 責務: [ validate_structure: 入力の関節座標と本数が検査可能な形かを確認し、不正なら例外を送出する ]
# 処理: [ 1: 各関節座標が有限な2次元座標かを確認する, 2: 肢と指の本数が0以上の整数かを確認する ]
# 引数: [ structure: 検査対象の人物構造 ]
# 戻り値: [ None: 正しければ何も返さない ]
# エラー: [ ValueError: 関節座標または本数の形式が不正 ]
# }
def validate_structure(structure: BodyStructure) -> None:
    # 関節座標は有限な実数の組である必要がある
    for name, point in structure.joints.items():
        if not is_real_pair(point):
            raise ValueError(f"関節 {name} の座標は有限な実数2つで指定してください")
    # 本数は bool を除く0以上の整数である必要がある
    for counts in (structure.limb_counts, structure.finger_counts):
        for key, count in counts.items():
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError(f"{key} の本数は0以上の整数で指定してください")


# {
# 責務: [ distance: 2つの関節座標のユークリッド距離を返す ]
# 処理: [ 1: 各軸の差を求める, 2: 二乗和の平方根を返す ]
# 引数: [ a: 1点目の座標, b: 2点目の座標 ]
# 戻り値: [ float: 2点間の距離 ]
# }
def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    # x方向とy方向の差から直線距離を求める
    return math.hypot(a[0] - b[0], a[1] - b[1])


# {
# 責務: [ check_limb_counts: 肢の本数が人として期待される本数と一致するかを検査する ]
# 処理: [ 1: 期待本数が定義された肢種別を順に見る, 2: 入力された本数が期待と異なれば critical を記録する ]
# 引数: [ limb_counts: 肢種別から本数への対応 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_limb_counts(limb_counts: Mapping[str, int]) -> tuple[AnatomyIssue, ...]:
    issues: list[AnatomyIssue] = []
    for kind, expected in EXPECTED_LIMB_COUNTS.items():
        # 入力に無い肢種別は検査対象外
        if kind not in limb_counts:
            continue
        actual = limb_counts[kind]
        if actual != expected:
            issues.append(
                AnatomyIssue(
                    "limb_count",
                    SEVERITY_CRITICAL,
                    f"{kind}の本数が{expected}ではなく{actual}です",
                    (kind,),
                )
            )
    return tuple(issues)


# {
# 責務: [ check_finger_counts: 各手の指本数が期待値と一致するかを検査する ]
# 処理: [ 1: 手のキーを順に見る, 2: 入力された指本数が期待と異なれば major を記録する ]
# 引数: [ finger_counts: 手のキーから指本数への対応 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_finger_counts(finger_counts: Mapping[str, int]) -> tuple[AnatomyIssue, ...]:
    issues: list[AnatomyIssue] = []
    for hand in HAND_KEYS:
        # 入力に無い手は検査対象外
        if hand not in finger_counts:
            continue
        actual = finger_counts[hand]
        if actual != EXPECTED_FINGER_COUNT:
            issues.append(
                AnatomyIssue(
                    "finger_count",
                    SEVERITY_MAJOR,
                    f"{hand}の指本数が{EXPECTED_FINGER_COUNT}ではなく{actual}です",
                    (hand,),
                )
            )
    return tuple(issues)


# {
# 責務: [ check_torso_order: 胴体の関節が上から頭・首・骨盤の順に並んでいるかを検査する ]
# 処理: [ 1: 隣り合う両方が存在する関節の組を順に見る, 2: 上の関節のyが下の関節以上なら major を記録する ]
# 引数: [ joints: 関節名から座標への対応 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_torso_order(joints: Mapping[str, tuple[float, float]]) -> tuple[AnatomyIssue, ...]:
    issues: list[AnatomyIssue] = []
    for upper, lower in zip(TORSO_ORDER, TORSO_ORDER[1:], strict=False):
        # 片方でも欠けていれば比較しない
        if upper not in joints or lower not in joints:
            continue
        # 画像座標はyが下向きに増えるため、上の関節のyは小さくなければならない
        if not joints[upper][1] < joints[lower][1]:
            issues.append(
                AnatomyIssue(
                    "torso_order",
                    SEVERITY_MAJOR,
                    f"{upper}が{lower}より下に配置されています",
                    (upper, lower),
                )
            )
    return tuple(issues)


# {
# 責務: [ midline_x: 人物の中心線のx座標を首または骨盤から求める ]
# 処理: [ 1: 首があればそのxを使う, 2: 無ければ骨盤のxを使う, 3: どちらも無ければ None を返す ]
# 引数: [ joints: 関節名から座標への対応 ]
# 戻り値: [ float | None: 中心線のx座標、求められなければ None ]
# }
def midline_x(joints: Mapping[str, tuple[float, float]]) -> float | None:
    # 首を優先して中心線とする
    if "neck" in joints:
        return joints["neck"][0]
    # 首が無ければ骨盤を使う
    if "pelvis" in joints:
        return joints["pelvis"][0]
    return None


# {
# 責務: [ check_left_right_sides: 左右の関節が中心線の反対側に配置されているかを検査する ]
# 処理: [ 1: 中心線を求める, 2: 左右の対応する関節の組ごとに中心線からの符号を比べる, 3: 同じ側なら minor を記録する ]
# 引数: [ joints: 関節名から座標への対応 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_left_right_sides(joints: Mapping[str, tuple[float, float]]) -> tuple[AnatomyIssue, ...]:
    center = midline_x(joints)
    # 中心線が求められなければ左右の判定はしない
    if center is None:
        return ()
    issues: list[AnatomyIssue] = []
    for left_key, right_key in LEFT_RIGHT_PAIRS:
        # どちらかが欠けていれば対象外
        if left_key not in joints or right_key not in joints:
            continue
        left_offset = joints[left_key][0] - center
        right_offset = joints[right_key][0] - center
        # 中心線上にある関節は側を判定できないため対象外
        if abs(left_offset) < COINCIDENT_EPSILON or abs(right_offset) < COINCIDENT_EPSILON:
            continue
        # 左右が同じ側にあると、左右パーツの混線が疑われる
        if (left_offset > 0) == (right_offset > 0):
            issues.append(
                AnatomyIssue(
                    "left_right_mixup",
                    SEVERITY_MINOR,
                    f"{left_key}と{right_key}が中心線の同じ側にあります",
                    (left_key, right_key),
                )
            )
    return tuple(issues)


# {
# 責務: [ check_limb_connections: 肢の隣り合う関節が重なって連結が潰れていないかを検査する ]
# 処理: [ 1: 左右それぞれの肢の区間を順に見る, 2: 両端が存在し距離が許容未満なら major を記録する ]
# 引数: [ joints: 関節名から座標への対応 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_limb_connections(joints: Mapping[str, tuple[float, float]]) -> tuple[AnatomyIssue, ...]:
    issues: list[AnatomyIssue] = []
    for side in ("left", "right"):
        for proximal, distal in LIMB_SEGMENTS:
            a_key, b_key = f"{side}_{proximal}", f"{side}_{distal}"
            # 両端のどちらかが欠けていれば対象外
            if a_key not in joints or b_key not in joints:
                continue
            if distance(joints[a_key], joints[b_key]) < COINCIDENT_EPSILON:
                issues.append(
                    AnatomyIssue(
                        "limb_collapsed",
                        SEVERITY_MAJOR,
                        f"{a_key}と{b_key}が重なり、肢の連結が潰れています",
                        (a_key, b_key),
                    )
                )
    return tuple(issues)


# {
# 責務: [ check_symmetry: 左右の対応する肢の区間長が許容範囲内で一致するかを検査する ]
# 処理: [ 1: 区間ごとに左右の長さを求める, 2: 両方が正の長さなら大きい方と小さい方の比を求める, 3: 比が SYMMETRY_TOLERANCE を超えれば minor を記録する ]
# 引数: [ joints: 関節名から座標への対応 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_symmetry(joints: Mapping[str, tuple[float, float]]) -> tuple[AnatomyIssue, ...]:
    issues: list[AnatomyIssue] = []
    for proximal, distal in LIMB_SEGMENTS:
        left_keys = (f"left_{proximal}", f"left_{distal}")
        right_keys = (f"right_{proximal}", f"right_{distal}")
        # 左右どちらかの区間が欠けていれば対象外
        if not all(key in joints for key in (*left_keys, *right_keys)):
            continue
        left_length = distance(joints[left_keys[0]], joints[left_keys[1]])
        right_length = distance(joints[right_keys[0]], joints[right_keys[1]])
        shorter, longer = sorted((left_length, right_length))
        # 長さが0に近い区間は比が定義できないため対象外（連結の破綻は別規則で扱う）
        if shorter < COINCIDENT_EPSILON:
            continue
        ratio = longer / shorter
        if ratio > SYMMETRY_TOLERANCE:
            issues.append(
                AnatomyIssue(
                    "symmetry",
                    SEVERITY_MINOR,
                    f"左右の{proximal}から{distal}までの長さ比が{ratio:.2f}で許容値を超えています",
                    (*left_keys, *right_keys),
                )
            )
    return tuple(issues)


# {
# 責務: [ check_ratio_rules: 各比率規則について関節間距離の比が許容範囲内かを検査する ]
# 処理: [ 1: 規則ごとに分子と分母の距離を求める, 2: 分母が0に近い場合と関節欠損の場合は対象外にする, 3: 比が範囲外なら minor を記録する ]
# 引数: [ joints: 関節名から座標への対応, rules: 検査する比率規則の組 ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧 ]
# }
def check_ratio_rules(
    joints: Mapping[str, tuple[float, float]], rules: tuple[RatioRule, ...]
) -> tuple[AnatomyIssue, ...]:
    issues: list[AnatomyIssue] = []
    for rule in rules:
        keys = (*rule.numerator, *rule.denominator)
        # 必要な関節が欠けていれば対象外
        if not all(key in joints for key in keys):
            continue
        numerator = distance(joints[rule.numerator[0]], joints[rule.numerator[1]])
        denominator = distance(joints[rule.denominator[0]], joints[rule.denominator[1]])
        # 分母が0に近い比は定義できないため対象外
        if denominator < COINCIDENT_EPSILON:
            continue
        ratio = numerator / denominator
        if not rule.low <= ratio <= rule.high:
            issues.append(
                AnatomyIssue(
                    "ratio_range",
                    SEVERITY_MINOR,
                    f"{rule.name}が{ratio:.2f}で範囲{rule.low:.2f}〜{rule.high:.2f}の外です",
                    keys,
                )
            )
    return tuple(issues)


# {
# 責務: [ check_anatomy: 人物構造の入力を検証し、全ての人体整合性規則を適用して問題の一覧を返す ]
# 処理: [ 1: 入力の形式を検証する, 2: 肢本数・指本数を検査する, 3: 胴体の順序・左右の側・連結を検査する, 4: 左右対称性と比率範囲を検査する, 5: 検出した問題を検査順に連結して返す ]
# 引数: [ structure: 検査対象の人物構造, ratio_rules: 適用する比率規則の組（既定は DEFAULT_RATIO_RULES） ]
# 戻り値: [ tuple[AnatomyIssue, ...]: 検出した問題の一覧。問題が無ければ空の組 ]
# エラー: [ ValueError: 関節座標または本数の形式が不正 ]
# }
def check_anatomy(
    structure: BodyStructure,
    ratio_rules: tuple[RatioRule, ...] = DEFAULT_RATIO_RULES,
) -> tuple[AnatomyIssue, ...]:
    # 不正な入力は検査せずに例外で知らせる
    validate_structure(structure)
    joints = structure.joints
    return (
        check_limb_counts(structure.limb_counts)
        + check_finger_counts(structure.finger_counts)
        + check_torso_order(joints)
        + check_left_right_sides(joints)
        + check_limb_connections(joints)
        + check_symmetry(joints)
        + check_ratio_rules(joints, ratio_rules)
    )


# {
# 責務: [ highest_severity: 問題の一覧のうち最も重い重大度を返す ]
# 処理: [ 1: 問題が無ければ None を返す, 2: 重大度の順位が最大の値を選ぶ ]
# 引数: [ issues: 検査で得た問題の一覧 ]
# 戻り値: [ str | None: 最も重い重大度（critical/major/minor）、問題が無ければ None ]
# }
def highest_severity(issues: tuple[AnatomyIssue, ...]) -> str | None:
    # 問題が無い場合は重大度を持たない
    if not issues:
        return None
    return max((issue.severity for issue in issues), key=lambda s: SEVERITY_RANK[s])
