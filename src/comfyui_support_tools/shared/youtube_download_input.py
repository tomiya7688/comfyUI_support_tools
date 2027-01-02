from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

YOUTUBE_HOSTS = frozenset(
    {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
)
YOUTUBE_ID_PREFIXES = ("shorts", "live", "embed")
COMMENT_PREFIX = "#"


# {
#   責務: [DirectUrlParseResult: 直接入力されたURLの解析結果を表す]
#   フィールド: [urls: 実行に使うURLの列, errors: 実行前に利用者へ示す入力エラーの列]
#   処理: [入力がそのまま実行可能かをokで判定できるようにする]
# }
@dataclass(frozen=True)
class DirectUrlParseResult:
    urls: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    # {
    #   責務: [ok: 実行できる入力かどうかを返す]
    #   処理: [エラーが無く、URLが1件以上あるかを判定する]
    #   引数: [self: 解析結果]
    #   戻り値: [bool: 実行できるならtrue]
    # }
    @property
    def ok(self) -> bool:
        return not self.errors and bool(self.urls)


# {
#   責務: [split_direct_input: 直接入力欄のテキストを行単位のURL候補へ分ける]
#   処理: [1: 行ごとに前後の空白を除く, 2: 空行と#始まりのコメント行を捨てる]
#   引数: [text: 入力欄のテキスト]
#   戻り値: [list[tuple[int, str]]: 行番号と候補文字列の列]
#   補足: [URLリストファイル方式と同じく、空行とコメント行は無視する]
# }
def split_direct_input(text: str) -> list[tuple[int, str]]:
    candidates: list[tuple[int, str]] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith(COMMENT_PREFIX):
            continue
        candidates.append((line_no, line))
    return candidates


# {
#   責務: [validate_youtube_url: 1件のURLが対応するYouTube動画URLか検証する]
#   処理: [1: スキームとホストを確認する, 2: 短縮URLは動画IDの有無を確認する, 3: 通常動画はvパラメータを確認する, 4: Shorts・ライブ・埋め込みは動画IDの有無を確認する]
#   引数: [url: 検証するURL文字列]
#   戻り値: [str | None: 問題があれば理由、無ければNone]
#   補足: [外部実行ファイルの対応範囲に合わせ、通常動画・短縮URL・Shorts・ライブ・埋め込みだけを許可する]
# }
def validate_youtube_url(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return "http(s)のURLを指定してください"
    host = (parsed.hostname or "").lower()
    if host not in YOUTUBE_HOSTS:
        return "YouTubeのURLではありません"
    segments = [segment for segment in parsed.path.split("/") if segment]
    if host == "youtu.be":
        return None if segments else "動画IDがありません"
    if segments and segments[0] == "watch":
        video_ids = parse_qs(parsed.query).get("v", [])
        if not video_ids or not video_ids[0].strip():
            return "動画ID（v）がありません"
        return None
    if segments and segments[0] in YOUTUBE_ID_PREFIXES:
        return None if len(segments) >= 2 else "動画IDがありません"
    return "対応していないYouTubeのURLです"


# {
#   責務: [parse_direct_urls: 直接入力のテキストをURL列とエラー列へ変換する]
#   処理: [1: 候補行を取り出す, 2: 候補を検証して問題を行番号付きで集める, 3: URL列とエラー列を返す]
#   引数: [text: 入力欄のテキスト]
#   戻り値: [DirectUrlParseResult: 実行に使うURL列と入力エラー列]
# }
def parse_direct_urls(text: str) -> DirectUrlParseResult:
    urls: list[str] = []
    errors: list[str] = []
    for line_no, candidate in split_direct_input(text):
        reason = validate_youtube_url(candidate)
        if reason is None:
            urls.append(candidate)
        else:
            errors.append(f"{line_no}行目: {reason}: {candidate}")
    return DirectUrlParseResult(urls=tuple(urls), errors=tuple(errors))
