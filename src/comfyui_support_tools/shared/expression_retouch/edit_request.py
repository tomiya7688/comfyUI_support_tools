"""Expression Retouch の編集要求・編集領域・編集計画（純粋ロジック）。

表情の目標から、編集してよい顔領域（目・眉・口・頬・涙）を決め、対象外のパラメータを中立へ戻す。
画像・マスク・モデルを扱わず、同じ入力から必ず同じ計画を返す。
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from comfyui_support_tools.shared.expression_retouch.expression_presets import (
    PARAMETER_SPECS,
    ExpressionParameters,
    ExpressionTarget,
    changed_parameters,
    validate_number,
)

# 編集領域（内部名）。FaceRegions の最低限の一覧に対応する。
REGION_FULL_FACE = "full_face"
REGION_LEFT_EYE = "left_eye"
REGION_RIGHT_EYE = "right_eye"
REGION_EYEBROWS = "eyebrows"
REGION_MOUTH = "mouth"
REGION_CHEEKS = "cheeks"
REGION_TEAR = "tear_region"
FACE_REGIONS = frozenset(
    {
        REGION_FULL_FACE,
        REGION_LEFT_EYE,
        REGION_RIGHT_EYE,
        REGION_EYEBROWS,
        REGION_MOUTH,
        REGION_CHEEKS,
        REGION_TEAR,
    }
)

# UI の選択グループから編集領域への対応。face_all は顔全体（制限なし）を表す。
SELECTION_GROUPS: dict[str, frozenset[str]] = {
    "face_all": frozenset({REGION_FULL_FACE}),
    "eyes": frozenset({REGION_LEFT_EYE, REGION_RIGHT_EYE}),
    "eyebrows": frozenset({REGION_EYEBROWS}),
    "mouth": frozenset({REGION_MOUTH}),
    "left_eye": frozenset({REGION_LEFT_EYE}),
    "right_eye": frozenset({REGION_RIGHT_EYE}),
}

# 表情パラメータが影響する編集領域。視線は両目に関わるため、両方の目を必要とする。
PARAMETER_REGIONS: dict[str, frozenset[str]] = {
    "smile_strength": frozenset({REGION_MOUTH}),
    "mouth_open": frozenset({REGION_MOUTH}),
    "mouth_asymmetry": frozenset({REGION_MOUTH}),
    "eye_openness_left": frozenset({REGION_LEFT_EYE}),
    "eye_openness_right": frozenset({REGION_RIGHT_EYE}),
    "eyebrow_raise_left": frozenset({REGION_EYEBROWS}),
    "eyebrow_raise_right": frozenset({REGION_EYEBROWS}),
    "eyebrow_inward": frozenset({REGION_EYEBROWS}),
    "blush_strength": frozenset({REGION_CHEEKS}),
    "tear_strength": frozenset({REGION_TEAR}),
    "gaze_x": frozenset({REGION_LEFT_EYE, REGION_RIGHT_EYE}),
    "gaze_y": frozenset({REGION_LEFT_EYE, REGION_RIGHT_EYE}),
}

# 編集方式。anime は線画・セル塗りの維持、photo は肌・歯・口内の破綻防止を重視する。
STYLE_ANIME = "anime"
STYLE_PHOTO = "photo"
STYLE_MODES = frozenset({STYLE_ANIME, STYLE_PHOTO})

# 候補数の範囲と、同一性保持の強さの範囲。
MIN_CANDIDATE_COUNT = 1
MAX_CANDIDATE_COUNT = 3
MAX_SEED = 2**32 - 1
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


# {
#   責務: [resolve_selection: UI の選択グループ名を編集領域の集合へ展開する]
#   処理: [
#     1: 各グループ名が既知か確認する
#     2: 対応する編集領域の和集合を作る
#   ]
#   引数: [selection: 選択グループ名の列（空は未指定）]
#   戻り値: [編集領域の frozenset（未指定なら空集合）]
#   エラー: [ValueError: 未知のグループ名がある場合]
# }
def resolve_selection(selection: Sequence[str]) -> frozenset[str]:
    regions: set[str] = set()
    for group in selection:
        if group not in SELECTION_GROUPS:
            raise ValueError(f"未知の選択グループです: {group!r}")
        regions |= SELECTION_GROUPS[group]
    return frozenset(regions)


# {
#   責務: [derive_minimal_regions: 中立から変化した項目から必要最小限の編集領域を求める]
#   処理: [
#     1: 変化している項目を取り出す
#     2: 各項目が属する編集領域の和集合を作る
#   ]
#   引数: [params: 表情の目標パラメータ]
#   戻り値: [必要な編集領域の frozenset（変化が無ければ空集合）]
# }
def derive_minimal_regions(params: ExpressionParameters) -> frozenset[str]:
    regions: set[str] = set()
    for name in changed_parameters(params):
        regions |= PARAMETER_REGIONS[name]
    return frozenset(regions)


# {
#   責務: [restrict_parameters: 許可された領域の外に属する項目を中立へ戻す]
#   処理: [
#     1: 許可集合に FULL_FACE が含まれるなら制限せず返す
#     2: 変化している項目を定義順に確認する
#     3: 必要領域がすべて許可内に無い項目を中立へ戻し、名前を記録する
#   ]
#   引数: [params: 表情の目標パラメータ, allowed: 許可する編集領域の集合]
#   戻り値: [(制限後のパラメータ, 戻した項目名のタプル) の組]
# }
def restrict_parameters(
    params: ExpressionParameters, allowed: frozenset[str]
) -> tuple[ExpressionParameters, tuple[str, ...]]:
    if REGION_FULL_FACE in allowed:
        return params, ()
    dropped: list[str] = []
    changes: dict[str, float] = {}
    for name in changed_parameters(params):
        # 必要な領域がすべて許可されている項目だけを残す
        if not PARAMETER_REGIONS[name] <= allowed:
            dropped.append(name)
            changes[name] = PARAMETER_SPECS[name][2]
    return replace(params, **changes), tuple(dropped)


# {
#   責務: [ExpressionEditRequest: 画像1枚に対する表情編集の入力条件を保持し、検証する]
#   フィールド: [
#     source_sha256: 元画像のSHA-256（小文字16進64文字）
#     target: 表情の目標（プリセットと強度、自然文の元文）
#     region_selection: UI で選んだ編集グループ名の列（空は自動）
#     style_mode: 編集方式（anime / photo）
#     identity_strength: 同一性保持の強さ（0 以上 1 以下）
#     candidate_count: 生成する候補数（1 以上 3 以下）
#     seed: 乱数の種（0 以上 2^32-1 以下）
#   ]
#   処理: [
#     1: 元画像ハッシュの形式を検証する
#     2: 目標の型、選択グループ、編集方式を検証する
#     3: 同一性保持の強さ、候補数、seed の範囲を検証する
#   ]
#   エラー: [ValueError: いずれかの入力が不正な場合]
# }
@dataclass(frozen=True)
class ExpressionEditRequest:
    source_sha256: str
    target: ExpressionTarget
    region_selection: tuple[str, ...] = ()
    style_mode: str = STYLE_ANIME
    identity_strength: float = 0.8
    candidate_count: int = 3
    seed: int = 0

    # {
    #   責務: [__post_init__: 生成直後に全入力値の型と範囲を検証する]
    #   処理: [
    #     1: source_sha256 が小文字16進64文字か検証する
    #     2: target が ExpressionTarget か検証する
    #     3: region_selection の各グループ名が既知か検証する
    #     4: style_mode が既知の方式か検証する
    #     5: identity_strength・candidate_count・seed の範囲を検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの入力が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.source_sha256, str) or not _SHA256_PATTERN.fullmatch(
            self.source_sha256
        ):
            raise ValueError("source_sha256 は小文字16進64文字で指定してください")
        if not isinstance(self.target, ExpressionTarget):
            raise ValueError("target は ExpressionTarget で指定してください")
        # 未知のグループ名は resolve_selection が ValueError にする
        resolve_selection(self.region_selection)
        if self.style_mode not in STYLE_MODES:
            raise ValueError(f"未知の編集方式です: {self.style_mode!r}")
        validate_number("identity_strength", self.identity_strength, 0.0, 1.0)
        if isinstance(self.candidate_count, bool) or not isinstance(self.candidate_count, int):
            raise ValueError("candidate_count は整数で指定してください")
        if not MIN_CANDIDATE_COUNT <= self.candidate_count <= MAX_CANDIDATE_COUNT:
            raise ValueError(
                f"candidate_count は {MIN_CANDIDATE_COUNT} 以上 {MAX_CANDIDATE_COUNT} 以下で指定してください"
            )
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed は整数で指定してください")
        if not 0 <= self.seed <= MAX_SEED:
            raise ValueError(f"seed は 0 以上 {MAX_SEED} 以下で指定してください")


# {
#   責務: [ExpressionEditPlan: 表情編集で実際に変更する領域とパラメータを保持する]
#   フィールド: [
#     style_mode: 編集方式（anime / photo）
#     parameters: 領域制限後の表情パラメータ
#     edit_regions: 変更が必要な編集領域（ソート済みのタプル）
#     dropped_parameters: 選択領域の外だったため中立へ戻したパラメータ名
#   ]
#   処理: [
#     1: 編集領域の制限後パラメータから必要領域を導く
#   ]
#   補足: [edit_regions が空の計画は、編集すべき変化が無いことを表す]
# }
@dataclass(frozen=True)
class ExpressionEditPlan:
    style_mode: str
    parameters: ExpressionParameters
    edit_regions: tuple[str, ...]
    dropped_parameters: tuple[str, ...]

    # {
    #   責務: [is_noop: 編集すべき変化が無い計画かを判定する]
    #   処理: [
    #     1: edit_regions が空か確認する
    #   ]
    #   引数: []
    #   戻り値: [編集領域が無ければ True]
    # }
    @property
    def is_noop(self) -> bool:
        return not self.edit_regions


# {
#   責務: [build_edit_plan: 編集要求から、変更する領域とパラメータを決める]
#   処理: [
#     1: 目標の強度適用後パラメータを取得する
#     2: 選択領域を求め、未指定なら制限しない（FULL_FACE）とする
#     3: 許可外のパラメータを中立へ戻す
#     4: 制限後のパラメータから必要な編集領域を導く
#   ]
#   引数: [request: 検証済みの ExpressionEditRequest]
#   戻り値: [ExpressionEditPlan]
# }
def build_edit_plan(request: ExpressionEditRequest) -> ExpressionEditPlan:
    target_params = request.target.parameters()
    selection = resolve_selection(request.region_selection)
    # 未指定は顔全体を許可する（制限なし）
    allowed = selection if selection else frozenset({REGION_FULL_FACE})
    restricted, dropped = restrict_parameters(target_params, allowed)
    regions = derive_minimal_regions(restricted)
    return ExpressionEditPlan(
        style_mode=request.style_mode,
        parameters=restricted,
        edit_regions=tuple(sorted(regions)),
        dropped_parameters=dropped,
    )
