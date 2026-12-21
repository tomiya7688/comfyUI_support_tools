"""Classify a selected base-model entry against the active backend catalog."""

from __future__ import annotations

from src.comfyui_support_tools.shared.model_identity import (
    ModelClassification,
    ModelKind,
    classify_model,
)
from .local_model_evidence import classify_local_model_choice


_BASE_MODEL_KINDS = {
    "checkpoints": ModelKind.CHECKPOINT,
    "unets": ModelKind.UNET,
}


# {
# 責務: [ classify_base_model_choice: 選択中のcheckpointまたはUNetの系統と種別を分類する ]
# 処理: [ 1: モデル名の前後空白を除く, 2: checkpointとUNetの候補のどちらに含まれるかを集める, 3: 種別が1つに決まれば確定分類を返す, 4: 両方に含まれる時は種別をUNKNOWNにする, 5: 候補に無ければ名前から推定する ]
# 引数: [ model_name: 選択中のモデル名, choices: カテゴリ別の候補一覧 ]
# 戻り値: [ classification: 系統・種別と根拠を持つ分類結果 ]
# }
def classify_base_model_choice(
    model_name: str,
    choices: dict[str, list[str]],
) -> ModelClassification:
    """Classify a selected checkpoint/UNet without guessing ambiguous kinds."""
    name = model_name.strip()
    matching_kinds = {
        kind
        for category, kind in _BASE_MODEL_KINDS.items()
        if name and name in choices.get(category, [])
    }
    if len(matching_kinds) == 1:
        return classify_local_model_choice(name, next(iter(matching_kinds)))
    if len(matching_kinds) > 1:
        inferred = classify_model(name)
        return ModelClassification(
            family=inferred.family,
            kind=ModelKind.UNKNOWN,
            family_reason=inferred.family_reason,
            kind_reason="Candidate appears in both checkpoint and UNet catalogs; model kind is ambiguous.",
        )
    return classify_model(name)


# {
# 責務: [ describe_model_classification: 分類結果を画面表示用の1行にする ]
# 処理: [ 1: 系統と種別の値を文字列にする, 2: 系統と種別の根拠を連結する, 3: 1行の文字列を返す ]
# 引数: [ result: 分類結果 ]
# 戻り値: [ text: 表示用の文字列 ]
# }
def describe_model_classification(result: ModelClassification) -> str:
    """Format the classification and its evidence for a compact UI label."""
    return (
        f"系統: {result.family.value} / 種別: {result.kind.value}　"
        f"根拠: {result.family_reason} {result.kind_reason}"
    )
