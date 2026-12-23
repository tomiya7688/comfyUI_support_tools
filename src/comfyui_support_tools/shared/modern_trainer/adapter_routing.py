"""Modern Trainer Adapter の architecture 対応表と adapter 種別の判定（純粋ロジック）。

trainer 本体・GPU・実モデルを呼ばず、architecture 名の正規化と対応表の参照だけを行う。
trainer 固有の能力 probe や config 変換は後続段階で扱う。
既存の家族値（ModelFamily）は流用し、新しい architecture（FLUX.2 等）だけを追加する。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from ..model_identity import ModelFamily

# architecture 名の正規化で取り除く区切り文字（空白・ピリオド・アンダースコア・ハイフン）。
_SEPARATOR_PATTERN = re.compile(r"[\s._\-]+")


# {
#   責務: [
#     TrainerAdapterKind: 学習に使う trainer adapter の種別を表す
#   ]
#   フィールド: [
#     value: 種別の文字列値（simpletuner / ai_toolkit / sd_scripts / unsupported）
#   ]
#   補足: [
#     SIMPLETUNER: SimpleTuner 経路
#     AI_TOOLKIT: AI Toolkit 経路
#     SD_SCRIPTS: kohya-ss sd-scripts 経路
#     UNSUPPORTED: 対応する adapter が無い（自動選択しない）
#   ]
# }
class TrainerAdapterKind(str, Enum):
    """学習 trainer adapter の種別。"""

    SIMPLETUNER = "simpletuner"
    AI_TOOLKIT = "ai_toolkit"
    SD_SCRIPTS = "sd_scripts"
    UNSUPPORTED = "unsupported"


# {
#   責務: [
#     ArchitectureSpec: architecture 1件の対応表の行（別名・対応 adapter・根拠）を保持する
#   ]
#   フィールド: [
#     architecture_id: 正規の architecture 識別子
#     aliases: 正規化後に一致させる別名の一覧（architecture_id 自身は含めない）
#     adapters: 対応する adapter 種別（先頭ほど優先）
#     note: 対応表の並びを決めた根拠の説明
#   ]
# }
@dataclass(frozen=True)
class ArchitectureSpec:
    """architecture の対応表の1行を表す不変データ。"""

    architecture_id: str
    aliases: tuple[str, ...]
    adapters: tuple[TrainerAdapterKind, ...]
    note: str


# {
#   責務: [
#     AdapterRoute: architecture に対する adapter 判定の結果を保持する
#   ]
#   フィールド: [
#     architecture_id: 判定した architecture 識別子（未知なら None）
#     adapter_kind: 採用する adapter 種別（判定不能なら UNSUPPORTED）
#     supported_adapters: 対応する adapter 種別の一覧（優先順）
#     reason: 判定理由の説明文
#   ]
# }
@dataclass(frozen=True)
class AdapterRoute:
    """architecture から決めた adapter 種別と理由を表す不変データ。"""

    architecture_id: str | None
    adapter_kind: TrainerAdapterKind
    supported_adapters: tuple[TrainerAdapterKind, ...]
    reason: str


# 対応表。architecture ごとに対応 adapter を優先順で並べる（実測やtrainer probe は後続段階）。
# 既存の家族値は ModelFamily から流用し、FLUX.2 は dev と klein で別行にして同じ preset を流用しない。
_ARCHITECTURE_SPECS: tuple[ArchitectureSpec, ...] = (
    ArchitectureSpec(
        ModelFamily.SD_1_5.value,
        ("stable diffusion 1.5",),
        (TrainerAdapterKind.SD_SCRIPTS,),
        "SD1.5 の標準 LoRA は sd-scripts の経路を優先する。",
    ),
    ArchitectureSpec(
        ModelFamily.SDXL.value,
        ("stable diffusion xl",),
        (TrainerAdapterKind.SD_SCRIPTS,),
        "SDXL は LoRA エコシステム互換を重視し sd-scripts を優先する。",
    ),
    ArchitectureSpec(
        ModelFamily.FLUX.value,
        ("flux.1",),
        (TrainerAdapterKind.SD_SCRIPTS, TrainerAdapterKind.AI_TOOLKIT),
        "FLUX.1 は既存の sd-scripts 経路を優先し、AI Toolkit を予備にする。",
    ),
    ArchitectureSpec(
        ModelFamily.ANIMA.value,
        (),
        (TrainerAdapterKind.SD_SCRIPTS, TrainerAdapterKind.AI_TOOLKIT),
        "Anima は sd-scripts を優先し、AI Toolkit を予備にする。",
    ),
    ArchitectureSpec(
        "sd3",
        ("sd3.5", "stable diffusion 3"),
        (TrainerAdapterKind.SD_SCRIPTS, TrainerAdapterKind.SIMPLETUNER),
        "SD3/3.5 は sd-scripts を優先し、SimpleTuner を予備にする。",
    ),
    ArchitectureSpec(
        "flux2_dev",
        ("flux.2 dev",),
        (TrainerAdapterKind.AI_TOOLKIT, TrainerAdapterKind.SIMPLETUNER),
        "FLUX.2 dev は klein と text encoder が異なるため別行にする。AI Toolkit を優先する。",
    ),
    ArchitectureSpec(
        "flux2_klein",
        ("flux.2 klein", "flux.2 klein 9b", "flux.2 klein 4b"),
        (TrainerAdapterKind.AI_TOOLKIT, TrainerAdapterKind.SIMPLETUNER),
        "FLUX.2 klein は dev と別 architecture として扱う。AI Toolkit を優先する。",
    ),
    ArchitectureSpec(
        "qwen_image",
        ("qwen image",),
        (TrainerAdapterKind.AI_TOOLKIT, TrainerAdapterKind.SIMPLETUNER),
        "Qwen-Image は大きな text encoder を持つため、AI Toolkit を優先する。",
    ),
    ArchitectureSpec(
        "qwen_image_2_1",
        (),
        (TrainerAdapterKind.SIMPLETUNER, TrainerAdapterKind.AI_TOOLKIT),
        "Qwen-Image 2.1 は SimpleTuner の model 固有経路（multi-stage / assistant LoRA）を優先する。",
    ),
    ArchitectureSpec(
        "qwen_image_edit",
        ("qwen image edit",),
        (TrainerAdapterKind.AI_TOOLKIT, TrainerAdapterKind.SIMPLETUNER),
        "Qwen-Image Edit は control/reference 画像の paired dataset を要するため、別行にする。",
    ),
    ArchitectureSpec(
        "krea2",
        (),
        (TrainerAdapterKind.AI_TOOLKIT, TrainerAdapterKind.SIMPLETUNER),
        "Krea2 は AI Toolkit を優先し、SimpleTuner を予備にする。",
    ),
    ArchitectureSpec(
        "hidream",
        (),
        (TrainerAdapterKind.SIMPLETUNER,),
        "HiDream は SimpleTuner の LoRA/PEFT 経路のみを対応とする。",
    ),
    ArchitectureSpec(
        "hunyuan_image",
        ("hunyuan image",),
        (TrainerAdapterKind.SD_SCRIPTS,),
        "HunyuanImage 系は sd-scripts の対応を根拠にする。",
    ),
)


# {
#   責務: [
#     normalize_architecture_name: architecture 名を照合用の形へ正規化する
#   ]
#   処理: [
#     1: 大文字小文字を区別しない形（casefold）にする
#     2: 空白・ピリオド・アンダースコア・ハイフンを取り除く
#   ]
#   引数: [
#     name: 利用者または設定から来た architecture 名
#   ]
#   戻り値: [
#     key: 照合用に正規化した文字列
#   ]
# }
def normalize_architecture_name(name: str) -> str:
    """architecture 名を照合用の形に正規化する。"""
    return _SEPARATOR_PATTERN.sub("", name.casefold())


# {
#   責務: [
#     _build_index: 正規化した名前から対応表の行を引く索引を作る
#   ]
#   処理: [
#     1: architecture_id と各別名を正規化して索引に入れる
#     2: 異なる行が同じ正規化名を持つ場合は ValueError にする
#   ]
#   引数: []
#   戻り値: [
#     index: 正規化名から ArchitectureSpec への対応
#   ]
#   エラー: [
#     ValueError: 異なる行の名前が正規化後に衝突する場合
#   ]
# }
def _build_index() -> dict[str, ArchitectureSpec]:
    """対応表から正規化名の索引を作る。"""
    index: dict[str, ArchitectureSpec] = {}
    for spec in _ARCHITECTURE_SPECS:
        for name in (spec.architecture_id, *spec.aliases):
            key = normalize_architecture_name(name)
            existing = index.get(key)
            if existing is not None and existing is not spec:
                raise ValueError(
                    f"architecture name {name!r} collides with {existing.architecture_id!r}."
                )
            index[key] = spec
    return index


_ARCHITECTURE_INDEX: dict[str, ArchitectureSpec] = _build_index()


# {
#   責務: [
#     known_architecture_ids: 対応表に登録された architecture 識別子の一覧を返す
#   ]
#   処理: [
#     1: 対応表の行の順に architecture_id を集める
#   ]
#   引数: []
#   戻り値: [
#     ids: architecture_id のタプル
#   ]
# }
def known_architecture_ids() -> tuple[str, ...]:
    """対応表に登録された architecture 識別子を表の順に返す。"""
    return tuple(spec.architecture_id for spec in _ARCHITECTURE_SPECS)


# {
#   責務: [
#     resolve_adapter_route: architecture 名（と任意の手動固定 adapter）から採用する adapter を決める
#   ]
#   処理: [
#     1: 手動固定の値が既知の adapter 種別か検証する（未知または unsupported は ValueError）
#     2: architecture 名を正規化して対応表を引く（無ければ UNSUPPORTED）
#     3: 手動固定があれば、その adapter が対応表に有る場合だけ採用する（無ければ UNSUPPORTED）
#     4: 手動固定が無ければ対応表の先頭 adapter を採用する
#   ]
#   引数: [
#     architecture: 利用者または設定から来た architecture 名
#     pinned_adapter: 手動固定する adapter 種別の値（無ければ None）
#   ]
#   戻り値: [
#     route: 判定した architecture・採用 adapter・対応一覧・理由
#   ]
#   エラー: [
#     ValueError: 手動固定の値が既知の adapter 種別でない、または unsupported の場合
#   ]
# }
def resolve_adapter_route(architecture: str, pinned_adapter: str | None = None) -> AdapterRoute:
    """architecture 名から採用する trainer adapter を決める。"""
    pinned: TrainerAdapterKind | None = None
    if pinned_adapter is not None:
        try:
            pinned = TrainerAdapterKind(pinned_adapter)
        except ValueError as error:
            raise ValueError(f"unknown trainer adapter: {pinned_adapter!r}.") from error
        if pinned is TrainerAdapterKind.UNSUPPORTED:
            raise ValueError("unsupported cannot be pinned as a trainer adapter.")

    spec = _ARCHITECTURE_INDEX.get(normalize_architecture_name(architecture))
    if spec is None:
        return AdapterRoute(
            None,
            TrainerAdapterKind.UNSUPPORTED,
            (),
            f"対応表に無い architecture です: {architecture!r}。",
        )

    if pinned is not None:
        if pinned not in spec.adapters:
            return AdapterRoute(
                spec.architecture_id,
                TrainerAdapterKind.UNSUPPORTED,
                spec.adapters,
                f"手動固定の {pinned.value} は {spec.architecture_id} に対応していません。",
            )
        return AdapterRoute(
            spec.architecture_id,
            pinned,
            spec.adapters,
            f"利用者が {pinned.value} を手動固定しました。",
        )

    return AdapterRoute(
        spec.architecture_id,
        spec.adapters[0],
        spec.adapters,
        f"{spec.note}（{spec.adapters[0].value} を採用）",
    )
