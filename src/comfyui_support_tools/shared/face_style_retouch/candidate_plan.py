"""Face Style Retouch の品質ティア別の候補数計画と、失敗理由ごとの局所repair経路を決める純粋ロジック。

Fast / Standard / Quality / Overnight の各ティアで使う backend 数・候補数・Top-K・repair 回数を表で決める。
評価で出た失敗理由（hard reject 等）に対応する局所repairの種類も表で返す。
生成や評価は行わず、計画の値と検証だけを行う。
"""

from __future__ import annotations

from dataclasses import dataclass

# 品質ティア。Issue #384 の Fast / Standard / Quality / Overnight に対応する。
TIER_FAST = "fast"
TIER_STANDARD = "standard"
TIER_QUALITY = "quality"
TIER_OVERNIGHT = "overnight"
TIERS = frozenset({TIER_FAST, TIER_STANDARD, TIER_QUALITY, TIER_OVERNIGHT})

# 失敗理由コード。evaluation_contract の hard reject と、Issue の「Local repair」の失敗種別に対応する。
FAILURE_IDENTITY_DRIFT = "identity_drift"
FAILURE_EXPRESSION_DRIFT = "expression_drift"
FAILURE_HAIR_CHANGED = "hair_changed"
FAILURE_BOUNDARY_SEAM = "boundary_seam"
FAILURE_SKIN_TONE_MISMATCH = "skin_tone_mismatch"
FAILURE_STYLE_TOO_WEAK = "style_too_weak"
# 失敗理由ごとの局所repair経路。全画像の再生成ではなく顔領域だけを直す経路を指す。
REPAIR_ROUTES = {
    FAILURE_IDENTITY_DRIFT: "lower_denoise_and_anchor_identity",
    FAILURE_EXPRESSION_DRIFT: "restore_expression_via_expression_retouch",
    FAILURE_HAIR_CHANGED: "freeze_hair_and_reedit_face",
    FAILURE_BOUNDARY_SEAM: "narrow_boundary_repair",
    FAILURE_SKIN_TONE_MISMATCH: "local_color_harmonization",
    FAILURE_STYLE_TOO_WEAK: "raise_style_strength_in_face_region",
}


# {
#   責務: [CandidatePlan: 品質ティアごとの backend 数・候補数・Top-K・repair 回数と追加手順を表す]
#   フィールド: [
#     tier: 品質ティア
#     backend_count: 使う backend の数
#     candidates_per_backend: backend ごとの候補数
#     top_k: 最終比較に残す候補数
#     repair_rounds: 局所repairを試す最大回数
#     compare_backends: 複数 backend の結果を比較するか
#     use_reference_variants: reference あり・なしの両方を作るか
#     global_rerank: 画像全体で再順位付けするか
#   ]
#   処理: [1: 生成時に値の範囲と Top-K の上限を検証する]
#   補足: [Top-K は全候補数以下でなければならない]
# }
@dataclass(frozen=True)
class CandidatePlan:
    tier: str
    backend_count: int
    candidates_per_backend: int
    top_k: int
    repair_rounds: int
    compare_backends: bool
    use_reference_variants: bool
    global_rerank: bool

    # {
    #   責務: [__post_init__: 候補計画の数値と Top-K の関係を検証する]
    #   処理: [
    #     1: backend 数・候補数・Top-K が1以上の整数か確認する
    #     2: repair 回数が0以上の整数か確認する
    #     3: Top-K が全候補数以下か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 数値が不正、または Top-K が全候補数を超える場合]
    # }
    def __post_init__(self) -> None:
        for name in ("backend_count", "candidates_per_backend", "top_k"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} は1以上の整数で指定してください")
        if isinstance(self.repair_rounds, bool) or not isinstance(self.repair_rounds, int):
            raise ValueError("repair_rounds は整数で指定してください")
        if self.repair_rounds < 0:
            raise ValueError("repair_rounds は0以上で指定してください")
        if self.top_k > self.total_candidates:
            raise ValueError("top_k は全候補数以下で指定してください")

    # {
    #   責務: [total_candidates: 計画で作る候補の総数を返す]
    #   処理: [1: backend 数と backend ごとの候補数を掛ける]
    #   引数: []
    #   戻り値: [候補の総数]
    # }
    @property
    def total_candidates(self) -> int:
        return self.backend_count * self.candidates_per_backend


# ティアごとの計画表。Fast は1 backend・少数候補、Overnight は複数 backend と再順位付けを使う。
_TIER_PLANS = {
    TIER_FAST: CandidatePlan(
        tier=TIER_FAST,
        backend_count=1,
        candidates_per_backend=1,
        top_k=1,
        repair_rounds=0,
        compare_backends=False,
        use_reference_variants=False,
        global_rerank=False,
    ),
    TIER_STANDARD: CandidatePlan(
        tier=TIER_STANDARD,
        backend_count=1,
        candidates_per_backend=3,
        top_k=1,
        repair_rounds=1,
        compare_backends=False,
        use_reference_variants=False,
        global_rerank=False,
    ),
    TIER_QUALITY: CandidatePlan(
        tier=TIER_QUALITY,
        backend_count=2,
        candidates_per_backend=4,
        top_k=2,
        repair_rounds=2,
        compare_backends=True,
        use_reference_variants=False,
        global_rerank=False,
    ),
    TIER_OVERNIGHT: CandidatePlan(
        tier=TIER_OVERNIGHT,
        backend_count=3,
        candidates_per_backend=4,
        top_k=3,
        repair_rounds=3,
        compare_backends=True,
        use_reference_variants=True,
        global_rerank=True,
    ),
}


# {
#   責務: [plan_candidates: 品質ティアに対応する候補計画を返す]
#   処理: [
#     1: ティアが既知の値か確認する
#     2: ティアの計画表から該当する計画を取り出す
#   ]
#   引数: [tier: 品質ティア]
#   戻り値: [CandidatePlan: 該当ティアの候補計画]
#   エラー: [ValueError: 未知のティアの場合]
# }
def plan_candidates(tier: str) -> CandidatePlan:
    if tier not in TIERS:
        raise ValueError(f"未知の品質ティアです: {tier!r}")
    return _TIER_PLANS[tier]


# {
#   責務: [route_local_repair: 失敗理由に対応する局所repairの経路名を返す]
#   処理: [
#     1: 失敗理由が既知のコードか確認する
#     2: repair 経路の表から経路名を取り出す
#   ]
#   引数: [failure: 失敗理由コード]
#   戻り値: [局所repairの経路名]
#   エラー: [ValueError: 未知の失敗理由の場合]
# }
def route_local_repair(failure: str) -> str:
    if failure not in REPAIR_ROUTES:
        raise ValueError(f"未知の失敗理由です: {failure!r}")
    return REPAIR_ROUTES[failure]
