"""モデル系統ごとのTraining Profileの既定値・手動上書き・系統補正を純粋に決める。

I/O・GUI・学習実行は行わない。判定済みの系統値と入力値から、推奨設定を返すだけ。
系統の判定（detector）は model_family_registry が担い、ここでは判定結果の文字列を受け取る。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from src.comfyui_support_tools.shared.model_identity import ModelFamily

# 系統が分からない時に使う家族値（model_family_registry の UNKNOWN_FAMILY と同じ値）
UNKNOWN_PROFILE_FAMILY = ModelFamily.UNKNOWN.value
# 上書きと補正の対象になるフィールド名
PROFILE_FIELDS = ("rank", "learning_rate", "resolution", "precision")
# 手動で選べる精度。学習はfp16を既定とし、fp32は問題の切り分け用に許す（bf16はGTX 1080で使えない）
PRECISION_CHOICES = ("fp16", "fp32")
# 解像度は潜在空間の都合で64の倍数にそろえる
RESOLUTION_STEP = 64


# {
#   責務: [
#     TrainingProfile: 1つの学習条件の推奨値をまとめる不変のデータ
#   ]
#   フィールド: [
#     rank: LoRAのrank（1以上の整数）
#     learning_rate: 学習率（0より大きい値）
#     resolution: 解像度（64の倍数の正の整数）
#     precision: 計算精度（fp16 または fp32）
#   ]
# }
@dataclass(frozen=True)
class TrainingProfile:
    """系統ごとの推奨学習条件を表す不変データ。"""

    rank: int
    learning_rate: float
    resolution: int
    precision: str


# {
#   責務: [
#     ProfileSelection: 選ばれたprofileと、その系統・由来・上書きされた項目を保持する
#   ]
#   フィールド: [
#     profile: 上書きまで済んだ最終のTrainingProfile
#     family: 使う系統の値（不明ならunknown）
#     source: 系統の由来（manual・detected・fallback のいずれか）
#     reason: 選択理由の説明文
#     overridden_fields: 手動上書きで値が決まったフィールド名の集合
#   ]
# }
@dataclass(frozen=True)
class ProfileSelection:
    """Training Profileの選択結果を表す不変データ。"""

    profile: TrainingProfile
    family: str
    source: str
    reason: str
    overridden_fields: frozenset[str] = field(default_factory=frozenset)


# 系統ごとの既定値。値は既存の学習UIの既定（rank 16・学習率 1e-4）に合わせ、解像度だけ系統に応じて変える。
# 実機での検証はまだ無いので、ここの値は初期値であり推奨値として確定したものではない。
FAMILY_PROFILES: Mapping[str, TrainingProfile] = {
    ModelFamily.SD_1_5.value: TrainingProfile(
        rank=16, learning_rate=1e-4, resolution=512, precision="fp16"
    ),
    ModelFamily.SDXL.value: TrainingProfile(
        rank=16, learning_rate=1e-4, resolution=1024, precision="fp16"
    ),
}

# プロファイルが無い系統・不明な系統で使う安全な基本値（SD1.5の既定と同じ）
BASE_PROFILE = TrainingProfile(rank=16, learning_rate=1e-4, resolution=512, precision="fp16")


# {
#   責務: [
#     _check_override: 1つの上書き値が型と範囲の条件を満たすかを確かめる
#   ]
#   処理: [
#     1: フィールド名が上書き可能な名前かを確かめる
#     2: 値の型を確かめる（boolは整数として扱わない）
#     3: 値の範囲を確かめる（解像度は64の倍数）
#     4: 問題が無ければ値をそのまま返す
#   ]
#   引数: [
#     name: フィールド名
#     value: 上書きしようとする値
#   ]
#   戻り値: [
#     object: 検証済みの値
#   ]
#   エラー: [
#     ValueError: 未知のフィールド名・型違い・範囲外の場合
#   ]
# }
def _check_override(name: str, value: object) -> object:
    """上書き値の型と範囲を検証して返す。"""
    if name not in PROFILE_FIELDS:
        raise ValueError(f"上書きできない項目です: {name}")
    if name in ("rank", "resolution"):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} は1以上の整数にしてください: {value!r}")
        if name == "resolution" and value % RESOLUTION_STEP != 0:
            raise ValueError(f"resolution は{RESOLUTION_STEP}の倍数にしてください: {value!r}")
    elif name == "learning_rate":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"learning_rate は0より大きい数にしてください: {value!r}")
    elif name == "precision":
        if value not in PRECISION_CHOICES:
            raise ValueError(
                f"precision は {PRECISION_CHOICES} のいずれかにしてください: {value!r}"
            )
    return value


# {
#   責務: [
#     apply_overrides: 手動の上書き値を検証してprofileへ反映する
#   ]
#   処理: [
#     1: 上書き値の各項目を検証する
#     2: 検証済みの値でprofileの該当項目を置き換えた新しいprofileを作る
#   ]
#   引数: [
#     profile: 上書き前のTrainingProfile
#     overrides: フィールド名から上書き値への対応（空ならprofileをそのまま返す）
#   ]
#   戻り値: [
#     TrainingProfile: 上書き後の新しいprofile（引数は変更しない）
#   ]
#   エラー: [
#     ValueError: 未知のフィールド名・型違い・範囲外の上書きがある場合
# }
def apply_overrides(profile: TrainingProfile, overrides: Mapping[str, object]) -> TrainingProfile:
    """手動の上書き値を検証し、profileの該当項目を置き換えて返す。"""
    checked = {name: _check_override(name, value) for name, value in overrides.items()}
    return replace(profile, **checked)


# {
#   責務: [
#     resolve_profile: 手動選択・判定系統・上書きからTraining Profileを決める
#   ]
#   処理: [
#     1: 手動選択があればそれを系統として採用する（由来 manual）
#     2: 手動選択が無く判定系統がプロファイル定義済みならそれを採用する（由来 detected）
#     3: それ以外は不明系統として基本値を使う（由来 fallback）
#     4: 系統に対応するprofileを選び、手動上書きを反映する
#     5: 上書きされた項目名と選択理由を記録する
#   ]
#   引数: [
#     detected_family: 判定済みの系統値（不明や判定なしはNone）
#     manual_family: 利用者が手動で選んだ系統値（無ければNone）
#     overrides: 手動上書きのフィールド名から値への対応
#   ]
#   戻り値: [
#     ProfileSelection: 選択結果
#   ]
#   エラー: [
#     ValueError: 上書き値が不正な場合（手動選択の系統値は文字列であれば受け付ける）
# }
def resolve_profile(
    detected_family: str | None,
    manual_family: str | None = None,
    overrides: Mapping[str, object] | None = None,
) -> ProfileSelection:
    """系統と上書きからTraining Profileを決めて選択結果を返す。"""
    if manual_family is not None:
        family = manual_family
        source = "manual"
        base = FAMILY_PROFILES.get(family, BASE_PROFILE)
        reason = f"手動で系統 {family} を選択しました。"
        if family not in FAMILY_PROFILES:
            reason += " この系統の既定値は未定義のため基本値を使います。"
    elif detected_family is not None and detected_family in FAMILY_PROFILES:
        family = detected_family
        source = "detected"
        base = FAMILY_PROFILES[family]
        reason = f"判定された系統 {family} の既定値を使います。"
    else:
        family = UNKNOWN_PROFILE_FAMILY
        source = "fallback"
        base = BASE_PROFILE
        reason = "系統を判定できないため基本値を使います。手動で系統を選べます。"

    applied = dict(overrides or {})
    profile = apply_overrides(base, applied)
    if applied:
        reason += " 手動上書き: " + ", ".join(sorted(applied)) + "。"
    return ProfileSelection(
        profile=profile,
        family=family,
        source=source,
        reason=reason,
        overridden_fields=frozenset(applied),
    )


# {
#   責務: [
#     apply_family_correction: Strategy Resolverの結果へ系統の補正を掛ける
#   ]
#   処理: [
#     1: 手動上書きされた項目は手動値を採用する
#     2: Strategy Resolverが値を決めていない項目（欠損・None）は系統の値で埋める
#     3: Strategy Resolverが決めた値とそれ以外の項目は変更せず残す
#   ]
#   引数: [
#     strategy: Strategy Resolverの結果（フィールド名から値への対応）
#     selection: resolve_profileの選択結果
#   ]
#   戻り値: [
#     dict[str, object]: 補正後の新しい辞書（引数は変更しない）
#   ]
# }
def apply_family_correction(
    strategy: Mapping[str, object], selection: ProfileSelection
) -> dict[str, object]:
    """Strategy Resolverの結果へ系統の補正を掛けた新しい辞書を返す。"""
    corrected = dict(strategy)
    profile_values = {name: getattr(selection.profile, name) for name in PROFILE_FIELDS}
    for name in PROFILE_FIELDS:
        if name in selection.overridden_fields:
            corrected[name] = profile_values[name]
        elif corrected.get(name) is None:
            corrected[name] = profile_values[name]
    return corrected
