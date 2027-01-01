"""Immutable Action/Inspector messages. No widgets, handles or backend modules."""
from dataclasses import dataclass
from comfyui_support_tools.shared.contracts.media_item import MediaItem


# {
# 責務: [ ScoredLabel: タグ名と信頼度スコアの組を保持する ]
# フィールド: [ name: タグ名, score: 信頼度 ]
# }
@dataclass(frozen=True)
class ScoredLabel:
    name: str
    score: float


# {
# 責務: [ NormalizedTagResult: Tagger応答を分類別に正規化した結果を保持する ]
# フィールド: [ content_tags: 内容タグ, character_tags: キャラクタータグ, copyright_tags: 作品タグ, rating: 最大スコアの評価, caption: キャプション, content_scores: 内容タグの全スコア, character_scores: キャラクタータグの全スコア, rating_scores: 評価の全スコア, backend: 解決済みbackend id, model: モデル名 ]
# }
@dataclass(frozen=True)
class NormalizedTagResult:
    content_tags: tuple[str, ...] = ()
    character_tags: tuple[str, ...] = ()
    copyright_tags: tuple[str, ...] = ()
    rating: str = ""
    caption: str = ""
    content_scores: tuple[ScoredLabel, ...] = ()
    character_scores: tuple[ScoredLabel, ...] = ()
    rating_scores: tuple[ScoredLabel, ...] = ()
    backend: str = ""
    model: str = ""


# {
# 責務: [ MediaNotes: メディアに付けるタグ・プロンプト等の手動および解析由来のメモを保持する ]
# フィールド: [ content_tags: 内容タグ, style_tags: 画風タグ, prompt: プロンプト, negative_prompt: ネガティブプロンプト, character: キャラクター名, dataset: データセット名, character_tags: キャラクタータグ, copyright_tags: 作品タグ, rating: 評価, caption: キャプション, tagger_backend: 使用したbackend id ]
# }
@dataclass(frozen=True)
class MediaNotes:
    content_tags: tuple[str, ...] = ()
    style_tags: tuple[str, ...] = ()
    prompt: str = ""
    negative_prompt: str = ""
    character: str = ""
    dataset: str = ""
    character_tags: tuple[str, ...] = ()
    copyright_tags: tuple[str, ...] = ()
    rating: str = ""
    caption: str = ""
    tagger_backend: str = ""
    tagger_model: str = ""
    content_scores: tuple[ScoredLabel, ...] = ()
    character_scores: tuple[ScoredLabel, ...] = ()
    rating_scores: tuple[ScoredLabel, ...] = ()


# {
# 責務: [ TaggerSettings: Tagger接続と判定閾値の設定を保持する ]
# フィールド: [ url: Tagger endpoint URL, model: モデル名, threshold: 内容タグの閾値, character_threshold: キャラクタータグの閾値, timeout: 通信timeout秒, backend: backend id（既定 auto_http） ]
# }
@dataclass(frozen=True)
class TaggerSettings:
    url: str = ""
    model: str = ""
    threshold: float = 0.35
    character_threshold: float = 0.85
    timeout: float = 30.0
    backend: str = "auto_http"


# {
# 責務: [ ExportSettings: Tag結果の書き出し方法の設定を保持する ]
# フィールド: [ caption_sidecar: キャプションtxtを書くか, metadata_sidecar: 構造化metadata JSONを書くか, batch_txt_path: 一括txtの出力先, include_style_in_caption: 画風タグをキャプションに含めるか, overwrite: 既存fileを上書きするか ]
# }
@dataclass(frozen=True)
class ExportSettings:
    caption_sidecar: bool = True
    metadata_sidecar: bool = True
    batch_txt_path: str = ""
    include_style_in_caption: bool = False
    overwrite: bool = False


# {
# 責務: [ MediaExportRecord: 書き出し対象のメディア項目と、そのメモを組で保持する ]
# フィールド: [ item: 対象メディア, notes: 対象のメモ ]
# }
@dataclass(frozen=True)
class MediaExportRecord:
    item: MediaItem
    notes: MediaNotes


# {
# 責務: [ ActionDefinition: Inspectorが実行できるアクションの定義を保持する ]
# フィールド: [ id: アクションid, label: 表示名, kinds: 対象となるメディア種別, unavailable: 利用不可の既定理由 ]
# }
@dataclass(frozen=True)
class ActionDefinition:
    id: str
    label: str
    kinds: tuple[str, ...]
    unavailable: str = ""


# {
# 責務: [ ActionAvailability: アクション定義と現在の実行可否・理由を保持する ]
# フィールド: [ definition: アクション定義, enabled: 実行可能か, reason: 実行不可の理由 ]
# }
@dataclass(frozen=True)
class ActionAvailability:
    definition: ActionDefinition
    enabled: bool
    reason: str = ""


# {
# 責務: [ ActionRequest: Inspectorへのアクション実行依頼を保持する ]
# フィールド: [ token: 依頼識別子, kind: アクション種別, settings: Tagger設定, items: 対象メディア, export_settings: 書き出し設定（任意）, export_records: 書き出し対象（任意） ]
# }
@dataclass(frozen=True)
class ActionRequest:
    token: int
    kind: str
    settings: TaggerSettings
    items: tuple[MediaItem, ...] = ()
    export_settings: ExportSettings | None = None
    export_records: tuple[MediaExportRecord, ...] = ()


# {
# 責務: [ ActionEvent: アクション実行の進捗・結果の通知を保持する ]
# フィールド: [ token: 依頼識別子, kind: アクション種別, item: 対象メディア（任意）, tags: 結果タグ, models: 利用モデル名, message: 表示メッセージ, failed: 失敗したか ]
# }
@dataclass(frozen=True)
class ActionEvent:
    token: int
    kind: str
    item: MediaItem | None = None
    tags: tuple[str, ...] = ()
    models: tuple[str, ...] = ()
    message: str = ""
    failed: bool = False


# {
# 責務: [ InspectorStatus: Inspectorの表示用の状態を保持する ]
# フィールド: [ settings: Tagger設定, models: 取得済みモデル名, busy: 実行中か, ready: 準備完了か, message: 表示メッセージ ]
# }
@dataclass(frozen=True)
class InspectorStatus:
    settings: TaggerSettings
    models: tuple[str, ...]
    busy: bool
    ready: bool
    message: str
