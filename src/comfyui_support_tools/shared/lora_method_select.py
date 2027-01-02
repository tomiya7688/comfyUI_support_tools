"""用途・対象モデル系統・枚数・VRAM量から、LoRA系の学習方式候補を決定的な規則で選ぶ純粋関数を提供するモジュール。"""

from __future__ import annotations

from dataclasses import dataclass

# {
#   責務: [
#     PURPOSES, SUPPORTED_METHODS_BY_FAMILY, LOW_VRAM_THRESHOLD_GB, SMALL_DATASET_MAX_COUNT: 規則が参照する定数表と閾値を保持する
#   ]
#   処理: [
#     1: 対応表に無い用途・系統は判定不能として扱う, 2: 閾値は境界値を含まない側・含む側を各定数の補足に明記する
#   ]
#   フィールド: [
#     PURPOSES: 受け付ける用途名の集合,
#     SUPPORTED_METHODS_BY_FAMILY: 系統名から、その系統で候補にしてよい方式名の集合への対応,
#     LOW_VRAM_THRESHOLD_GB: この値未満のVRAMを低VRAMとみなす閾値（GB）,
#     SMALL_DATASET_MAX_COUNT: この枚数以下を少枚数とみなす上限
#   ]
#   補足: [
#     LoHa/LoKrの系統対応は第1段階の保守的な初期値。実際の対応はtrainer実測で確認し、未確認の系統は候補に入れない。
#   ]
# }
PURPOSES: frozenset[str] = frozenset(
    {"character", "style", "clothing", "object", "pose", "concept", "multi_concept"}
)

SUPPORTED_METHODS_BY_FAMILY: dict[str, frozenset[str]] = {
    "sd15": frozenset({"LoRA", "LoHa", "LoKr"}),
    "sdxl": frozenset({"LoRA", "LoHa", "LoKr"}),
    "sd3": frozenset({"LoRA"}),
    "flux": frozenset({"LoRA"}),
    "anima": frozenset({"LoRA"}),
}

# 8GB未満を低VRAMとみなす。8GBちょうどは低VRAMに含めない。
LOW_VRAM_THRESHOLD_GB: float = 8.0

# 20枚以下を少枚数とみなす。20枚ちょうども少枚数に含める。
SMALL_DATASET_MAX_COUNT: int = 20

STATUS_SELECTED: str = "selected"
STATUS_UNDETERMINED: str = "undetermined"


# {
#   責務: [
#     MethodSelection: 学習方式の選定結果（判定状態・候補・選定理由）を保持する値オブジェクト
#   ]
#   フィールド: [
#     status: "selected" または "undetermined",
#     method_candidates: 候補方式名の組。選定順（LoRA, LoHa, LoKrの順）で並ぶ。判定不能時は空,
#     reasons: 選定理由または判定不能理由の文字列の組。適用した規則ごとに1件
#   ]
#   補足: [ frozenのため生成後に変更できない。 ]
# }
@dataclass(frozen=True)
class MethodSelection:
    status: str
    method_candidates: tuple[str, ...]
    reasons: tuple[str, ...]


# {
#   責務: [
#     select_lora_method: 用途・系統・枚数・VRAM量から学習方式候補と選定理由を決める
#   ]
#   処理: [
#     1: 引数の型と値域を検証する（boolは数値として扱わない）, 2: 用途または系統が対応表に無ければ判定不能を返す,
#     3: 系統で許可された方式だけを候補の土台にする, 4: LoRAを基準候補として追加する,
#     5: multi_conceptならLoHaを、低VRAMならLoKrを許可範囲で追加する,
#     6: VRAM未指定と少枚数を理由文字列として記録する, 7: 候補と理由をMethodSelectionにまとめて返す
#   ]
#   引数: [
#     purpose: 学習対象の用途名（PURPOSESのいずれか）,
#     model_family: 対象モデル系統名（SUPPORTED_METHODS_BY_FAMILYのキーのいずれか）,
#     image_count: 学習画像の枚数（1以上の整数）,
#     vram_gb: 利用可能なVRAM量（GB）。未指定はNone
#   ]
#   戻り値: [
#     MethodSelection: 対応する用途・系統の場合はstatus "selected"、それ以外は "undetermined" で候補は空
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: purposeが文字列でない、model_familyが文字列でない、image_countがintでない（boolを含む）、vram_gbが数値でもNoneでもない場合,
#     ValueError: image_countが1未満、またはvram_gbが0以下の場合
#   ]
#   補足: [ 同じ入力には常に同じ結果を返す。学習の実行・GPU・外部APIは使わない（第1段階）。 ]
# }
def select_lora_method(
    purpose: str,
    model_family: str,
    image_count: int,
    vram_gb: float | None = None,
) -> MethodSelection:
    if not isinstance(purpose, str):
        raise TypeError("purpose は str で指定してください")
    if not isinstance(model_family, str):
        raise TypeError("model_family は str で指定してください")
    if isinstance(image_count, bool) or not isinstance(image_count, int):
        raise TypeError("image_count は int で指定してください")
    if image_count < 1:
        raise ValueError("image_count は 1 以上で指定してください")
    if vram_gb is not None:
        if isinstance(vram_gb, bool) or not isinstance(vram_gb, (int, float)):
            raise TypeError("vram_gb は数値またはNoneで指定してください")
        if vram_gb <= 0:
            raise ValueError("vram_gb は 0 より大きい値で指定してください")

    # 用途・系統が対応表に無い場合は、推測せず判定不能を返す。
    if purpose not in PURPOSES:
        return MethodSelection(
            status=STATUS_UNDETERMINED,
            method_candidates=(),
            reasons=(f"用途 '{purpose}' は対応表に無いため判定不能です",),
        )
    allowed = SUPPORTED_METHODS_BY_FAMILY.get(model_family)
    if allowed is None:
        return MethodSelection(
            status=STATUS_UNDETERMINED,
            method_candidates=(),
            reasons=(f"対象モデル系統 '{model_family}' は対応表に無いため判定不能です",),
        )

    wanted: set[str] = {"LoRA"}
    reasons: list[str] = [f"LoRAは系統 '{model_family}' の基準候補です"]

    if purpose == "multi_concept":
        wanted.add("LoHa")
        reasons.append("multi_conceptのため、概念間の相互干渉を抑える候補としてLoHaを追加しました")

    if vram_gb is None:
        reasons.append("VRAM量が未指定のため、VRAMに基づく規則は適用していません")
    elif vram_gb < LOW_VRAM_THRESHOLD_GB:
        wanted.add("LoKr")
        reasons.append(f"VRAMが{LOW_VRAM_THRESHOLD_GB:g}GB未満のため、小容量のLoKrを追加しました")

    if image_count <= SMALL_DATASET_MAX_COUNT:
        reasons.append(
            f"枚数が{SMALL_DATASET_MAX_COUNT}枚以下の少枚数のため、過学習に注意が必要です"
        )

    # 系統で許可された方式だけを、固定の順序で候補にする。
    candidates = tuple(
        name for name in ("LoRA", "LoHa", "LoKr") if name in wanted and name in allowed
    )
    removed = sorted(wanted - set(candidates))
    for name in removed:
        reasons.append(f"{name} は系統 '{model_family}' で対応しないため候補から除外しました")

    return MethodSelection(
        status=STATUS_SELECTED,
        method_candidates=candidates,
        reasons=tuple(reasons),
    )
