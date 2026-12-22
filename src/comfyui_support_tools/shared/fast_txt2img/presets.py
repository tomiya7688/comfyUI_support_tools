"""Fast / Low-VRAM Txt2Img のプリセット定義と自動選択規則（純粋ロジック）。

モデルの読み込み、GPU 呼び出し、GUI を行わず、プリセットの静的データと、
用途・VRAM予算・優先度から候補を決定的に選ぶ規則だけを持つ。
VRAM 値と steps は設計上の目安であり、実測は未実施（benchmark_status="unverified"）。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

# 用途。即時プレビュー、プロンプト反復、バッチ下書き、大解像度下書きの4種類。
USE_CASE_INSTANT_PREVIEW = "instant_preview"
USE_CASE_PROMPT_ITERATION = "prompt_iteration"
USE_CASE_BATCH_DRAFT = "batch_draft"
USE_CASE_LARGE_RESOLUTION_DRAFT = "large_resolution_draft"
USE_CASES = frozenset(
    {
        USE_CASE_INSTANT_PREVIEW,
        USE_CASE_PROMPT_ITERATION,
        USE_CASE_BATCH_DRAFT,
        USE_CASE_LARGE_RESOLUTION_DRAFT,
    }
)

# 優先度。速度優先は steps と VRAM が小さい候補、品質優先は quality_rank が高い候補を選ぶ。
PRIORITY_SPEED = "speed"
PRIORITY_QUALITY = "quality"
PRIORITIES = frozenset({PRIORITY_SPEED, PRIORITY_QUALITY})

# 量子化の種類。量子化版は品質が同じだと仮定せず、variant ごとに計測する。
QUANTIZATION_BF16 = "bf16"
QUANTIZATION_FP8 = "fp8"
QUANTIZATION_INT8 = "int8"
QUANTIZATION_4BIT = "4bit"
QUANTIZATIONS = frozenset(
    {QUANTIZATION_BF16, QUANTIZATION_FP8, QUANTIZATION_INT8, QUANTIZATION_4BIT}
)

# backend の系統。後続段階で、それぞれ workflow / backend に接続する。
BACKEND_FLUX2_KLEIN = "flux2_klein"
BACKEND_SANA = "sana"
BACKENDS = frozenset({BACKEND_FLUX2_KLEIN, BACKEND_SANA})

# VRAM 区分。上限GB（以下に含む）と区分名。上限を超えたものは次の区分へ入る。
VRAM_TIER_LE_8GB = "le_8gb"
VRAM_TIER_8_12GB = "8_12gb"
VRAM_TIER_12_16GB = "12_16gb"
VRAM_TIER_GT_16GB = "gt_16gb"
VRAM_TIER_BOUNDS: tuple[tuple[float, str], ...] = (
    (8.0, VRAM_TIER_LE_8GB),
    (12.0, VRAM_TIER_8_12GB),
    (16.0, VRAM_TIER_12_16GB),
)

# 品質の相対評価。1が最低、5が最高。カタログ内の相対比較に使う設計上の評価値。
QUALITY_RANK_MIN = 1
QUALITY_RANK_MAX = 5

# 計測状況。このデータ段階では実測値を持たないため、既定は未計測。
BENCHMARK_UNVERIFIED = "unverified"

# 選択結果の状態。
STATUS_SELECTED = "selected"
STATUS_NO_FIT = "no_fit"


# {
#   責務: [validate_vram_gb: VRAM予算（GB）が有限の正の数値か検証する]
#   処理: [
#     1: boolを除く数値型か確認する
#     2: 有限かつ0より大きいか確認する
#     3: floatに変換して返す
#   ]
#   引数: [value: 検証するVRAM予算（GB）]
#   戻り値: [検証済みのVRAM予算（float）]
#   エラー: [ValueError: 型が不正、非有限、または0以下の場合]
# }
def validate_vram_gb(value: float) -> float:
    # boolは数値として扱わない
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("VRAM予算は数値で指定してください")
    if not math.isfinite(value) or value <= 0:
        raise ValueError("VRAM予算は0より大きい有限の数値で指定してください")
    return float(value)


# {
#   責務: [classify_vram_tier: VRAM予算から resource profile の区分を決める]
#   処理: [
#     1: 予算を検証する
#     2: 上限の小さい区分から順に、予算が上限以下かを判定する
#     3: どの上限にも入らなければ最上位区分を返す
#   ]
#   引数: [vram_gb: VRAM予算（GB）]
#   戻り値: [VRAM区分名（le_8gb / 8_12gb / 12_16gb / gt_16gb）]
#   エラー: [ValueError: VRAM予算が不正な場合]
# }
def classify_vram_tier(vram_gb: float) -> str:
    budget = validate_vram_gb(vram_gb)
    # 上限が小さい区分から順に照合する（8GB は le_8gb に含む）
    for upper_bound, tier_name in VRAM_TIER_BOUNDS:
        if budget <= upper_bound:
            return tier_name
    return VRAM_TIER_GT_16GB


# {
#   責務: [FastPresetVariant: 1つの Fast / Low-VRAM プリセット候補の静的な設定を表す]
#   フィールド: [
#     preset_id: 候補を一意に指す安定ID
#     backend_family: backend の系統（flux2_klein / sana）
#     display_name: 表示名
#     steps: 推論ステップ数（設計上の目安）
#     quantization: 量子化の種類
#     min_vram_gb: 必要VRAMの目安（GB、未計測）
#     use_cases: 対応する用途の集合
#     quality_rank: カタログ内の相対品質評価（1〜5）
#     distilled: 蒸留済みモデルかどうか
#     benchmark_status: 計測状況（unverified など）
#     notes: 前提や未確認事項
#   ]
#   処理: [
#     1: ID・系統・量子化・用途・評価値が既知の範囲か検証する
#     2: ステップ数とVRAM目安が正の値か検証する
#   ]
#   補足: [min_vram_gb と steps は設計上の目安で、実測ベンチマークの結果ではない]
# }
@dataclass(frozen=True)
class FastPresetVariant:
    preset_id: str
    backend_family: str
    display_name: str
    steps: int
    quantization: str
    min_vram_gb: float
    use_cases: frozenset[str]
    quality_rank: int
    distilled: bool
    benchmark_status: str = BENCHMARK_UNVERIFIED
    notes: str = ""

    # {
    #   責務: [__post_init__: 生成直後にプリセット設定の値と組み合わせを検証する]
    #   処理: [
    #     1: preset_idが空でないことを確認する
    #     2: backend_family・quantization・use_casesが既知の値か確認する
    #     3: stepsが1以上の整数か確認する
    #     4: min_vram_gbが有限の正の数か確認する
    #     5: quality_rankが許容範囲の整数か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの設定が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not self.preset_id:
            raise ValueError("preset_id は空にできません")
        if self.backend_family not in BACKENDS:
            raise ValueError(f"未知の backend_family です: {self.backend_family!r}")
        if self.quantization not in QUANTIZATIONS:
            raise ValueError(f"未知の quantization です: {self.quantization!r}")
        unknown_use_cases = self.use_cases - USE_CASES
        if not self.use_cases or unknown_use_cases:
            raise ValueError(f"use_cases が空、または未知の用途です: {sorted(unknown_use_cases)}")
        if isinstance(self.steps, bool) or not isinstance(self.steps, int) or self.steps < 1:
            raise ValueError("steps は1以上の整数で指定してください")
        validate_vram_gb(self.min_vram_gb)
        if (
            isinstance(self.quality_rank, bool)
            or not isinstance(self.quality_rank, int)
            or not QUALITY_RANK_MIN <= self.quality_rank <= QUALITY_RANK_MAX
        ):
            raise ValueError(
                f"quality_rank は {QUALITY_RANK_MIN} 以上 {QUALITY_RANK_MAX} 以下の整数で指定してください"
            )


# {
#   責務: [FastPresetRequest: 自動選択への入力（用途・VRAM予算・優先度）を保持する]
#   フィールド: [
#     use_case: 用途（USE_CASES のいずれか）
#     vram_budget_gb: 利用できるVRAM予算（GB）
#     priority: 優先度（speed / quality）
#   ]
#   処理: [
#     1: 用途が既知の値か検証する
#     2: VRAM予算が有限の正の数か検証する
#     3: 優先度が既知の値か検証する
#   ]
#   エラー: [ValueError: 用途・予算・優先度のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class FastPresetRequest:
    use_case: str
    vram_budget_gb: float
    priority: str = PRIORITY_SPEED

    # {
    #   責務: [__post_init__: 生成直後に入力値を検証する]
    #   処理: [
    #     1: 用途が既知の値か確認する
    #     2: VRAM予算を検証する
    #     3: 優先度が既知の値か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの入力が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.use_case not in USE_CASES:
            raise ValueError(f"未知の用途です: {self.use_case!r}")
        validate_vram_gb(self.vram_budget_gb)
        if self.priority not in PRIORITIES:
            raise ValueError(f"未知の優先度です: {self.priority!r}")


# {
#   責務: [FastPresetSelection: 自動選択の結果（選ばれた候補・区分・理由）を表す]
#   フィールド: [
#     status: 選択状態（selected / no_fit）
#     preset: 選ばれた候補。候補がなければ None
#     vram_tier: 入力VRAM予算の区分名
#     reasons: 選択または不成立の理由（日本語）
#   ]
#   処理: [1: 選択済みかを status から判定する]
#   補足: [no_fit のときの代替経路（互換の加速workflowなど）は後続段階で決める]
# }
@dataclass(frozen=True)
class FastPresetSelection:
    status: str
    preset: FastPresetVariant | None
    vram_tier: str
    reasons: tuple[str, ...] = ()

    # {
    #   責務: [is_selected: 候補が選ばれたかを返す]
    #   処理: [1: statusが selected かを返す]
    #   引数: []
    #   戻り値: [候補が選ばれていれば True]
    # }
    @property
    def is_selected(self) -> bool:
        return self.status == STATUS_SELECTED


# 初期カタログ。FLUX.2 [klein] 4B（蒸留版）と Sana 系の設計上の候補。
# VRAM・steps・品質評価はすべて設計上の目安で、実測は未実施。
FAST_PRESET_CATALOG: tuple[FastPresetVariant, ...] = (
    FastPresetVariant(
        preset_id="flux2_klein_4b_distilled_bf16",
        backend_family=BACKEND_FLUX2_KLEIN,
        display_name="FLUX.2 [klein] 4B Distilled (bf16)",
        steps=4,
        quantization=QUANTIZATION_BF16,
        min_vram_gb=12.0,
        use_cases=frozenset(
            {USE_CASE_INSTANT_PREVIEW, USE_CASE_PROMPT_ITERATION, USE_CASE_BATCH_DRAFT}
        ),
        quality_rank=4,
        distilled=True,
        notes="4-step 蒸留版。bf16 は 12GB 級以上を想定。",
    ),
    FastPresetVariant(
        preset_id="flux2_klein_4b_distilled_fp8",
        backend_family=BACKEND_FLUX2_KLEIN,
        display_name="FLUX.2 [klein] 4B Distilled (fp8)",
        steps=4,
        quantization=QUANTIZATION_FP8,
        min_vram_gb=8.0,
        use_cases=frozenset(
            {USE_CASE_INSTANT_PREVIEW, USE_CASE_PROMPT_ITERATION, USE_CASE_BATCH_DRAFT}
        ),
        quality_rank=3,
        distilled=True,
        notes="fp8 版の品質は bf16 と同じと仮定せず、後続段階で計測する。",
    ),
    FastPresetVariant(
        preset_id="sana_sprint_4bit",
        backend_family=BACKEND_SANA,
        display_name="Sana-Sprint (4-bit)",
        steps=2,
        quantization=QUANTIZATION_4BIT,
        min_vram_gb=6.0,
        use_cases=frozenset(
            {
                USE_CASE_INSTANT_PREVIEW,
                USE_CASE_BATCH_DRAFT,
                USE_CASE_LARGE_RESOLUTION_DRAFT,
            }
        ),
        quality_rank=2,
        distilled=True,
        notes="few-step 系。steps は公式の推奨値を後続段階で確認する。",
    ),
    FastPresetVariant(
        preset_id="sana_1_5_4bit",
        backend_family=BACKEND_SANA,
        display_name="Sana-1.5 (4-bit)",
        steps=20,
        quantization=QUANTIZATION_4BIT,
        min_vram_gb=8.0,
        use_cases=frozenset(
            {
                USE_CASE_PROMPT_ITERATION,
                USE_CASE_BATCH_DRAFT,
                USE_CASE_LARGE_RESOLUTION_DRAFT,
            }
        ),
        quality_rank=3,
        distilled=False,
        notes="非蒸留。大解像度の下書きと候補数の多い生成向け。",
    ),
)


# {
#   責務: [list_fast_presets: 初期カタログの候補を変更不能な列として返す]
#   処理: [1: FAST_PRESET_CATALOG をそのまま返す]
#   引数: []
#   戻り値: [FastPresetVariant の tuple]
# }
def list_fast_presets() -> tuple[FastPresetVariant, ...]:
    return FAST_PRESET_CATALOG


# {
#   責務: [get_fast_preset: preset_id から候補を1件取り出す]
#   処理: [
#     1: カタログを preset_id で照合する
#     2: 見つからなければ例外にする
#   ]
#   引数: [preset_id: 候補の安定ID]
#   戻り値: [一致した FastPresetVariant]
#   エラー: [ValueError: preset_id が存在しない場合]
# }
def get_fast_preset(preset_id: str) -> FastPresetVariant:
    for preset in FAST_PRESET_CATALOG:
        if preset.preset_id == preset_id:
            return preset
    raise ValueError(f"未知の preset_id です: {preset_id!r}")


# {
#   責務: [_selection_sort_key: 優先度に応じて候補の並び順キーを返す]
#   処理: [
#     1: 速度優先なら steps・VRAM・IDの昇順にする
#     2: 品質優先なら品質評価の降順のあと steps・VRAM・IDの昇順にする
#   ]
#   引数: [priority: 優先度（speed / quality）]
#   戻り値: [候補を並べ替えるキー関数。小さいほど優先]
# }
def _selection_sort_key(priority: str) -> Callable[[FastPresetVariant], tuple]:
    if priority == PRIORITY_QUALITY:
        return lambda preset: (
            -preset.quality_rank,
            preset.steps,
            preset.min_vram_gb,
            preset.preset_id,
        )
    return lambda preset: (preset.steps, preset.min_vram_gb, preset.preset_id)


# {
#   責務: [select_fast_preset: 用途・VRAM予算・優先度から Fast 候補を決定的に1つ選ぶ]
#   処理: [
#     1: 入力を検証し、VRAM区分を求める
#     2: 用途が対応する候補を抽出する
#     3: 抽出した候補のうち、VRAM予算に収まるものを残す
#     4: 残った候補がなければ no_fit と理由を返す
#     5: 優先度の並び順で先頭の候補を選び、理由を添えて返す
#   ]
#   引数: [
#     request: 用途・VRAM予算・優先度
#     catalog: 候補の列（既定は初期カタログ）
#   ]
#   戻り値: [選択結果（FastPresetSelection）]
#   エラー: [ValueError: request の値が不正な場合]
# }
def select_fast_preset(
    request: FastPresetRequest,
    catalog: tuple[FastPresetVariant, ...] = FAST_PRESET_CATALOG,
) -> FastPresetSelection:
    tier = classify_vram_tier(request.vram_budget_gb)
    use_case_matches = [preset for preset in catalog if request.use_case in preset.use_cases]
    fitting = [
        preset for preset in use_case_matches if preset.min_vram_gb <= request.vram_budget_gb
    ]
    reasons: list[str] = []
    if not use_case_matches:
        reasons.append(f"用途 {request.use_case} に対応する候補がありません")
    elif not fitting:
        smallest = min(preset.min_vram_gb for preset in use_case_matches)
        reasons.append(
            f"VRAM予算 {request.vram_budget_gb}GB に収まる候補がありません（最小 {smallest}GB）"
        )
    if not fitting:
        return FastPresetSelection(
            status=STATUS_NO_FIT, preset=None, vram_tier=tier, reasons=tuple(reasons)
        )
    # 同じ入力なら常に同じ候補を選ぶよう、並び順は全キーで決める
    chosen = min(fitting, key=_selection_sort_key(request.priority))
    reasons.append(f"{request.priority} 優先で {chosen.preset_id} を選択しました")
    return FastPresetSelection(
        status=STATUS_SELECTED, preset=chosen, vram_tier=tier, reasons=tuple(reasons)
    )
