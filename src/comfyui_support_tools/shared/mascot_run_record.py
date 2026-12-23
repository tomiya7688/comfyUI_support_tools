from __future__ import annotations

from .contracts.mascot_prompt import MascotPromptResult


# {
#   責務: [mascot_settings_for_manifest: マスコット生成の設定をRun Manifestのsettingsへ記録できる辞書へ変換する]
#   処理: [mascot_id・variant_idを検証し、プロンプト・ネガティブ・採用項目を辞書の形へ写す。入力は変更しない]
#   引数: [mascot_id: マスコットID（非空）, variant_id: 差分ID（未指定はNone）, prompt_result: build_mascot_promptの結果]
#   戻り値: [dict: mascot_id・variant_id・mascot_prompt・mascot_negative_prompt・mascot_expansionを持つ辞書（JSON化可能）]
#   エラー: [ValueError: mascot_idが空、型が不正、variant_idの型が不正、prompt_resultの型が不正な場合]
# }
def mascot_settings_for_manifest(
    mascot_id: str,
    variant_id: str | None,
    prompt_result: MascotPromptResult,
) -> dict:
    # マスコットIDは必須。空白のみも空として扱う
    if not isinstance(mascot_id, str) or not mascot_id.strip():
        raise ValueError("mascot_idは空でない文字列で指定してください")
    # 差分ID未指定はNoneのまま残す
    if variant_id is not None and not isinstance(variant_id, str):
        raise ValueError("variant_idは文字列またはNoneで指定してください")
    if not isinstance(prompt_result, MascotPromptResult):
        raise ValueError("prompt_resultはMascotPromptResultで指定してください")

    # 採用項目は登録（採用）順のまま、新しい辞書の一覧へ写す。入力の要素は変更しない
    expansion = [
        {"field": item.field, "text": item.value, "source": item.source}
        for item in prompt_result.adopted
    ]
    return {
        "mascot_id": mascot_id,
        "variant_id": variant_id,
        "mascot_prompt": prompt_result.prompt,
        "mascot_negative_prompt": prompt_result.negative_prompt,
        "mascot_expansion": expansion,
    }
