"""LoRA 互換性に基づく family の選択（明示指定と必須LoRAの優先規則）。

モデルを読み込まず、LoRA が対応する family ID の集合だけで判定する純粋ロジック。
品質・ベンチマーク・速度による優先順位は段階2以降で扱う。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from comfyui_support_tools.shared.anime_txt2img.family_presets import (
    get_family_preset,
    list_family_ids,
)


# {
#   責務: [LoraRequirement: 利用者が必須とするLoRAと、その対応family IDを保持する]
#   フィールド: [
#     name: LoRAの識別名
#     compatible_family_ids: このLoRAが対応するfamily IDの集合
#   ]
#   処理: [なし: 値の保持のみ]
# }
@dataclass(frozen=True)
class LoraRequirement:
    name: str
    compatible_family_ids: frozenset[str]


# {
#   責務: [RoutingRequest: family選択の入力（明示指定・必須LoRA・候補）を保持する]
#   フィールド: [
#     explicit_family_id: 利用者が明示したfamily ID（Noneなら指定なし）
#     required_loras: 必ず使うLoRAの一覧
#     candidate_family_ids: 候補のfamily ID（Noneなら登録順の全family）
#   ]
#   処理: [なし: 値の保持のみ]
# }
@dataclass(frozen=True)
class RoutingRequest:
    explicit_family_id: str | None = None
    required_loras: tuple[LoraRequirement, ...] = ()
    candidate_family_ids: tuple[str, ...] | None = None


# {
#   責務: [RoutingDecision: family選択の結果・理由・除外されたfamilyを保持する]
#   フィールド: [
#     family_id: 選ばれたfamily ID（選べない場合はNone）
#     reason: 選択または不選択の理由（利用者へ表示する文）
#     rejected_family_ids: LoRA非互換などで除外されたfamily ID
#   ]
#   処理: [なし: 値の保持のみ]
# }
@dataclass(frozen=True)
class RoutingDecision:
    family_id: str | None
    reason: str
    rejected_family_ids: tuple[str, ...]


# {
#   責務: [is_lora_compatible: LoRAが指定familyに対応するか判定する]
#   処理: [
#     1: LoRAの対応family ID集合に指定familyが含まれるか確認する
#   ]
#   引数: [
#     lora: 判定するLoRA
#     family_id: 判定するfamily ID
#   ]
#   戻り値: [bool: 対応していればTrue]
# }
def is_lora_compatible(lora: LoraRequirement, family_id: str) -> bool:
    return family_id in lora.compatible_family_ids


# {
#   責務: [_all_loras_compatible: すべての必須LoRAが指定familyに対応するか判定する]
#   処理: [
#     1: 必須LoRAを1つずつ指定familyと照合する
#     2: 1つでも非互換なら False を返す
#   ]
#   引数: [
#     loras: 必須LoRAの列
#     family_id: 判定するfamily ID
#   ]
#   戻り値: [bool: 全LoRAが対応していればTrue（LoRAが無ければTrue）]
# }
def _all_loras_compatible(loras: Iterable[LoraRequirement], family_id: str) -> bool:
    return all(is_lora_compatible(lora, family_id) for lora in loras)


# {
#   責務: [route_family: 明示指定と必須LoRAの規則に従って使うfamilyを1つ選ぶ]
#   処理: [
#     1: 候補family IDを検証する（未指定なら登録順の全family）
#     2: 明示指定がある場合、そのfamilyが必須LoRAと互換なら採用する
#     3: 明示指定が非互換なら採用せず、別familyへは切り替えずに理由を返す
#     4: 明示指定が無い場合、必須LoRAと互換な候補の先頭を採用する
#     5: 互換な候補が無ければ採用せず、理由を返す
#   ]
#   引数: [request: 明示指定・必須LoRA・候補をまとめた入力]
#   戻り値: [RoutingDecision: 選ばれたfamily（無ければNone）と理由・除外一覧]
#   エラー: [ValueError: 未登録のfamily IDが指定された場合]
# }
def route_family(request: RoutingRequest) -> RoutingDecision:
    candidates = (
        request.candidate_family_ids
        if request.candidate_family_ids is not None
        else list_family_ids()
    )
    # 未登録のIDは早い段階で失敗させ、黙って別familyへ落とさない
    for family_id in candidates:
        get_family_preset(family_id)

    if request.explicit_family_id is not None:
        explicit = request.explicit_family_id
        get_family_preset(explicit)
        if _all_loras_compatible(request.required_loras, explicit):
            return RoutingDecision(
                family_id=explicit,
                reason="明示指定のfamilyを使用します",
                rejected_family_ids=(),
            )
        return RoutingDecision(
            family_id=None,
            reason="明示指定のfamilyは必須LoRAと非互換のため、別familyへは切り替えません",
            rejected_family_ids=(explicit,),
        )

    compatible = [
        family_id
        for family_id in candidates
        if _all_loras_compatible(request.required_loras, family_id)
    ]
    rejected = tuple(family_id for family_id in candidates if family_id not in compatible)
    if compatible:
        return RoutingDecision(
            family_id=compatible[0],
            reason="必須LoRAと互換な候補の先頭を選択しました",
            rejected_family_ids=rejected,
        )
    return RoutingDecision(
        family_id=None,
        reason="必須LoRAと互換なfamilyが候補にありません",
        rejected_family_ids=rejected,
    )
