"""Worker-to-owner messages. Tokens reject stale folder/view results."""
from dataclasses import dataclass
from comfyui_support_tools.shared.contracts.media_item import MediaItem
from comfyui_support_tools.shared.contracts.media_preview import MediaPreview


# {
# 責務: [ MediaEvent: メディア一覧の更新通知を保持する ]
# フィールド: [ kind: 通知種別, token: 依頼識別子, items: 対象メディア, preview: プレビュー（任意）, message: 表示メッセージ ]
# }
@dataclass(frozen=True)
class MediaEvent:
    kind: str
    token: int
    items: tuple[MediaItem, ...] = ()
    preview: MediaPreview | None = None
    message: str = ""
