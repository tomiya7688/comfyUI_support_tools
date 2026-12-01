"""2つの判定器（WDの全体タグと、領域ごとの服の判定）が一致する服だけを残す。Tkinter非依存。

服の判定は誤検出（無い服を出す）が一番害になる。そこで、領域判定の服は、
WDが同じフレームで同じ服を見ている時だけ採用する。色などの修飾語は、
残った服と同じ行にある時だけ残す。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from scripts.backend.outfit_photo_classifier import GARMENT_LABEL_TAGS

# 服として扱う語（判定モデルのラベルの行き先）。修飾語（色・柄・素材）はここに含まない。
GARMENT_WORDS: frozenset[str] = frozenset(GARMENT_LABEL_TAGS.values())


# {
#   責務: [canonical_garment: WDの服の語を、判定結果と比べるための服の語へ寄せる]
#   処理: [1: 小文字にして前後の空白を除く, 2: アンダースコアを空白にする, 3: 分類表の対応（jeans→pants など）があれば寄せる]
#   引数: [word: WDのタグまたは判定結果の語]
#   戻り値: [str: 比較に使う服の語]
# }
def canonical_garment(word: str) -> str:
    normalized = word.strip().lower().replace("_", " ")
    return GARMENT_LABEL_TAGS.get(normalized, normalized)


# {
#   責務: [agreed_garments: WDの全体タグに現れる服の語を、比較しやすい形の集合にする]
#   処理: [1: 各タグを canonical_garment で寄せる, 2: 服の語だけを集める]
#   引数: [wd_tags: WDが判定したタグの列]
#   戻り値: [frozenset[str]: WDが見ている服の語]
# }
def agreed_garments(wd_tags: Iterable[str]) -> frozenset[str]:
    return frozenset(
        canonical
        for canonical in (canonical_garment(tag) for tag in wd_tags)
        if canonical in GARMENT_WORDS
    )


# {
#   責務: [agree_outfit_line: 領域判定の服装タグ行から、WDも同じ服を見ているものだけを残す]
#   処理: [1: 語を順に見る, 2: 服の語はWDの服の集合に含まれる時だけ残す, 3: 修飾語は、残った服が1つ以上ある時だけ残す, 4: 残った語を元の順で1行にする]
#   引数: [outfit_line: 領域判定のカンマ区切りタグ行（空可）, wd_tags: WDが判定したフレームの全タグ]
#   戻り値: [str: 一致した服と、その修飾語だけのタグ行（一致する服が無ければ空文字）]
#   補足: [服の語が1つも一致しない時は、修飾語も捨てる（色だけの誤検出を出さないため）]
# }
def agree_outfit_line(outfit_line: str, wd_tags: Sequence[str]) -> str:
    words = [word.strip() for word in outfit_line.split(",") if word.strip()]
    garments = agreed_garments(wd_tags)
    kept_garments = [word for word in words if canonical_garment(word) in garments]
    if not kept_garments:
        return ""
    return ", ".join(
        word
        for word in words
        if canonical_garment(word) in garments or canonical_garment(word) not in GARMENT_WORDS
    )
