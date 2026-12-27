"""Txt2Img の用途・VRAM・ライセンス条件から生成手法を決定的に選ぶ純粋ロジック。

能力表（GenerationCapability の並び）と要求（GenerationIntent）だけを入力にし、
モデル読込や生成呼び出しは行わない。同じ入力からは常に同じ結果を返す。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

# 選択時の状態の優先順位。値が小さいほど先に選ぶ。
LIFECYCLE_RANK: dict[str, int] = {
    "recommended": 0,
    "supported": 1,
    "experimental": 2,
    "legacy": 3,
}
# 能力表に載っていても自動選択しない状態。
EXCLUDED_LIFECYCLES: frozenset[str] = frozenset({"discovered", "unavailable"})

SOURCE_AUTO = "auto"
SOURCE_MANUAL = "manual"
SOURCE_NONE = "none"


# {
#   責務: [GenerationCapability: 生成手法1件の用途・VRAM・ライセンス等の宣言を表す不変な能力記述]
#   フィールド: [
#     method_id: 手法の一意な識別子,
#     family: モデル家系の名前,
#     use_cases: 対応する用途の集合,
#     min_vram_gb: 必要VRAM（GB）の下限,
#     commercial_use_allowed: 商用利用が許可されているか,
#     lora_families: 利用できるLoRA家系の集合,
#     lifecycle: 状態（recommended / supported / experimental / legacy / discovered / unavailable）,
#     priority: 同じ状態の中での優先度（小さいほど先に選ぶ）,
#     license_name: ライセンス名（表示用の宣言）
#   ]
#   処理: [
#     1: 生成時に識別子・用途・状態・VRAMの値が妥当か確認する
#     2: 妥当なら不変な記述として保持する
#   ]
#   エラー: [ValueError: 識別子が空、用途が空、VRAMが負、未知の状態の場合]
# }
@dataclass(frozen=True)
class GenerationCapability:
    """生成手法の能力宣言。"""

    method_id: str
    family: str
    use_cases: frozenset[str]
    min_vram_gb: float
    commercial_use_allowed: bool
    lora_families: frozenset[str] = field(default_factory=frozenset)
    lifecycle: str = "supported"
    priority: int = 0
    license_name: str = ""

    # {
    #   責務: [__post_init__: 生成時に宣言値（識別子・用途・VRAM・状態）の妥当性を確認する]
    #   処理: [
    #     1: 識別子と用途が空でないことを確認する
    #     2: 必要VRAMが0以上であることを確認する
    #     3: 状態が既知の値であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 妥当なら何もせず、不正なら例外を送出する]
    #   エラー: [ValueError: 識別子・用途が空、VRAMが負、未知の状態の場合]
    # }
    def __post_init__(self) -> None:
        """宣言値の妥当性を確認する。"""
        if not self.method_id:
            raise ValueError("手法の識別子は空にできません")
        if not self.use_cases:
            raise ValueError(f"{self.method_id}: 用途を1つ以上宣言してください")
        if self.min_vram_gb < 0:
            raise ValueError(f"{self.method_id}: 必要VRAMは0以上で宣言してください")
        known = set(LIFECYCLE_RANK) | EXCLUDED_LIFECYCLES
        if self.lifecycle not in known:
            raise ValueError(f"{self.method_id}: 未知の状態です: {self.lifecycle}")


# {
#   責務: [GenerationIntent: 利用者が指定する生成要求（用途・利用可能資源・ライセンス・手動指定）を表す]
#   フィールド: [
#     use_case: 用途の名前（例: general, anime, typography）,
#     available_vram_gb: 利用可能なVRAM（GB）,
#     commercial_required: 商用利用が必須か,
#     required_lora_family: 必須のLoRA家系（無ければNone）,
#     manual_method_id: 利用者が手動で指定した手法の識別子（無ければNone）
#   ]
#   処理: [
#     1: 用途が空でないこと、VRAMが0以上であることを確認する
#     2: 妥当なら不変な要求として保持する
#   ]
#   エラー: [ValueError: 用途が空、またはVRAMが負の場合]
# }
@dataclass(frozen=True)
class GenerationIntent:
    """生成要求。"""

    use_case: str
    available_vram_gb: float
    commercial_required: bool = False
    required_lora_family: str | None = None
    manual_method_id: str | None = None

    # {
    #   責務: [__post_init__: 生成時に要求値（用途・利用可能VRAM）の妥当性を確認する]
    #   処理: [
    #     1: 用途が空でないことを確認する
    #     2: 利用可能VRAMが0以上であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 妥当なら何もせず、不正なら例外を送出する]
    #   エラー: [ValueError: 用途が空、または利用可能VRAMが負の場合]
    # }
    def __post_init__(self) -> None:
        """要求値の妥当性を確認する。"""
        if not self.use_case:
            raise ValueError("用途は空にできません")
        if self.available_vram_gb < 0:
            raise ValueError("利用可能VRAMは0以上で指定してください")


# {
#   責務: [RouteResult: 手法選択の結果（選ばれた手法・代替候補・除外理由・説明）を表す]
#   フィールド: [
#     selected_method_id: 選ばれた手法の識別子（無ければNone）,
#     source: 選択経路（auto / manual / none）,
#     fallback_method_ids: 選ばれた手法の次に使う代替候補の識別子（優先順）,
#     rejected: 除外された手法と理由の組（識別子の昇順）,
#     reason: 結果の説明文
#   ]
#   処理: [1: 選択結果と除外理由を不変な値として保持する]
# }
@dataclass(frozen=True)
class RouteResult:
    """手法選択の結果。"""

    selected_method_id: str | None
    source: str
    fallback_method_ids: tuple[str, ...]
    rejected: tuple[tuple[str, str], ...]
    reason: str


# {
#   責務: [_index_capabilities: 能力表を識別子で引けるように整理し、重複を拒否する]
#   処理: [
#     1: 各能力の識別子が未登録であることを確認する
#     2: 識別子から能力への辞書を作る
#   ]
#   引数: [capabilities: 能力宣言の並び]
#   戻り値: [dict[str, GenerationCapability]: 識別子から能力宣言への辞書]
#   エラー: [ValueError: 同じ識別子の能力が重複している場合]
# }
def _index_capabilities(
    capabilities: Iterable[GenerationCapability],
) -> dict[str, GenerationCapability]:
    indexed: dict[str, GenerationCapability] = {}
    for capability in capabilities:
        if capability.method_id in indexed:
            raise ValueError(f"能力表の識別子が重複しています: {capability.method_id}")
        indexed[capability.method_id] = capability
    return indexed


# {
#   責務: [_violations: 1つの能力が生成要求の各条件を満たさない理由を列挙する]
#   処理: [
#     1: 状態が自動選択の対象外か確認する
#     2: 用途が対応範囲にあるか確認する
#     3: 必要VRAMが利用可能VRAM以下か確認する
#     4: 商用必須なら商用利用が許可されているか確認する
#     5: LoRA家系が指定されていれば対応しているか確認する
#   ]
#   引数: [capability: 判定対象の能力宣言, intent: 生成要求]
#   戻り値: [list[str]: 満たさない条件の説明。空なら全条件を満たす]
# }
def _violations(capability: GenerationCapability, intent: GenerationIntent) -> list[str]:
    problems: list[str] = []
    if capability.lifecycle in EXCLUDED_LIFECYCLES:
        problems.append(f"状態 {capability.lifecycle} は自動選択の対象外")
    if intent.use_case not in capability.use_cases:
        problems.append(f"用途 {intent.use_case} に非対応")
    if capability.min_vram_gb > intent.available_vram_gb:
        problems.append(
            f"必要VRAM {capability.min_vram_gb}GB > 利用可能 {intent.available_vram_gb}GB"
        )
    if intent.commercial_required and not capability.commercial_use_allowed:
        problems.append("商用必須だが商用利用が許可されていない")
    if intent.required_lora_family is not None and (
        intent.required_lora_family not in capability.lora_families
    ):
        problems.append(f"LoRA家系 {intent.required_lora_family} に非対応")
    return problems


# {
#   責務: [_sort_key: 自動選択時の候補順を決める（状態・priority・識別子の順）]
#   処理: [
#     1: 状態の順位を取得する（未知の状態は末尾）
#     2: 状態の順位、priority、識別子の順のタプルを返す
#   ]
#   引数: [capability: 並べ替える能力宣言]
#   戻り値: [tuple[int, int, str]: 昇順に並べるためのキー]
# }
def _sort_key(capability: GenerationCapability) -> tuple[int, int, str]:
    rank = LIFECYCLE_RANK.get(capability.lifecycle, len(LIFECYCLE_RANK))
    return (rank, capability.priority, capability.method_id)


# {
#   責務: [route_txt2img: 用途・VRAM・ライセンス等の条件から、能力表の中で使う生成手法を決定的に選ぶ]
#   処理: [
#     1: 能力表を識別子で整理し、重複があれば拒否する
#     2: 手動指定があれば、その手法を採用し、未達の条件を説明に付ける
#     3: 手動指定が無ければ、各手法の条件判定を行い、満たすものだけを候補にする
#     4: 候補を状態・priority・識別子の順に並べ、先頭を選び残りを代替候補にする
#     5: 候補が無ければ、除外理由を含む結果を返す（例外にしない）
#   ]
#   引数: [
#     intent: 生成要求,
#     capabilities: 能力表（生成手法の能力宣言の並び）
#   ]
#   戻り値: [RouteResult: 選ばれた手法、代替候補、除外理由、説明]
#   エラー: [ValueError: 能力表の識別子が重複している場合]
# }
def route_txt2img(
    intent: GenerationIntent, capabilities: Iterable[GenerationCapability]
) -> RouteResult:
    table = _index_capabilities(capabilities)

    if intent.manual_method_id is not None:
        manual = table.get(intent.manual_method_id)
        if manual is None:
            return RouteResult(
                None,
                SOURCE_NONE,
                (),
                (),
                f"手動指定の手法が能力表にありません: {intent.manual_method_id}",
            )
        notes = _violations(manual, intent)
        reason = "手動指定を採用しました"
        if notes:
            reason += "（未達の条件: " + "; ".join(notes) + "）"
        return RouteResult(manual.method_id, SOURCE_MANUAL, (), (), reason + "。")

    eligible: list[GenerationCapability] = []
    rejected: list[tuple[str, str]] = []
    for method_id in sorted(table):
        capability = table[method_id]
        problems = _violations(capability, intent)
        if problems:
            rejected.append((method_id, "; ".join(problems)))
        else:
            eligible.append(capability)

    if not table:
        return RouteResult(None, SOURCE_NONE, (), (), "能力表が空のため、手法を選べません。")
    if not eligible:
        return RouteResult(
            None,
            SOURCE_NONE,
            (),
            tuple(rejected),
            "条件を満たす手法がありません（用途・VRAM・ライセンス・LoRAの条件を確認してください）。",
        )

    ordered = sorted(eligible, key=_sort_key)
    selected = ordered[0]
    fallbacks = tuple(capability.method_id for capability in ordered[1:])
    return RouteResult(
        selected.method_id,
        SOURCE_AUTO,
        fallbacks,
        tuple(rejected),
        f"条件を満たす {len(ordered)} 件から {selected.method_id} を選びました。",
    )
