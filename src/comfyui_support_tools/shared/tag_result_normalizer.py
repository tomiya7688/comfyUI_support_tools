"""Pure normalization of common and PixAI Tagger response payloads."""

from __future__ import annotations

import math
from typing import Any

from comfyui_support_tools.shared.contracts.inspector_contracts import NormalizedTagResult, ScoredLabel
from comfyui_support_tools.shared.contracts.tagger_backend import resolve_backend

MAX_LABELS = 2000
MAX_LABEL_CHARS = 16384
MAX_CAPTION = 8192


# {
# 責務: [ _validate_label: 1件のタグ名と信頼度を検証しScoredLabelにする ]
# 処理: [ 1: 名前が空でなく256字以下で制御文字を含まないか確認する, 2: scoreが有限な0〜1の数値（bool除く）か確認する, 3: 名前を整形してScoredLabelを返す ]
# 引数: [ name: タグ名の候補, score: 信頼度の候補 ]
# 戻り値: [ label: ScoredLabel（不正ならValueError） ]
# }
def _validate_label(name: Any, score: Any) -> ScoredLabel:
    if (
        not isinstance(name, str) or not name.strip() or len(name) > 256
        or any(ord(char) < 32 for char in name)
        or isinstance(score, bool) or not isinstance(score, (int, float))
        or not math.isfinite(score) or not 0 <= score <= 1
    ):
        raise ValueError("Invalid tag name or confidence")
    return ScoredLabel(name.strip(), float(score))


# {
# 責務: [ _dedupe: 同名タグを1件にまとめ、高いスコアを残す ]
# 処理: [ 1: 初出順を記録する, 2: 同名は高いscoreのものへ置き換える, 3: 初出順で返す ]
# 引数: [ entries: ScoredLabelの列 ]
# 戻り値: [ labels: 重複除去後のtuple ]
# }
def _dedupe(entries: tuple[ScoredLabel, ...]) -> tuple[ScoredLabel, ...]:
    best: dict[str, ScoredLabel] = {}
    order: list[str] = []
    for entry in entries:
        if entry.name not in best:
            order.append(entry.name)
            best[entry.name] = entry
        elif entry.score > best[entry.name].score:
            best[entry.name] = entry
    return tuple(best[name] for name in order)


# {
# 責務: [ _entries: 任意形式のタグ値をScoredLabelの列に変換する ]
# 処理: [ 1: Noneは空にする, 2: 文字列はカンマ区切りを信頼度1.0で読む, 3: dictは件数上限とscore型を確認して読む, 4: listは文字列またはdictの要素を読む, 5: それ以外はValueErrorにする ]
# 引数: [ value: タグ値 ]
# 戻り値: [ labels: 重複除去後のScoredLabel列 ]
# }
def _entries(value: Any) -> tuple[ScoredLabel, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        labels = (part.strip() for part in value.split(","))
        return _dedupe(tuple(_validate_label(label, 1.0) for label in labels if label))
    if isinstance(value, dict):
        if len(value) > MAX_LABELS or not all(
            isinstance(score, (int, float)) and not isinstance(score, bool)
            for score in value.values()
        ):
            raise ValueError("Unsupported tag mapping")
        return _dedupe(tuple(_validate_label(name, score) for name, score in value.items()))
    if isinstance(value, list):
        if len(value) > MAX_LABELS:
            raise ValueError("Too many tags")
        results = []
        for record in value:
            if isinstance(record, str):
                results.append(_validate_label(record, 1.0))
            elif isinstance(record, dict):
                results.append(_validate_label(
                    record.get("name", record.get("tag")),
                    record.get("confidence", record.get("score", 1.0)),
                ))
            else:
                raise ValueError("Unsupported tag entry")
        return _dedupe(tuple(results))
    raise ValueError("Unsupported tag response")


# {
# 責務: [ _unwrap: 応答のresult・data包装を最大4段まで取り除く ]
# 処理: [ 1: errorキーがあればValueErrorにする, 2: 単独のresult・data包装を取り除く, 3: 包装がなくなったら値を返す ]
# 引数: [ payload: Tagger応答 ]
# 戻り値: [ value: 包装を取り除いた値 ]
# }
def _unwrap(payload: Any) -> Any:
    value = payload
    for _ in range(4):
        if not isinstance(value, dict):
            return value
        if "error" in value:
            raise ValueError("Tagger returned an error object")
        wrapper = next((name for name in ("result", "data") if name in value and len(value) == 1), None)
        if wrapper is None:
            return value
        value = value[wrapper]
    return value


# {
# 責務: [ _category_node: タグ分類を含む辞書の位置を特定する ]
# 処理: [ 1: 辞書でなければそのまま返す, 2: tags内に分類キーがあればtagsを返す, 3: それ以外は元の辞書を返す ]
# 引数: [ node: 応答の一部 ]
# 戻り値: [ node: 分類を含むnode ]
# }
def _category_node(node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    tags = node.get("tags")
    category_names = {
        "general", "general_tags", "character", "character_tags",
        "copyright", "copyright_tags", "rating", "ratings",
    }
    return tags if isinstance(tags, dict) and category_names.intersection(tags) else node


# {
# 責務: [ _pick: 辞書から候補キーの最初に存在する値を取り出す ]
# 処理: [ 1: 辞書なら候補順に探す, 2: 見つからなければNoneを返す ]
# 引数: [ node: 辞書または任意値, names: 候補キー ]
# 戻り値: [ value: 見つかった値またはNone ]
# }
def _pick(node: Any, names: tuple[str, ...]) -> Any:
    if isinstance(node, dict):
        return next((node[name] for name in names if name in node), None)
    return None


# {
# 責務: [ _filtered: 閾値以上のタグに絞り、総文字数の上限を確認する ]
# 処理: [ 1: scoreが閾値以上のものを残す, 2: 名前の合計が16384字を超えればValueErrorにする ]
# 引数: [ entries: ScoredLabelの列, threshold: 閾値 ]
# 戻り値: [ values: 絞り込み後のtuple ]
# }
def _filtered(entries: tuple[ScoredLabel, ...], threshold: float) -> tuple[ScoredLabel, ...]:
    values = tuple(entry for entry in entries if entry.score >= threshold)
    if sum(len(entry.name) for entry in values) > MAX_LABEL_CHARS:
        raise ValueError("Tag result exceeds 16384 characters")
    return values


# {
# 責務: [ parse_tag_result: Tagger応答を内容・キャラクター・作品・評価・キャプションに正規化する ]
# 処理: [ 1: 閾値が0〜1か確認する, 2: 包装を取り除き分類を含むnodeを得る, 3: 分類キーごとに値を取り出す, 4: 分類がない場合のfallbackを適用する, 5: キャプションを検証する, 6: 各分類をScoredLabel化して閾値で絞る, 7: 評価は最大スコアの1件を採用する, 8: backendを解決して結果を返す ]
# 引数: [ payload: Tagger応答, threshold: 内容タグの閾値, character_threshold: キャラクタータグの閾値, backend_id: backend id, url: Tagger URL（省略可）, model: モデル名（省略可） ]
# 戻り値: [ result: NormalizedTagResult（不正な応答はValueError） ]
# }
def parse_tag_result(
    payload: Any, threshold: float, character_threshold: float,
    backend_id: str = "auto_http", url: str = "", model: str = "",
) -> NormalizedTagResult:
    if not all(0 <= value <= 1 for value in (threshold, character_threshold)):
        raise ValueError("Tag thresholds must be between 0 and 1")
    node = _unwrap(payload)
    category = _category_node(node)
    if isinstance(category, dict):
        general = _pick(category, ("general", "general_tags"))
        if general is None:
            fallback = _pick(node, ("tag", "tags"))
            if isinstance(fallback, dict) and {
                "general", "general_tags", "character", "character_tags",
                "copyright", "copyright_tags", "rating", "ratings",
            }.intersection(fallback):
                general = _pick(fallback, ("general", "general_tags"))
            else:
                general = fallback
        characters = _pick(category, ("character", "characters", "character_tags"))
        copyrights = _pick(category, ("copyright", "copyrights", "copyright_tags"))
        ratings = _pick(category, ("rating", "ratings"))
        caption = _pick(node, ("caption",))
    else:
        general, characters, copyrights, ratings, caption = category, None, None, None, ""

    if general is None and isinstance(node, dict) and node and all(
        isinstance(value, (int, float)) and not isinstance(value, bool) for value in node.values()
    ):
        general = node
    if isinstance(caption, str):
        if len(caption) > MAX_CAPTION:
            raise ValueError("Caption exceeds 8192 characters")
        caption = caption.strip()
        if general is None and "," in caption:
            general = caption
    elif caption is None:
        caption = ""
    else:
        raise ValueError("Caption must be a string")
    if isinstance(node, dict) and node and not any((general, characters, copyrights, ratings, caption)):
        raise ValueError("Unsupported tag response")

    general_all, character_all = _entries(general), _entries(characters)
    copyright_all, rating_all = _entries(copyrights), _entries(ratings)
    resolved_backend = resolve_backend(backend_id, url).id if url else backend_id
    return NormalizedTagResult(
        content_tags=tuple(item.name for item in _filtered(general_all, threshold)),
        character_tags=tuple(item.name for item in _filtered(character_all, character_threshold)),
        copyright_tags=tuple(item.name for item in _filtered(copyright_all, threshold)),
        rating=max(rating_all, key=lambda item: item.score).name if rating_all else "",
        caption=caption, content_scores=general_all, character_scores=character_all,
        rating_scores=rating_all, backend=resolved_backend, model=model,
    )


# {
# 責務: [ parse_tags: 既存Inspector呼出し向けに内容タグだけを返す互換アダプタ ]
# 処理: [ 1: thresholdを両方の閾値としてparse_tag_resultを呼ぶ, 2: 内容タグを返す ]
# 引数: [ payload: Tagger応答, threshold: 閾値 ]
# 戻り値: [ tags: 内容タグのtuple ]
# }
def parse_tags(payload: Any, threshold: float) -> tuple[str, ...]:
    """Legacy flat-tag adapter retained for existing Inspector callers."""
    return parse_tag_result(payload, threshold, threshold).content_tags
