"""対象ごとの検証項目と、検証結果から再学習の候補を決める純粋関数を提供するモジュール。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from comfyui_support_tools.shared.training_strategy_resolver import TARGET_TYPES, _validate_choice

# 対象の種類ごとの検証項目（0から1のスコアで評価する）
VALIDATION_CHECKS: Mapping[str, tuple[str, ...]] = {
    "character": ("identity", "outfit", "pose_diversity", "expression", "background_independence"),
    "person": ("identity", "pose_diversity", "background_independence"),
    "outfit": ("outfit", "pose_diversity", "background_independence"),
    "style": ("style_strength", "content_preservation", "prompt_flexibility"),
    "object": ("object_identity", "viewpoint", "shape_consistency", "context_generalization"),
    "concept": ("content_preservation", "prompt_flexibility"),
}

# 検証項目が不合格の時に変えるべき設定の候補（項目名から、設定名と変更方向への対応）
_REMEDIES: Mapping[str, tuple[str, str]] = {
    "identity": ("rank", "上げる"),
    "outfit": ("caption", "衣装タグを補う"),
    "pose_diversity": ("subset", "姿勢の偏りを補正する"),
    "expression": ("caption", "表情タグを補う"),
    "background_independence": ("caption", "背景タグを補う"),
    "style_strength": ("steps", "増やす"),
    "content_preservation": ("lr", "下げる"),
    "prompt_flexibility": ("steps", "減らす"),
    "object_identity": ("rank", "上げる"),
    "viewpoint": ("subset", "視点の偏りを補正する"),
    "shape_consistency": ("lr", "下げる"),
    "context_generalization": ("caption", "文脈タグを補う"),
}


# {
#   責務: [
#     ValidationResult: 検証結果の合否と、再学習の候補を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     passed: 全項目が合格かどうか, failed: 不合格の項目名の列,
#     suggestions: 再学習で変える設定の候補（設定名と変更方向の文の列）
#   ]
# }
@dataclass(frozen=True)
class ValidationResult:
    passed: bool
    failed: tuple[str, ...]
    suggestions: tuple[str, ...]


# {
#   責務: [
#     get_validation_checks: 対象の種類に対応する検証項目の一覧を返す
#   ]
#   処理: [ 1: 対象の種類が有効か確認する, 2: 対応する検証項目を返す ]
#   引数: [ target_type: 対象の種類 ]
#   戻り値: [ tuple[str, ...]: 検証項目名の列 ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 対象の種類が不正な場合 ]
# }
def get_validation_checks(target_type: str) -> tuple[str, ...]:
    _validate_choice("target_type", target_type, TARGET_TYPES)
    return VALIDATION_CHECKS[target_type]


# {
#   責務: [
#     evaluate_validation: 検証スコアから合否を判定し、不合格の項目に応じた再学習候補を出す
#   ]
#   処理: [
#     1: 必要な全項目のスコアが揃い、0から1の範囲であることを確認する,
#     2: 閾値未満の項目を不合格とする, 3: 不合格の項目ごとに変更すべき設定の候補を重複なく並べる
#   ]
#   引数: [
#     target_type: 対象の種類, scores: 項目名から0から1のスコアへの対応, threshold: 合格の下限値（0から1）
#   ]
#   戻り値: [ ValidationResult: 判定結果 ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 項目が不足する、範囲外、または閾値が不正な場合 ]
# }
def evaluate_validation(
    target_type: str,
    scores: Mapping[str, float],
    threshold: float = 0.6,
) -> ValidationResult:
    checks = get_validation_checks(target_type)
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold は 0 から 1 の範囲で指定してください")
    missing = [name for name in checks if name not in scores]
    if missing:
        raise ValueError(f"検証スコアが不足しています: {', '.join(missing)}")
    for name in checks:
        value = scores[name]
        if isinstance(value, bool) or not 0.0 <= float(value) <= 1.0:
            raise ValueError(f"検証スコアは 0 から 1 の数で指定してください: {name}")

    failed = tuple(name for name in checks if float(scores[name]) < threshold)
    suggestions: list[str] = []
    for name in failed:
        setting, direction = _REMEDIES[name]
        text = f"{setting}: {direction}（{name} が不合格）"
        if text not in suggestions:
            suggestions.append(text)
    return ValidationResult(passed=not failed, failed=failed, suggestions=tuple(suggestions))
