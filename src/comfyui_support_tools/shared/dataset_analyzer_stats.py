"""LoRA学習データセットの画像メタ情報から分布集計を作る純粋ロジック。

ファイルI/Oを行わず、呼び出し側が用意した画像メタ情報の列だけを入力にする。
入力は逐次走査し、保持するのは解像度・アスペクト比ごとの件数だけにするため、
10000枚級のデータセットでもメモリ使用量は画像枚数に比例しない。
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from math import gcd


# {
#   責務: [DatasetImageMeta: 1枚の画像について解析に必要なメタ情報を保持する]
#   フィールド: [
#     width: 画像の横幅（px）
#     height: 画像の縦幅（px）
#   ]
#   補足: [ファイルの読み込みや破損判定は行わず、呼び出し側が取得した値を受け取る]
# }
@dataclass(frozen=True)
class DatasetImageMeta:
    width: int
    height: int


# {
#   責務: [DatasetMetaSummary: 分布集計の結果を後続Resolverが読める形で保持する]
#   フィールド: [
#     image_count: 集計対象の画像枚数
#     resolution_distribution: "幅x高さ" ごとの枚数（枚数の多い順）
#     aspect_ratio_distribution: 約分したアスペクト比 "幅:高さ" ごとの枚数（枚数の多い順）
#   ]
# }
@dataclass(frozen=True)
class DatasetMetaSummary:
    image_count: int
    resolution_distribution: dict[str, int] = field(default_factory=dict)
    aspect_ratio_distribution: dict[str, int] = field(default_factory=dict)

    # {
    #   責務: [to_dict: 集計結果をJSON化可能な辞書へ変換する]
    #   処理: [
    #     1: 各フィールドをキー名を変えずに辞書へ詰める
    #   ]
    #   引数: []
    #   戻り値: [
    #     dict[str, object]: image_count と各分布を含む辞書
    #   ]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "image_count": self.image_count,
            "resolution_distribution": dict(self.resolution_distribution),
            "aspect_ratio_distribution": dict(self.aspect_ratio_distribution),
        }


# {
#   責務: [_validate_dimension: 寸法が正の整数であることを確認する]
#   処理: [
#     1: 型が int でなく bool でもないことを確認する
#     2: 1以上であることを確認する
#   ]
#   引数: [
#     name: エラーメッセージに出す寸法名（width または height）
#     value: 検査する寸法の値
#   ]
#   戻り値: []
#   エラー: [
#     ValueError: 寸法が正の整数でない場合
#   ]
# }
def _validate_dimension(name: str, value: object) -> None:
    # bool は int の派生型なので別に除外する
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} は1以上の整数である必要があります: {value!r}")


# {
#   責務: [_aspect_ratio_key: 幅と高さから約分済みのアスペクト比ラベルを作る]
#   処理: [
#     1: 幅と高さの最大公約数で割る
#     2: "幅:高さ" の形式の文字列にする
#   ]
#   引数: [
#     width: 画像の横幅（px）
#     height: 画像の縦幅（px）
#   ]
#   戻り値: [
#     str: 約分済みアスペクト比の "幅:高さ" 文字列
#   ]
# }
def _aspect_ratio_key(width: int, height: int) -> str:
    divisor = gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


# {
#   責務: [summarize_dataset_meta: 画像メタ情報の列から枚数・解像度・アスペクト比の分布を集計する]
#   処理: [
#     1: 入力を1枚ずつ走査し、寸法を検証する
#     2: 解像度ラベルとアスペクト比ラベルの件数をそれぞれ数える
#     3: 件数の多い順（同数はラベル順）に並べて DatasetMetaSummary を作る
#   ]
#   引数: [
#     metas: 画像メタ情報の反復可能オブジェクト（ジェネレータも可）
#   ]
#   戻り値: [
#     DatasetMetaSummary: 枚数と分布の集計結果
#   ]
#   副作用: [入力を消費するが、外部状態は変更しない]
#   エラー: [
#     ValueError: 寸法が1以上の整数でない画像が含まれる場合
#   ]
#   補足: [保持するのは分布の Counter だけで、画像枚数に比例するメモリを使わない]
# }
def summarize_dataset_meta(metas: Iterable[DatasetImageMeta]) -> DatasetMetaSummary:
    image_count = 0
    resolution_counter: Counter[str] = Counter()
    aspect_counter: Counter[str] = Counter()
    for meta in metas:
        _validate_dimension("width", meta.width)
        _validate_dimension("height", meta.height)
        image_count += 1
        resolution_counter[f"{meta.width}x{meta.height}"] += 1
        aspect_counter[_aspect_ratio_key(meta.width, meta.height)] += 1
    return DatasetMetaSummary(
        image_count=image_count,
        resolution_distribution=_sorted_distribution(resolution_counter),
        aspect_ratio_distribution=_sorted_distribution(aspect_counter),
    )


# {
#   責務: [_sorted_distribution: 件数のCounterを件数の多い順に並べた辞書へ変換する]
#   処理: [
#     1: 件数の降順、同数はラベルの昇順で並べる
#     2: 順序を保った辞書にする
#   ]
#   引数: [
#     counter: ラベルごとの件数
#   ]
#   戻り値: [
#     dict[str, int]: 並べ替え済みの分布
#   ]
# }
def _sorted_distribution(counter: Counter[str]) -> dict[str, int]:
    ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return dict(ordered)
