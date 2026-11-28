from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import PurePath

# 画像として扱う拡張子（小文字）
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"})
# 動画として扱う拡張子（小文字）
VIDEO_EXTENSIONS = frozenset({".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"})


# {
#   責務: [split_tags: カンマ区切りの文字列をタグのlistへ変換する]
#   処理: [1: カンマで分割, 2: 前後の空白を除く, 3: 空の要素を捨てる]
#   引数: [text: カンマ区切りのタグ文字列]
#   戻り値: [list[str]: 空でないタグのlist]
# }
def split_tags(text: str) -> list[str]:
    return [tag.strip() for tag in text.split(",") if tag.strip()]


# {
#   責務: [build_excluded_tags: 除外タグ文字列から照合用の除外集合を作る]
#   処理: [1: 入力タグを集合にする, 2: 空白をアンダースコアに置換した形も加える]
#   引数: [exclude_text: カンマ区切りの除外タグ文字列]
#   戻り値: [set[str]: 除外判定に使うタグ集合]
# }
def build_excluded_tags(exclude_text: str) -> set[str]:
    raw = split_tags(exclude_text)
    excluded = set(raw)
    excluded.update(tag.replace(" ", "_") for tag in raw)
    return excluded


# {
#   責務: [parse_tag_scores: Tagger APIの応答からタグと信頼度の対応を取り出す]
#   処理: [1: dict・list・文字列の形を順に判定, 2: 取り出せた最初の結果を返す, 3: 取り出せなければ空dictを返す]
#   引数: [result: API応答のJSON値]
#   戻り値: [dict[str, float]: タグ名と信頼度の対応。取り出せない場合は空dict]
# }
def parse_tag_scores(result: object) -> dict[str, float]:
    # {
    #   責務: [from_value: 1つの応答値からタグと信頼度の対応を取り出す]
    #   処理: [dictなら直接読み、listなら先頭の要素を再帰的に読む]
    #   引数: [value: 応答の一部]
    #   戻り値: [dict[str, float]: 取り出せた対応。なければ空dict]
    # }
    def from_value(value: object) -> dict[str, float]:
        if isinstance(value, dict):
            direct = {
                str(tag).strip(): float(score)
                for tag, score in value.items()
                if isinstance(score, (int, float)) and str(tag).strip()
            }
            if direct:
                return direct
            for key in ("tag", "tags", "caption"):
                if key in value:
                    scores = from_value(value[key])
                    if scores:
                        return scores
        if isinstance(value, list):
            scores = {}
            for item in value:
                if isinstance(item, dict):
                    name = item.get("name", item.get("tag"))
                    score = item.get("confidence", item.get("score", 1.0))
                    if name is not None and isinstance(score, (int, float)):
                        scores[str(name).strip()] = float(score)
                elif str(item).strip():
                    scores[str(item).strip()] = 1.0
            if scores:
                return scores
        if isinstance(value, str):
            return {tag.strip(): 1.0 for tag in value.split(",") if tag.strip()}
        return {}

    return from_value(result)


# {
#   責務: [average_gif_scores: 複数フレームのタグ信頼度を平均する]
#   処理: [1: タグごとに合計, 2: フレーム数で割る]
#   引数: [frame_scores: フレームごとのタグ信頼度dictのlist]
#   戻り値: [dict[str, float]: 平均したタグ信頼度。入力が空なら空dict]
# }
def average_gif_scores(frame_scores: Iterable[Mapping[str, float]]) -> dict[str, float]:
    frames = list(frame_scores)
    if not frames:
        return {}
    totals: dict[str, float] = {}
    for scores in frames:
        for tag, score in scores.items():
            totals[tag] = totals.get(tag, 0.0) + float(score)
    return {tag: score / len(frames) for tag, score in totals.items()}


# {
#   責務: [filter_tags: 閾値以上かつ除外されていないタグを残す]
#   処理: [1: 閾値以上のタグを選ぶ, 2: 除外集合に元の名前もアンダースコア形も含まれないものだけ残す, 3: 元の順序を保つ]
#   引数: [scores: タグと信頼度の対応, threshold: タグ閾値, excluded: 除外タグ集合]
#   戻り値: [list[str]: 採用するタグのlist]
# }
def filter_tags(scores: Mapping[str, float], threshold: float, excluded: set[str]) -> list[str]:
    tags = [tag for tag, score in scores.items() if score >= threshold]
    return [tag for tag in tags if tag not in excluded and tag.replace(" ", "_") not in excluded]


# {
#   責務: [is_taggable_suffix: 拡張子が処理対象かを判定する]
#   処理: [1: 画像拡張子なら対象, 2: 動画拡張子は動画タグ付けが有効な時だけ対象]
#   引数: [suffix: ファイルの拡張子, tag_videos: 動画もタグ付けするか]
#   戻り値: [bool: 処理対象ならTrue]
# }
def is_taggable_suffix(suffix: str, tag_videos: bool) -> bool:
    lowered = suffix.lower()
    return lowered in IMAGE_EXTENSIONS or (tag_videos and lowered in VIDEO_EXTENSIONS)


# {
#   責務: [is_video_path: パスが動画ファイルかを判定する]
#   処理: [1: 拡張子を小文字にする, 2: 動画拡張子集合に含まれるか調べる]
#   引数: [path: 判定するパス]
#   戻り値: [bool: 動画ならTrue]
# }
def is_video_path(path: PurePath) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS
