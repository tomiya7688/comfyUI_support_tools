"""実写画像の服の判定結果（ラベルごとの確率）を、服装タグ行へ変える。Tkinter非依存で、判定モデルは引数で渡す。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

# 判定モデルへ渡す服のラベルと、服装タグへの対応。
# 分類表で服（outfit）と分類される語へ寄せる（sneakers → shoes など）。分類表にない語を直接は使わない。
GARMENT_LABEL_TAGS: Mapping[str, str] = {
    "t-shirt": "t-shirt",
    "shirt": "shirt",
    "blouse": "blouse",
    "sweater": "sweater",
    "cardigan": "sweater",
    "hoodie": "hoodie",
    "jacket": "jacket",
    "blazer": "jacket",
    "coat": "coat",
    "dress": "dress",
    "skirt": "skirt",
    "pants": "pants",
    "jeans": "pants",
    "shorts": "shorts",
    "boots": "boots",
    "shoes": "shoes",
    "sneakers": "shoes",
    "heels": "shoes",
    "sandals": "shoes",
}

# 色のラベル。服装の修飾語（outfit_wildcard.COLOR_WORDS）と同じ語を使う。
COLOR_LABELS: tuple[str, ...] = (
    "white",
    "black",
    "red",
    "blue",
    "green",
    "yellow",
    "pink",
    "purple",
    "brown",
    "gray",
    "navy",
    "beige",
    "orange",
)


# {
#   責務: [select_tags: ラベルごとの確率から、閾値以上のタグを確率の高い順に選ぶ]
#   処理: [1: 閾値以上のラベルを選ぶ, 2: ラベルをタグへ写像し、同じタグは最も高い確率を使う, 3: 確率の高い順に並べて重複を除く]
#   引数: [probs: ラベルから確率への対応, label_tags: ラベルからタグへの対応, threshold: 採用する最低確率]
#   戻り値: [list[str]: 採用したタグ（確率の高い順、重複なし）]
# }
def select_tags(
    probs: Mapping[str, float],
    label_tags: Mapping[str, str],
    threshold: float,
) -> list[str]:
    best: dict[str, float] = {}
    for label, probability in probs.items():
        tag = label_tags.get(label)
        if tag is None or probability < threshold:
            continue
        best[tag] = max(best.get(tag, 0.0), probability)
    return [tag for tag, _ in sorted(best.items(), key=lambda item: (-item[1], item[0]))]


# {
#   責務: [photo_tag_line: 1枚の実写画像の判定結果を、タグ行（色・服の種類）へまとめる]
#   処理: [1: 服のラベルを服装タグにする, 2: 色のラベルを閾値で選ぶ, 3: 色を先、服を後にして1行にする]
#   引数: [garment_probs: 服のラベルの確率, color_probs: 色のラベルの確率, threshold: 採用する最低確率]
#   戻り値: [str: カンマ区切りのタグ行。服が無ければ空文字]
#   補足: [色の確率は服の確率と別に、色の語だけで比べる。服が無い行は後段で捨てられる]
# }
def photo_tag_line(
    garment_probs: Mapping[str, float],
    color_probs: Mapping[str, float],
    threshold: float,
) -> str:
    garments = select_tags(garment_probs, GARMENT_LABEL_TAGS, threshold)
    if not garments:
        return ""
    colors = select_tags(color_probs, {color: color for color in COLOR_LABELS}, threshold)
    return ", ".join([*colors, *garments])


# {
#   責務: [make_photo_tag_image: 画像から判定結果を得る関数を、タグ付け関数（画像→タグ行）へ変える]
#   処理: [1: 画像パスを判定関数へ渡す, 2: 返った服と色の確率からタグ行を作る]
#   引数: [score_image: 画像パスから（服の確率, 色の確率）を返す関数, threshold: 採用する最低確率]
#   戻り値: [Callable[[Path], str]: outfit_video_pipeline の tag_image に渡せる関数]
#   補足: [判定モデルは引数で渡すため、テストでは偽物に置き換えられる]
# }
def make_photo_tag_image(
    score_image: Callable[[Path], tuple[Mapping[str, float], Mapping[str, float]]],
    threshold: float = 0.3,
) -> Callable[[Path], str]:
    # {
    #   責務: [tag_image: 1枚の画像から判定し、タグ行を返す]
    #   処理: [1: 判定関数で服と色の確率を求める, 2: 確率からタグ行を作る]
    #   引数: [path: 画像のパス]
    #   戻り値: [str: タグ行。服が無ければ空文字]
    # }
    def tag_image(path: Path) -> str:
        garment_probs, color_probs = score_image(path)
        return photo_tag_line(garment_probs, color_probs, threshold)

    return tag_image
