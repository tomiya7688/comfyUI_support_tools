"""学習データセットの枚数・重複・多様性・キャプション品質を解析する純粋関数を提供するモジュール。"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

# 知覚ハッシュ（64bit）を分割するバンドの数と幅。近似重複の候補探索に使う
_BAND_COUNT = 4
_BAND_BITS = 16
_BAND_MASK = (1 << _BAND_BITS) - 1
_SIGNATURE_LIMIT = 1 << (_BAND_COUNT * _BAND_BITS)
# ハミング距離がこの値以下なら近似重複とみなす（4バンドに3ビットまでの差分なら、必ず1バンドは一致する）
NEAR_DUPLICATE_HAMMING = 3
# 構図の種類数がこの値に達すると多様性は十分とみなす
COMPOSITION_TARGET_COUNT = 8
# タグ数がこの値に達すると1枚あたりのキャプションは十分な情報量とみなす
CAPTION_TAG_TARGET = 5


# {
#   責務: [
#     ImageFact: 1枚の画像について事前に収集された事実を保持する
#   ]
#   処理: [
#     1: __post_init__で寸法・署名・タグの型と範囲を検査する
#   ]
#   フィールド: [
#     width: 幅（px、1以上）, height: 高さ（px、1以上）,
#     signature: 知覚ハッシュ（0以上2^64未満の整数、無い場合はNone）,
#     caption_tags: キャプションのタグ列（無い場合は空のタプル）,
#     class_key: 分類キー（無い場合はNone）, background_key: 背景の分類キー（無い場合はNone）,
#     composition_key: 構図の分類キー（無い場合はNone）
#   ]
# }
@dataclass(frozen=True)
class ImageFact:
    width: int
    height: int
    signature: int | None = None
    caption_tags: tuple[str, ...] = ()
    class_key: str | None = None
    background_key: str | None = None
    composition_key: str | None = None

    # {
    #   責務: [ __post_init__: 生成直後に値の型と範囲を検査し、タグ列をタプルに揃える ]
    #   処理: [
    #     1: 幅と高さが1以上の整数であることを確認する, 2: 署名が64bit範囲の整数であることを確認する,
    #     3: caption_tagsを文字列のタプルに変換する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    #   副作用: [ caption_tags を属性へ再代入する（凍結前の正規化のみ） ]
    #   エラー: [ TypeError: 型が不正な場合, ValueError: 範囲外の場合 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} は int で指定してください")
            if value < 1:
                raise ValueError(f"{name} は 1 以上で指定してください")
        if self.signature is not None:
            if isinstance(self.signature, bool) or not isinstance(self.signature, int):
                raise TypeError("signature は int で指定してください")
            if not 0 <= self.signature < _SIGNATURE_LIMIT:
                raise ValueError("signature は 64bit の範囲で指定してください")
        if not all(isinstance(tag, str) for tag in self.caption_tags):
            raise TypeError("caption_tags は文字列の列で指定してください")
        object.__setattr__(self, "caption_tags", tuple(self.caption_tags))


# {
#   責務: [
#     DatasetAnalysis: データセット解析の結果を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     image_count: 枚数, resolution_counts: 最短辺による解像度帯ごとの枚数の組,
#     median_min_side: 最短辺の中央値（px）, duplicate_ratio: 重複画像の割合（0から1）,
#     composition_factor: 構図の種類数による多様性係数（0から1、情報が無い場合は1）,
#     diversity_score: 多様性スコア（0から1）, caption_coverage: キャプションのある割合（0から1）,
#     caption_quality: キャプション品質（0から1）, class_imbalance: 最大クラスの占有率（クラスが1種以下なら0）,
#     background_bias: 最大背景の占有率（0から1）, effective_sample_count: 効果的サンプル数
#   ]
# }
@dataclass(frozen=True)
class DatasetAnalysis:
    image_count: int
    resolution_counts: tuple[tuple[str, int], ...]
    median_min_side: int
    duplicate_ratio: float
    composition_factor: float
    diversity_score: float
    caption_coverage: float
    caption_quality: float
    class_imbalance: float
    background_bias: float
    effective_sample_count: float


# {
#   責務: [
#     _hamming: 2つの64bit整数のハミング距離を求める
#   ]
#   処理: [ 1: XORの結果のビット数を数える ]
#   引数: [ a: 整数, b: 整数 ]
#   戻り値: [ int: 異なるビットの数 ]
#   副作用: [ なし ]
# }
def _hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


# {
#   責務: [
#     _count_near_duplicates: 先に出現した画像と近似重複する画像の数を数える
#   ]
#   処理: [
#     1: 署名を16bitずつ4バンドに分け、同じ値を持つ既出の署名を候補とする,
#     2: 候補とのハミング距離が閾値以下なら重複として数え、登録しない,
#     3: 重複でない署名だけを各バンドの索引へ登録する
#   ]
#   引数: [ signatures: 知覚ハッシュの列（None を除いたもの） ]
#   戻り値: [ int: 既出の画像と重複とみなされた画像の数 ]
#   副作用: [ なし ]
#   補足: [ 最悪ケース（多数の署名が同じバンド値を持つ）では候補数が増える。第1段階では許容する ]
# }
def _count_near_duplicates(signatures: Sequence[int]) -> int:
    buckets: list[dict[int, list[int]]] = [{} for _ in range(_BAND_COUNT)]
    duplicates = 0
    for signature in signatures:
        values = [(signature >> (band * _BAND_BITS)) & _BAND_MASK for band in range(_BAND_COUNT)]
        candidates: set[int] = set()
        for band, value in enumerate(values):
            candidates.update(buckets[band].get(value, ()))
        if any(_hamming(signature, kept) <= NEAR_DUPLICATE_HAMMING for kept in candidates):
            duplicates += 1
            continue
        for band, value in enumerate(values):
            buckets[band].setdefault(value, []).append(signature)
    return duplicates


# {
#   責務: [
#     _top_share: 値の列のうち最も多い値の占有率を求める（None を除く）
#   ]
#   処理: [
#     1: None を除いて件数を数える, 2: 最頻値の件数を全体の枚数で割る
#   ]
#   引数: [ values: 分類キーの列, total: 全体の枚数（1以上） ]
#   戻り値: [ float: 0から1の占有率（値が無ければ0） ]
#   副作用: [ なし ]
# }
def _top_share(values: Sequence[str | None], total: int) -> float:
    counts = Counter(value for value in values if value is not None)
    if not counts:
        return 0.0
    return max(counts.values()) / total


# {
#   責務: [
#     _resolution_counts: 最短辺による解像度帯ごとの枚数を求める
#   ]
#   処理: [ 1: 最短辺を512未満・512から1023・1024以上の帯に振り分ける, 2: 帯の順に件数を並べる ]
#   引数: [ min_sides: 各画像の最短辺（px）の列 ]
#   戻り値: [ tuple[tuple[str, int], ...]: 帯の名前と件数の組 ]
#   副作用: [ なし ]
# }
def _resolution_counts(min_sides: Sequence[int]) -> tuple[tuple[str, int], ...]:
    small = sum(1 for side in min_sides if side < 512)
    large = sum(1 for side in min_sides if side >= 1024)
    medium = len(min_sides) - small - large
    return (("small_lt512", small), ("medium_512_1023", medium), ("large_ge1024", large))


# {
#   責務: [
#     analyze_dataset: 画像の事実情報から枚数・重複・多様性・キャプション品質と効果的サンプル数を解析する
#   ]
#   処理: [
#     1: 1枚以上あることを確認する, 2: 解像度の分布と最短辺の中央値を集計する,
#     3: 近似重複の数から重複率を求める, 4: 構図・背景・クラスの占有率とキャプション品質を求める,
#     5: 枚数・多様性・重複・品質の積から効果的サンプル数を求める
#   ]
#   引数: [ facts: ImageFact の列（1件以上） ]
#   戻り値: [ DatasetAnalysis: 解析結果 ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 画像が0枚の場合, TypeError: ImageFact 以外が含まれる場合 ]
#   補足: [ 同じ入力には常に同じ結果を返す。構図キーが無い場合は多様性を中立（1）として扱う ]
# }
def analyze_dataset(facts: Sequence[ImageFact]) -> DatasetAnalysis:
    items = list(facts)
    total = len(items)
    if total == 0:
        raise ValueError("画像が1枚もありません")
    if not all(isinstance(item, ImageFact) for item in items):
        raise TypeError("facts には ImageFact のみを指定してください")

    min_sides = [min(item.width, item.height) for item in items]
    median_min_side = int(statistics.median(min_sides))

    signatures = [item.signature for item in items if item.signature is not None]
    duplicate_ratio = _count_near_duplicates(signatures) / total

    composition_keys = {item.composition_key for item in items if item.composition_key}
    if composition_keys:
        composition_factor = min(1.0, len(composition_keys) / min(total, COMPOSITION_TARGET_COUNT))
    else:
        composition_factor = 1.0
    diversity_score = composition_factor * (1.0 - duplicate_ratio)

    captioned = [len(item.caption_tags) for item in items if item.caption_tags]
    caption_coverage = len(captioned) / total
    if captioned:
        average_tags = sum(captioned) / len(captioned)
        caption_quality = caption_coverage * min(1.0, average_tags / CAPTION_TAG_TARGET)
    else:
        caption_quality = 0.0

    class_counts = Counter(item.class_key for item in items if item.class_key is not None)
    class_imbalance = (
        _top_share([item.class_key for item in items], total) if len(class_counts) > 1 else 0.0
    )
    background_bias = _top_share([item.background_key for item in items], total)

    # 品質係数は 0.75 から 1.0 の範囲にする（キャプションが無いことは効果的サンプル数を半減させず、リスクとして別に示す）
    quality_factor = 0.75 + 0.25 * caption_quality
    effective_sample_count = total * composition_factor * (1.0 - duplicate_ratio) * quality_factor

    return DatasetAnalysis(
        image_count=total,
        resolution_counts=_resolution_counts(min_sides),
        median_min_side=median_min_side,
        duplicate_ratio=duplicate_ratio,
        composition_factor=composition_factor,
        diversity_score=diversity_score,
        caption_coverage=caption_coverage,
        caption_quality=caption_quality,
        class_imbalance=class_imbalance,
        background_bias=background_bias,
        effective_sample_count=effective_sample_count,
    )
