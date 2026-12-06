"""フレームごとの人物の識別タグ（WDなど）と服装のタグ行を1行にまとめる。Tkinter非依存。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from scripts.backend.outfit_agreement import agree_outfit_line
from src.comfyui_support_tools.applications.character_registry.api import classify_caption_tag


# {
#   責務: [identity_tags: タグのうち人物の識別（髪色・目色など）に分類されるものだけを残す]
#   処理: [1: アンダースコアを空白に直す, 2: 識別に分類されるものだけを元の順で残す, 3: 重複を除く]
#   引数: [tags: 判定されたタグの列]
#   戻り値: [list[str]: 識別タグ（元の表記のまま、重複なし）]
#   補足: [WDのタグは「long_hair」の形なので、分類表に合わせて空白に直して判定する]
# }
def identity_tags(tags: Sequence[str]) -> list[str]:
    kept: list[str] = []
    for tag in tags:
        if classify_caption_tag(tag.replace("_", " ")) == "identity" and tag not in kept:
            kept.append(tag)
    return kept


# {
#   責務: [join_frame_line: 識別タグと服装のタグ行を、1フレーム分のタグ行にまとめる]
#   処理: [1: 識別タグを先に、2: 服装のタグ行を後に並べる, 3: 空の部分は飛ばす]
#   引数: [identity: 識別タグの列, outfit_line: 服装のタグ行（カンマ区切り、空可）]
#   戻り値: [str: カンマ区切りのタグ行]
# }
def join_frame_line(identity: Sequence[str], outfit_line: str) -> str:
    parts = [tag.replace("_", " ") for tag in identity]
    parts.extend(part.strip() for part in outfit_line.split(",") if part.strip())
    return ", ".join(parts)


# {
#   責務: [make_frame_tag_image: 画像から識別タグと服装のタグ行を得て、1フレーム分のタグ行を作る関数を返す]
#   処理: [1: 画像の識別タグを求める, 2: 服装のタグ行を求める, 3: 2つを1行にまとめる]
#   引数: [identity_of: 画像パスから判定されたタグの列を返す関数, outfit_of: 画像パスから服装のタグ行を返す関数]
#   戻り値: [Callable[[Path], str]: outfit_video_pipeline の tag_image に渡せる関数]
#   補足: [判定の関数は引数で渡すため、テストでは偽物に置き換えられる。識別タグが無いフレームは組み立てに使われない]
# }
def make_frame_tag_image(
    identity_of: Callable[[Path], Sequence[str]],
    outfit_of: Callable[[Path], str],
) -> Callable[[Path], str]:
    # {
    #   責務: [tag_image: 1枚の画像について、識別タグと服装のタグ行を1行にまとめる]
    #   処理: [1: 全体のタグを求める, 2: 全体のタグから識別タグだけを残す, 3: 服装のタグ行をWDの全体タグと照合して一致した服だけ残す, 4: 1行にまとめる]
    #   引数: [path: 画像のパス]
    #   戻り値: [str: 1フレーム分のタグ行]
    #   補足: [服は2つの判定器が一致した時だけ残す。精度を優先し、取りこぼしは人物ごとの最低回数で補う]
    # }
    def tag_image(path: Path) -> str:
        all_tags = list(identity_of(path))
        agreed = agree_outfit_line(outfit_of(path), all_tags)
        return join_frame_line(identity_tags(all_tags), agreed)

    return tag_image
