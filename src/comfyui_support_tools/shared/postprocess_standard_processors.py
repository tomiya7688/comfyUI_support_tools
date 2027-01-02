"""標準Post Processor（判定系と変換系）を Processor の同じAPIで提供する純粋ロジック。

標準Processorは Registry に登録して使う通常の Processor であり、Core は直接参照しない。
判定系は上流の特徴量（features）とタグを見て合否を返し、変換系は寸法とメタデータを変える。
ピクセルの変換（色補正・ぼかし・背景透過など）は外部依存の選定が未決のため含めない。
"""

from __future__ import annotations

from collections.abc import Mapping

from comfyui_support_tools.shared.postprocess_geometry import (
    Size,
    compute_cover_crop,
    compute_fit_size,
    compute_letterbox_rect,
)
from comfyui_support_tools.shared.postprocess_processor_registry import (
    JUDGE,
    TRANSFORM,
    Processor,
    ProcessorRegistry,
    ProcessPayload,
    StepOutcome,
)


# {
# 責務: [ build_standard_processors: 標準Processorの宣言を作る ]
# 処理: [ 1: 判定系（タグ条件・顔数・品質・類似度）を作る, 2: 変換系（縮小・切り抜き・余白・メタデータ付与）を作る, 3: まとめて返す ]
# 引数: []
# 戻り値: [ processors: 標準Processorの tuple ]
# 補足: [ 依存ライブラリを使わないため、健全性は常に利用可能 ]
# }
def build_standard_processors() -> tuple[Processor, ...]:
    return (
        Processor(
            name="tag_condition",
            kind=JUDGE,
            settings_schema={"required_tags": "str_list"},
            apply=_apply_tag_condition,
            capability=frozenset({"judge", "tags"}),
        ),
        Processor(
            name="face_count",
            kind=JUDGE,
            settings_schema={"min_count": "int", "max_count": "int"},
            apply=_apply_face_count,
            capability=frozenset({"judge", "face"}),
        ),
        Processor(
            name="quality",
            kind=JUDGE,
            settings_schema={"min_score": "float"},
            apply=_apply_quality,
            capability=frozenset({"judge", "failure_detection"}),
        ),
        Processor(
            name="similarity",
            kind=JUDGE,
            settings_schema={"min_similarity": "float"},
            apply=_apply_similarity,
            capability=frozenset({"judge", "similarity"}),
        ),
        Processor(
            name="resize_fit",
            kind=TRANSFORM,
            settings_schema={"box_width": "int", "box_height": "int"},
            apply=_apply_resize_fit,
            capability=frozenset({"transform", "resize"}),
        ),
        Processor(
            name="crop_cover",
            kind=TRANSFORM,
            settings_schema={"width": "int", "height": "int"},
            apply=_apply_crop_cover,
            capability=frozenset({"transform", "crop"}),
        ),
        Processor(
            name="letterbox",
            kind=TRANSFORM,
            settings_schema={"canvas_width": "int", "canvas_height": "int"},
            apply=_apply_letterbox,
            capability=frozenset({"transform", "padding"}),
        ),
        Processor(
            name="metadata_inject",
            kind=TRANSFORM,
            settings_schema={"key": "str", "value": "str"},
            apply=_apply_metadata_inject,
            capability=frozenset({"transform", "metadata"}),
        ),
    )


# {
# 責務: [ register_standard_processors: 標準Processorを Registry に登録する ]
# 処理: [ 1: 標準Processorの宣言を作る, 2: 1つずつ Registry に登録する ]
# 引数: [ registry: 登録先の Registry ]
# 戻り値: []
# 副作用: [ Registry に標準Processorを追加する ]
# エラー: [ ProcessorError: 同名の処理が既に登録されている場合 ]
# }
def register_standard_processors(registry: ProcessorRegistry) -> None:
    for processor in build_standard_processors():
        registry.register(processor)


# {
# 責務: [ _apply_tag_condition: 必要なタグが全て付いているか判定する ]
# 処理: [ 1: 必要なタグが全てペイロードのタグにあるか確認する, 2: 合否と理由を返す ]
# 引数: [ payload: 入力ペイロード, settings: required_tags を持つ検証済み設定 ]
# 戻り値: [ outcome: 判定結果（ペイロードは変えない） ]
# }
def _apply_tag_condition(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    required = tuple(settings["required_tags"])  # type: ignore[arg-type]
    missing = sorted(tag for tag in required if tag not in payload.tags)
    if missing:
        return StepOutcome(payload=payload, verdict=False, detail=f"不足タグ: {missing}")
    return StepOutcome(payload=payload, verdict=True, detail="必要なタグが揃っています")


# {
# 責務: [ _apply_face_count: 上流の顔数が指定範囲にあるか判定する ]
# 処理: [ 1: features の face_count を取り出す, 2: 欠けていれば不合格にする, 3: 範囲内か確認する ]
# 引数: [ payload: 入力ペイロード, settings: min_count と max_count を持つ検証済み設定 ]
# 戻り値: [ outcome: 判定結果（ペイロードは変えない） ]
# }
def _apply_face_count(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    count = payload.features.get("face_count")
    if not isinstance(count, int) or isinstance(count, bool):
        return StepOutcome(payload=payload, verdict=False, detail="face_count の特徴量がありません")
    low = settings["min_count"]
    high = settings["max_count"]
    ok = low <= count <= high  # type: ignore[operator]
    return StepOutcome(payload=payload, verdict=ok, detail=f"顔数 {count}（範囲 {low}〜{high}）")


# {
# 責務: [ _apply_quality: 上流の品質スコアが下限以上か判定する（失敗検出の閾値判定）]
# 処理: [ 1: features の quality_score を取り出す, 2: 欠けていれば不合格にする, 3: 下限以上か確認する ]
# 引数: [ payload: 入力ペイロード, settings: min_score を持つ検証済み設定 ]
# 戻り値: [ outcome: 判定結果（ペイロードは変えない） ]
# }
def _apply_quality(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    score = payload.features.get("quality_score")
    if not isinstance(score, (int, float)) or isinstance(score, bool):
        return StepOutcome(
            payload=payload, verdict=False, detail="quality_score の特徴量がありません"
        )
    threshold = settings["min_score"]
    ok = float(score) >= float(threshold)  # type: ignore[arg-type]
    return StepOutcome(
        payload=payload, verdict=ok, detail=f"品質 {float(score)}（下限 {threshold}）"
    )


# {
# 責務: [ _apply_similarity: 上流の類似度が下限以上か判定する ]
# 処理: [ 1: features の similarity を取り出す, 2: 欠けていれば不合格にする, 3: 下限以上か確認する ]
# 引数: [ payload: 入力ペイロード, settings: min_similarity を持つ検証済み設定 ]
# 戻り値: [ outcome: 判定結果（ペイロードは変えない） ]
# }
def _apply_similarity(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    value = payload.features.get("similarity")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return StepOutcome(payload=payload, verdict=False, detail="similarity の特徴量がありません")
    threshold = settings["min_similarity"]
    ok = float(value) >= float(threshold)  # type: ignore[arg-type]
    return StepOutcome(
        payload=payload, verdict=ok, detail=f"類似度 {float(value)}（下限 {threshold}）"
    )


# {
# 責務: [ _apply_resize_fit: 縦横比を保って箱に収まる寸法へ変換する ]
# 処理: [ 1: 箱の寸法を Size にする, 2: compute_fit_size で出力寸法を求める, 3: 寸法を差し替えたペイロードを返す ]
# 引数: [ payload: 入力ペイロード, settings: box_width と box_height を持つ検証済み設定 ]
# 戻り値: [ outcome: 変換後のペイロード（verdict なし） ]
# }
def _apply_resize_fit(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    box = Size(width=settings["box_width"], height=settings["box_height"])  # type: ignore[arg-type]
    fitted = compute_fit_size(payload.size, box)
    return StepOutcome(
        payload=_with_size(payload, fitted), detail=f"寸法 {fitted.width}x{fitted.height}"
    )


# {
# 責務: [ _apply_crop_cover: 目標寸法を覆うように切り抜き、切り抜き後の寸法にする ]
# 処理: [ 1: 目標寸法を Size にする, 2: compute_cover_crop で切り抜き矩形を求める, 3: 矩形の寸法にしたペイロードを返す ]
# 引数: [ payload: 入力ペイロード, settings: width と height を持つ検証済み設定 ]
# 戻り値: [ outcome: 変換後のペイロード（verdict なし） ]
# }
def _apply_crop_cover(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    target = Size(width=settings["width"], height=settings["height"])  # type: ignore[arg-type]
    rect = compute_cover_crop(payload.size, target)
    cropped = Size(width=rect.width, height=rect.height)
    return StepOutcome(
        payload=_with_size(payload, cropped), detail=f"切り抜き {cropped.width}x{cropped.height}"
    )


# {
# 責務: [ _apply_letterbox: キャンバスに収まるように余白を付け、キャンバスの寸法にする ]
# 処理: [ 1: キャンバスの寸法を Size にする, 2: compute_letterbox_rect で配置矩形を求める, 3: キャンバス寸法にしたペイロードを返す ]
# 引数: [ payload: 入力ペイロード, settings: canvas_width と canvas_height を持つ検証済み設定 ]
# 戻り値: [ outcome: 変換後のペイロード（verdict なし） ]
# }
def _apply_letterbox(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    canvas = Size(width=settings["canvas_width"], height=settings["canvas_height"])  # type: ignore[arg-type]
    compute_letterbox_rect(payload.size, canvas)
    return StepOutcome(
        payload=_with_size(payload, canvas), detail=f"余白付き {canvas.width}x{canvas.height}"
    )


# {
# 責務: [ _apply_metadata_inject: 指定の鍵と値をメタデータに付与する ]
# 処理: [ 1: 既存のメタデータを複製する, 2: 鍵に値を入れる, 3: 新しいメタデータを持つペイロードを返す ]
# 引数: [ payload: 入力ペイロード, settings: key と value を持つ検証済み設定 ]
# 戻り値: [ outcome: 変換後のペイロード（verdict なし） ]
# }
def _apply_metadata_inject(payload: ProcessPayload, settings: Mapping[str, object]) -> StepOutcome:
    metadata = dict(payload.metadata)
    metadata[str(settings["key"])] = str(settings["value"])
    updated = ProcessPayload(
        size=payload.size,
        tags=payload.tags,
        features=payload.features,
        metadata=metadata,
    )
    return StepOutcome(payload=updated, detail=f"メタデータ {settings['key']} を付与")


# {
# 責務: [ _with_size: 寸法だけを差し替えた新しいペイロードを作る ]
# 処理: [ 1: タグ・特徴量・メタデータを引き継ぐ, 2: 新しい寸法で生成する ]
# 引数: [ payload: 元のペイロード, size: 新しい寸法 ]
# 戻り値: [ payload: 寸法を差し替えた新しいペイロード ]
# }
def _with_size(payload: ProcessPayload, size: Size) -> ProcessPayload:
    return ProcessPayload(
        size=size,
        tags=payload.tags,
        features=payload.features,
        metadata=payload.metadata,
    )


__all__ = ["build_standard_processors", "register_standard_processors"]
