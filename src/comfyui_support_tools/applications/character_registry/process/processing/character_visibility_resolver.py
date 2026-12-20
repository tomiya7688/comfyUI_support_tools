from __future__ import annotations

from dataclasses import dataclass

from src.comfyui_support_tools.shared.contracts.character_profile_validation import (
    validate_text_tuple,
)

# 見える可能性を示す根拠（カメラ・姿勢・衣服形状・動き）
VISIBILITY_EVIDENCE = frozenset(
    {
        "low_camera",
        "high_camera",
        "sitting",
        "crouching",
        "lying",
        "skirt_geometry",
        "movement",
        "garment_opening",
    }
)
# 透ける可能性を示す根拠（素材・濡れ・逆光）
TRANSPARENCY_EVIDENCE = frozenset({"sheer", "wet", "backlight", "thin_fabric"})
# 判定結果のaction値
VISIBILITY_ACTIONS = ("inject", "omit", "uncertain")


# {
#   責務: [VisibilityContext: 生成条件から見え方の根拠と明示指定の隠し属性を保持する]
#   フィールド: [evidence: 既知の見える/透ける根拠の集合, explicit_attributes: ユーザーが明示した隠し属性]
# }
@dataclass(frozen=True)
class VisibilityContext:
    evidence: tuple[str, ...] = ()
    explicit_attributes: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 根拠トークンと明示指定の形式を検証する]
    #   処理: [tuple型と空でない文字列を確認し, 未知の根拠トークンを拒否する]
    #   引数: [self: 検証対象のcontext]
    #   戻り値: []
    #   エラー: [ValueError: 未知の根拠トークンや不正な文字列が含まれる場合]
    # }
    def __post_init__(self) -> None:
        validate_text_tuple("evidence", self.evidence)
        validate_text_tuple("explicit_attributes", self.explicit_attributes)
        unknown = set(self.evidence) - VISIBILITY_EVIDENCE - TRANSPARENCY_EVIDENCE
        if unknown:
            raise ValueError(f"未知の見え方根拠です: {sorted(unknown)}")


# {
#   責務: [VisibilityDecision: 隠し属性1件の挿入判定と理由を保持する]
#   フィールド: [target_attribute: 判定対象の属性, visible_likelihood: 見える可能性, transparency_likelihood: 透ける可能性, reason: 判定理由, confidence: 判定信頼度, action: inject/omit/uncertain]
# }
@dataclass(frozen=True)
class VisibilityDecision:
    target_attribute: str
    visible_likelihood: float
    transparency_likelihood: float
    reason: tuple[str, ...]
    confidence: float
    action: str


# {
#   責務: [resolve_visibility: 隠し属性ごとに条件付き挿入の判定を行う]
#   処理: [明示指定を最優先し, 透け根拠または2件以上の見え根拠で挿入, 1件はuncertain, 根拠なしはomitと判定する]
#   引数: [innerwear_attributes: 衣装に登録された隠し属性, context: 見え方の根拠と明示指定]
#   戻り値: [tuple[VisibilityDecision, ...]: 入力順の判定結果]
#   エラー: [ValueError: 属性や根拠の形式が不正な場合]
# }
def resolve_visibility(
    innerwear_attributes: tuple[str, ...],
    context: VisibilityContext,
) -> tuple[VisibilityDecision, ...]:
    validate_text_tuple("innerwear_attributes", innerwear_attributes)
    return tuple(_decide(attribute, context) for attribute in innerwear_attributes)


# {
#   責務: [select_injected_attributes: 挿入すると判定された隠し属性だけを取り出す]
#   処理: [actionがinjectの判定を入力順に抽出する。uncertainは既定でomit寄りに除外する]
#   引数: [decisions: resolve_visibilityの判定結果]
#   戻り値: [tuple[str, ...]: prompt挿入対象の属性名]
# }
def select_injected_attributes(decisions: tuple[VisibilityDecision, ...]) -> tuple[str, ...]:
    return tuple(decision.target_attribute for decision in decisions if decision.action == "inject")


# {
#   責務: [_decide: 隠し属性1件の挿入判定を作る]
#   処理: [明示指定, 透け根拠, 見え根拠の件数から挿入・保留・省略を決める]
#   引数: [attribute: 判定対象の属性, context: 見え方の根拠と明示指定]
#   戻り値: [VisibilityDecision: 判定結果]
# }
def _decide(attribute: str, context: VisibilityContext) -> VisibilityDecision:
    visibility_hits = sorted(set(context.evidence) & VISIBILITY_EVIDENCE)
    transparency_hits = sorted(set(context.evidence) & TRANSPARENCY_EVIDENCE)
    visible_likelihood = min(1.0, 0.4 * len(visibility_hits))
    transparency_likelihood = min(1.0, 0.5 * len(transparency_hits))
    total_hits = len(visibility_hits) + len(transparency_hits)

    if attribute in context.explicit_attributes:
        return VisibilityDecision(
            target_attribute=attribute,
            visible_likelihood=visible_likelihood,
            transparency_likelihood=transparency_likelihood,
            reason=("明示指定",),
            confidence=1.0,
            action="inject",
        )
    if transparency_hits or len(visibility_hits) >= 2:
        return VisibilityDecision(
            target_attribute=attribute,
            visible_likelihood=visible_likelihood,
            transparency_likelihood=transparency_likelihood,
            reason=tuple(visibility_hits + transparency_hits),
            confidence=min(0.9, 0.5 + 0.1 * total_hits),
            action="inject",
        )
    if visibility_hits:
        # 見える根拠が1件だけなので保留し、既定ではpromptへ入れない
        return VisibilityDecision(
            target_attribute=attribute,
            visible_likelihood=visible_likelihood,
            transparency_likelihood=transparency_likelihood,
            reason=tuple(visibility_hits),
            confidence=0.4,
            action="uncertain",
        )
    return VisibilityDecision(
        target_attribute=attribute,
        visible_likelihood=0.0,
        transparency_likelihood=0.0,
        reason=("見える/透ける根拠なし",),
        confidence=0.9,
        action="omit",
    )
