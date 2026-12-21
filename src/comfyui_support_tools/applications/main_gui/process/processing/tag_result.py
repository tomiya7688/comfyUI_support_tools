"""Inspector compatibility exports for shared Tagger result normalization."""

from typing import Any

from comfyui_support_tools.shared.tag_result_normalizer import parse_tag_result


# {
# 責務: [ 旧形式（{"tag": {名前: 信頼度}}）を含むTagger結果から内容タグを取り出す ]
# 処理: [ 1: 空のtags応答を判定する, 2: tag辞書があれば取り出す, 3: 共通の結果解析で内容タグを得る ]
# 引数: [ payload: Tagger応答, threshold: 閾値 ]
# 戻り値: [ tuple[str]: 内容タグ ]
# }
def parse_tags(payload: Any, threshold: float) -> tuple[str, ...]:
    """Retain the older flat {"tag": {name: confidence}} API."""
    if isinstance(payload, dict) and payload.get("tags") == [] and set(payload).issubset({"tags", "style"}):
        return ()
    if isinstance(payload, dict) and isinstance(payload.get("tag"), dict):
        payload = payload["tag"]
    return parse_tag_result(payload, threshold, threshold).content_tags
