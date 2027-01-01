"""Resolve prompt LoRA references and check them against the selected base model."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable

from src.comfyui_support_tools.shared.model_compatibility import (
    CompatibilityResult,
    CompatibilityStatus,
    check_lora_compatibility,
)
from src.comfyui_support_tools.shared.model_identity import ModelKind

from .local_model_evidence import classify_local_model_choice

from .model_choice_classification import classify_base_model_choice


_LORA_REFERENCE = re.compile(r"<lora:([^:<>]+)(?::[^<>]*)?>", re.IGNORECASE)
_MODEL_SUFFIXES = {".safetensors", ".ckpt", ".pt", ".pth", ".bin"}


# {
# 責務: [ PromptLoraFinding: プロンプト内の1つのLoRA参照の照合結果を保持する ]
# フィールド: [ reference: プロンプト中のLoRA参照名, resolved_name: カタログで解決できた名前（未解決はNone）, result: 互換性判定結果 ]
# }
@dataclass(frozen=True)
class PromptLoraFinding:
    reference: str
    resolved_name: str | None
    result: CompatibilityResult


# {
# 責務: [ extract_lora_references: プロンプトからLoRA名を出現順に重複なしで抽出する ]
# 処理: [ 1: <lora:...>形式を検索する, 2: 名前を前後空白を除いて取り出す, 3: 大文字小文字だけが違う重複を除く, 4: 出現順のリストを返す ]
# 引数: [ prompt: 検索するプロンプト ]
# 戻り値: [ references: LoRA名の一覧 ]
# }
def extract_lora_references(prompt: str) -> list[str]:
    """Return unique LoRA names in prompt order, ignoring case-only repeats."""
    references = []
    seen = set()
    for match in _LORA_REFERENCE.finditer(prompt):
        name = match.group(1).strip()
        key = name.casefold()
        if name and key not in seen:
            references.append(name)
            seen.add(key)
    return references


# {
# 責務: [ _normalized_name: モデル名を比較用の正規化名へ変換する ]
# 処理: [ 1: 区切り記号を/へそろえ前後の/と空白を除く, 2: 小文字化する, 3: 既知のモデル拡張子を除く ]
# 引数: [ value: モデル名またはパス ]
# 戻り値: [ name: 正規化名 ]
# }
def _normalized_name(value: str) -> str:
    name = value.replace("\\", "/").strip().strip("/").casefold()
    path = PurePosixPath(name)
    if path.suffix in _MODEL_SUFFIXES:
        name = str(path.with_suffix(""))
    return name


# {
# 責務: [ _resolve_lora: LoRA参照をカタログ内の1つの候補へ解決する ]
# 処理: [ 1: 正規化した完全名で一致を探す, 2: 同名が複数ならAPI別名とファイル名の組を探す, 3: 一致が無ければベース名で一意に探す, 4: 解決できない理由を添えて返す ]
# 引数: [ reference: プロンプト中のLoRA参照, candidates: カタログ内のLoRA名一覧 ]
# 戻り値: [ resolved: 解決したカタログ名（不明はNone）, reason: 解決結果の説明 ]
# }
def _resolve_lora(reference: str, candidates: list[str]) -> tuple[str | None, str]:
    requested = _normalized_name(reference)
    exact = [name for name in candidates if _normalized_name(name) == requested]
    if len(exact) == 1:
        return exact[0], "Matched a catalog entry by its normalized full name."
    if len(exact) > 1:
        filenames = [name for name in exact if PurePosixPath(name).suffix.casefold() in _MODEL_SUFFIXES]
        aliases = [name for name in exact if PurePosixPath(name).suffix.casefold() not in _MODEL_SUFFIXES]
        if len(filenames) == len(aliases) == 1:
            return aliases[0], "Matched an extensionless API alias and its local catalog filename."
        return None, "Multiple LoRA catalog entries have the same normalized full name."

    requested_base = PurePosixPath(requested).name
    basename_matches = [
        name for name in candidates
        if PurePosixPath(_normalized_name(name)).name == requested_base
    ]
    if len(basename_matches) == 1:
        return basename_matches[0], "Matched the unique catalog entry by basename."
    if len(basename_matches) > 1:
        return None, "Multiple LoRA catalog entries share this basename; the reference is ambiguous."
    return None, "No matching LoRA was found in the current backend catalog."


# {
# 責務: [ assess_prompt_loras: プロンプト内の各LoRAを選択中ベースモデルと照合する ]
# 処理: [ 1: ベースモデルを分類する, 2: LoRA参照を抽出する, 3: カタログ名へ解決する, 4: 未解決ならUNKNOWNとする, 5: 解決できたらLoRAを分類し互換性を判定する, 6: 結果を一覧に追加して返す ]
# 引数: [ prompt: 対象プロンプト, base_model_name: 選択中ベースモデル名（None可）, choices: カテゴリ別のカタログ候補, base_model_reason: ベースモデル判定の補足（省略可） ]
# 戻り値: [ findings: LoRAごとの照合結果一覧 ]
# }
def assess_prompt_loras(
    prompt: str,
    base_model_name: str | None,
    choices: dict[str, list[str]],
    *,
    base_model_reason: str | None = None,
) -> list[PromptLoraFinding]:
    """Compare every prompt LoRA with the selected base using catalog evidence."""
    base_model = (
        classify_base_model_choice(base_model_name, choices)
        if base_model_name
        else None
    )
    candidates = list(choices.get("loras", []))
    findings = []
    for reference in extract_lora_references(prompt):
        resolved_name, resolution_reason = _resolve_lora(reference, candidates)
        if resolved_name is None:
            findings.append(PromptLoraFinding(
                reference=reference,
                resolved_name=None,
                result=CompatibilityResult(
                    CompatibilityStatus.UNKNOWN,
                    f"{resolution_reason} Family compatibility was not inferred from the prompt tag alone.",
                ),
            ))
            continue

        lora = classify_local_model_choice(resolved_name, ModelKind.LORA)
        if base_model is None:
            result = CompatibilityResult(
                CompatibilityStatus.UNKNOWN,
                base_model_reason or "The active base model could not be identified confidently.",
            )
        else:
            result = check_lora_compatibility(lora, base_model)
        findings.append(PromptLoraFinding(
            reference=reference,
            resolved_name=resolved_name,
            result=CompatibilityResult(result.status, f"{resolution_reason} {result.reason}"),
        ))
    return findings


# {
# 責務: [ validate_prompt_loras: LoRA照合結果をログに出し、明確な非互換があれば生成を止める ]
# 処理: [ 1: 照合を実行する, 2: 各結果を警告または互換性としてログに出す, 3: INCOMPATIBLEを集める, 4: 1件でもあればValueErrorを上げる, 5: 結果一覧を返す ]
# 引数: [ prompt: 対象プロンプト, base_model_name: 選択中ベースモデル名, choices: カテゴリ別のカタログ候補, log: 1行を受け取るログ関数, base_model_reason: ベースモデル判定の補足（省略可） ]
# 戻り値: [ findings: LoRAごとの照合結果一覧 ]
# エラー: [ ValueError: 選択中ベースモデルと非互換のLoRAがある場合 ]
# 副作用: [ ログ: 照合結果を1件ずつ出力する ]
# }
def validate_prompt_loras(
    prompt: str,
    base_model_name: str | None,
    choices: dict[str, list[str]],
    log: Callable[[str], None],
    *,
    base_model_reason: str | None = None,
) -> list[PromptLoraFinding]:
    """Log compatibility evidence and reject only definite family mismatches."""
    findings = assess_prompt_loras(
        prompt, base_model_name, choices, base_model_reason=base_model_reason
    )
    incompatible = []
    for finding in findings:
        result = finding.result
        level = "警告" if result.status is CompatibilityStatus.UNKNOWN else "互換性"
        log(f"LoRA {level} [{result.status.value}]: {finding.reference} — {result.reason}")
        if result.status is CompatibilityStatus.INCOMPATIBLE:
            incompatible.append(finding)
    if incompatible:
        names = ", ".join(finding.reference for finding in incompatible)
        raise ValueError(f"選択中ベースモデルと非互換のLoRAがあるため生成を中止しました: {names}")
    return findings


# {
# 責務: [ format_prompt_lora_findings: LoRA照合結果を画面表示用の文字列にする ]
# 処理: [ 1: 結果が無ければ指定なしの文を返す, 2: 各結果を状態・参照名・理由の1行にする, 3: 改行で連結して返す ]
# 引数: [ findings: LoRA照合結果一覧 ]
# 戻り値: [ text: 表示用文字列 ]
# }
def format_prompt_lora_findings(findings: list[PromptLoraFinding]) -> str:
    """Render LoRA findings for the Prompt Generate tab."""
    if not findings:
        return "LoRA指定はありません。"
    return "\n".join(
        f"{finding.result.status.value}: {finding.reference} — {finding.result.reason}"
        for finding in findings
    )
