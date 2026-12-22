"""Expression Retouch の候補戦略と候補の採点・Top-N 選択（純粋ロジック）。

候補ごとの強さ（強度・denoise・マスク拡張）の計画と、評価値からの最終スコア・足切り・順位付けを行う。
評価値そのものは後続段階の評価器が与え、本モジュールは与えられた数値だけを扱う。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.expression_retouch.expression_presets import validate_number

# 同一性の下限（これ未満は identity_drift として足切りする）と、非対象変化の上限（超えたら足切り）。
DEFAULT_IDENTITY_MIN = 0.5
DEFAULT_NON_TARGET_MAX = 0.3
MAX_TOP_N = 3


# {
#   責務: [CandidateSpec: 候補1つ分の生成条件（強さの係数・denoise・マスク拡張・同一性重み）を保持する]
#   フィールド: [
#     label: 候補の識別名（一覧内で一意）
#     intensity_scale: 表情強度に掛ける係数（0 より大きく 1 以下）
#     denoise: 局所編集の denoise 量（0 以上 1 以下）
#     mask_grow_px: マスクを広げるピクセル数（0 以上）
#     identity_weight: 同一性保持の重み（0 以上 1 以下）
#   ]
#   処理: [
#     1: 各値の型と範囲を検証する
#   ]
#   エラー: [ValueError: いずれかの値が不正な場合]
# }
@dataclass(frozen=True)
class CandidateSpec:
    label: str
    intensity_scale: float
    denoise: float
    mask_grow_px: int
    identity_weight: float

    # {
    #   責務: [__post_init__: 生成直後に候補条件の値を検証する]
    #   処理: [
    #     1: label が空でない文字列か検証する
    #     2: intensity_scale を 0 より大きく 1 以下で検証する
    #     3: denoise と identity_weight を 0 以上 1 以下で検証する
    #     4: mask_grow_px を 0 以上の整数で検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label:
            raise ValueError("label は空でない文字列で指定してください")
        validate_number("intensity_scale", self.intensity_scale, 0.0, 1.0)
        if self.intensity_scale <= 0:
            raise ValueError("intensity_scale は 0 より大きい値で指定してください")
        validate_number("denoise", self.denoise, 0.0, 1.0)
        validate_number("identity_weight", self.identity_weight, 0.0, 1.0)
        if isinstance(self.mask_grow_px, bool) or not isinstance(self.mask_grow_px, int):
            raise ValueError("mask_grow_px は整数で指定してください")
        if self.mask_grow_px < 0:
            raise ValueError("mask_grow_px は 0 以上で指定してください")


# 候補の標準段（保守的・標準・強め）。順序は登録順（Top-N の優先順ではない）。
CANDIDATE_CONSERVATIVE = CandidateSpec(
    label="conservative", intensity_scale=0.6, denoise=0.30, mask_grow_px=0, identity_weight=1.0
)
CANDIDATE_STANDARD = CandidateSpec(
    label="standard", intensity_scale=0.8, denoise=0.45, mask_grow_px=4, identity_weight=1.0
)
CANDIDATE_STRONGER = CandidateSpec(
    label="stronger", intensity_scale=1.0, denoise=0.60, mask_grow_px=8, identity_weight=0.8
)

# 候補数ごとに使う段。1件は標準、2件は保守的と標準、3件は全段とする。
_LEVELS_BY_COUNT: dict[int, tuple[CandidateSpec, ...]] = {
    1: (CANDIDATE_STANDARD,),
    2: (CANDIDATE_CONSERVATIVE, CANDIDATE_STANDARD),
    3: (CANDIDATE_CONSERVATIVE, CANDIDATE_STANDARD, CANDIDATE_STRONGER),
}


# {
#   責務: [CandidatePlan: 1候補の実行条件（適用後の強度と編集パラメータ）を保持する]
#   フィールド: [
#     label: 候補の識別名
#     intensity: 強度係数を適用した表情強度（0 以上 1 以下）
#     denoise: 局所編集の denoise 量
#     mask_grow_px: マスクを広げるピクセル数
#     identity_weight: 同一性保持の重み
#   ]
#   処理: [
#     1: CandidateSpec と表情強度から、各値を確定する
#   ]
# }
@dataclass(frozen=True)
class CandidatePlan:
    label: str
    intensity: float
    denoise: float
    mask_grow_px: int
    identity_weight: float


# {
#   責務: [plan_candidates: 表情強度と候補数から、候補ごとの実行条件を決める]
#   処理: [
#     1: 候補数が 1 以上 3 以下の整数か検証する
#     2: 表情強度が 0 以上 1 以下か検証する
#     3: 候補数に応じた段を取り出す
#     4: 各段について強度を min(1, 強度 × 係数) で確定する
#   ]
#   引数: [
#     intensity: 表情強度（0 以上 1 以下）
#     candidate_count: 候補数（1 以上 3 以下）
#   ]
#   戻り値: [保守的な順に並んだ CandidatePlan のタプル]
#   エラー: [ValueError: 候補数・強度が不正な場合]
# }
def plan_candidates(intensity: float, candidate_count: int) -> tuple[CandidatePlan, ...]:
    if isinstance(candidate_count, bool) or not isinstance(candidate_count, int):
        raise ValueError("candidate_count は整数で指定してください")
    if candidate_count not in _LEVELS_BY_COUNT:
        raise ValueError("candidate_count は 1 以上 3 以下で指定してください")
    validate_number("intensity", intensity, 0.0, 1.0)
    plans: list[CandidatePlan] = []
    for spec in _LEVELS_BY_COUNT[candidate_count]:
        # 強度は 1.0 を超えないように丸める
        scaled = min(1.0, intensity * spec.intensity_scale)
        plans.append(
            CandidatePlan(
                label=spec.label,
                intensity=scaled,
                denoise=spec.denoise,
                mask_grow_px=spec.mask_grow_px,
                identity_weight=spec.identity_weight,
            )
        )
    return tuple(plans)


# {
#   責務: [CandidateScores: 1候補の評価値を保持し、最終スコアを計算する]
#   フィールド: [
#     label: 候補の識別名
#     expression_match: 目標表情への一致度（0 以上 1 以下、高いほど良い）
#     identity_preservation: 同一性の保持度（0 以上 1 以下、高いほど良い）
#     locality: 編集が必要領域に収まっている度合い（0 以上 1 以下、高いほど良い）
#     visual_quality: 画質（0 以上 1 以下、高いほど良い）
#     non_target_change: 非対象領域（背景・衣装・髪など）の変化量（0 以上 1 以下、低いほど良い）
#     artifact_penalty: 破綻の度合い（0 以上 1 以下、低いほど良い）
#   ]
#   処理: [
#     1: 各評価値の型と範囲を検証する
#     2: final_score で正の項の和から負の項を引く
#   ]
#   エラー: [ValueError: label や評価値が不正な場合]
# }
@dataclass(frozen=True)
class CandidateScores:
    label: str
    expression_match: float
    identity_preservation: float
    locality: float
    visual_quality: float
    non_target_change: float
    artifact_penalty: float

    # {
    #   責務: [__post_init__: 生成直後に label と全評価値を検証する]
    #   処理: [
    #     1: label が空でない文字列か検証する
    #     2: 各評価値が 0 以上 1 以下の数値か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label:
            raise ValueError("label は空でない文字列で指定してください")
        for name in (
            "expression_match",
            "identity_preservation",
            "locality",
            "visual_quality",
            "non_target_change",
            "artifact_penalty",
        ):
            validate_number(name, getattr(self, name), 0.0, 1.0)

    # {
    #   責務: [final_score: 評価値から最終スコアを求める]
    #   処理: [
    #     1: 表情一致・同一性・局所性・画質を加算する
    #     2: 非対象変化と破綻の度合いを減算する
    #   ]
    #   引数: []
    #   戻り値: [最終スコア（おおむね -1 から 3 の範囲）]
    # }
    @property
    def final_score(self) -> float:
        positive = (
            self.expression_match + self.identity_preservation + self.locality + self.visual_quality
        )
        return positive - self.non_target_change - self.artifact_penalty


# {
#   責務: [RankedCandidate: 採点済みの候補1件（順位・最終スコア・足切り理由）を保持する]
#   フィールド: [
#     label: 候補の識別名
#     final_score: 最終スコア
#     rank: 採用候補内の順位（1 始まり。足切りされた候補は 0）
#     reject_reasons: 足切りの理由（空なら採用）
#   ]
#   処理: [
#     1: 評価値から最終スコアと足切り理由を確定する
#   ]
# }
@dataclass(frozen=True)
class RankedCandidate:
    label: str
    final_score: float
    rank: int
    reject_reasons: tuple[str, ...]


# {
#   責務: [RankingResult: 採用 Top-N と足切りされた候補を分けて保持する]
#   フィールド: [
#     top: 採用候補を最終スコアの高い順に並べた、Top-N までの RankedCandidate
#     rejected: 足切りされた候補（ラベル順）
#   ]
#   処理: [
#     1: rank_candidates の結果を保持する
#   ]
# }
@dataclass(frozen=True)
class RankingResult:
    top: tuple[RankedCandidate, ...]
    rejected: tuple[RankedCandidate, ...]


# {
#   責務: [reject_reasons_for: 評価値が足切り条件に当たる理由を列挙する]
#   処理: [
#     1: 同一性保持が下限未満なら identity_drift を加える
#     2: 非対象変化が上限を超えたら non_target_change を加える
#   ]
#   引数: [
#     scores: 判定対象の評価値
#     identity_min: 同一性保持の下限
#     non_target_max: 非対象変化の上限
#   ]
#   戻り値: [足切り理由の名前のタプル（該当なしは空）]
# }
def reject_reasons_for(
    scores: CandidateScores,
    identity_min: float = DEFAULT_IDENTITY_MIN,
    non_target_max: float = DEFAULT_NON_TARGET_MAX,
) -> tuple[str, ...]:
    reasons: list[str] = []
    if scores.identity_preservation < identity_min:
        reasons.append("identity_drift")
    if scores.non_target_change > non_target_max:
        reasons.append("non_target_change")
    return tuple(reasons)


# {
#   責務: [rank_candidates: 候補を足切りし、採用候補を最終スコアで順位付けして Top-N を選ぶ]
#   処理: [
#     1: top_n が 1 以上 3 以下の整数か検証する
#     2: 候補のラベルが一意か検証する
#     3: 各候補の足切り理由を求める
#     4: 足切りされていない候補を最終スコアの高い順（同点はラベル順）に並べる
#     5: 上位 top_n 件に順位を付け、足切りされた候補はラベル順に分ける
#   ]
#   引数: [
#     candidates: 評価済みの候補の列
#     top_n: 採用する上位件数（1 以上 3 以下）
#     identity_min: 同一性保持の下限
#     non_target_max: 非対象変化の上限
#   ]
#   戻り値: [RankingResult]
#   エラー: [ValueError: top_n が不正、またはラベルが重複する場合]
# }
def rank_candidates(
    candidates: Sequence[CandidateScores],
    top_n: int,
    identity_min: float = DEFAULT_IDENTITY_MIN,
    non_target_max: float = DEFAULT_NON_TARGET_MAX,
) -> RankingResult:
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= MAX_TOP_N:
        raise ValueError(f"top_n は 1 以上 {MAX_TOP_N} 以下の整数で指定してください")
    labels = [scores.label for scores in candidates]
    if len(set(labels)) != len(labels):
        raise ValueError("候補のラベルが重複しています")

    accepted: list[CandidateScores] = []
    rejected: list[RankedCandidate] = []
    for scores in candidates:
        reasons = reject_reasons_for(scores, identity_min, non_target_max)
        if reasons:
            rejected.append(RankedCandidate(scores.label, scores.final_score, 0, reasons))
        else:
            accepted.append(scores)

    # 最終スコアの高い順、同点はラベルの昇順で決定的に並べる
    accepted.sort(key=lambda item: (-item.final_score, item.label))
    top = tuple(
        RankedCandidate(item.label, item.final_score, index + 1, ())
        for index, item in enumerate(accepted[:top_n])
    )
    rejected.sort(key=lambda item: item.label)
    return RankingResult(top=top, rejected=tuple(rejected))
