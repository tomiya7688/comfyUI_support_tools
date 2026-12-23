"""少数画像向け擬似データセット拡張の計画と組み立て（Issue #279 段階1）。

画像生成・品質評価・学習・GPU・通信を行わない純粋ロジック。
元画像の件数、ON/OFF、枚数上限、比率制御から擬似サンプルの計画を決め、
元画像と擬似サンプルを出自（origin）付きの決定的な順序で並べる。
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

# 出自。元画像と擬似サンプルを区別して追跡するための値。
ORIGIN_ORIGINAL = "original"
ORIGIN_SYNTHETIC = "synthetic"

# 段階1の対象は1〜5枚の少数画像。
MIN_ORIGINAL_SAMPLES = 1
MAX_ORIGINAL_SAMPLES = 5

# 入力の許容範囲。上限値は段階1の暴走防止のための安全側の値。
MIN_PER_ORIGINAL = 1
MAX_PER_ORIGINAL = 16
MAX_TOTAL_SYNTHETIC = 200
MIN_ORIGINAL_PERCENT = 1
MAX_ORIGINAL_PERCENT = 100

# 変動軸。Issueの評価項目（composition / pose / background の多様性）に対応する。
VARIATION_AXES = ("composition", "pose", "background")


# {
#   責務: [_require_int: 整数の型と範囲を検証する]
#   処理: [
#     1: boolを除く整数型か検証する
#     2: 指定範囲内か検証する
#   ]
#   引数: [
#     name: エラーメッセージに使う項目名
#     value: 検証する値
#     low: 許容する最小値（含む）
#     high: 許容する最大値（含む）
#   ]
#   戻り値: []
#   エラー: [ValueError: 型が不正、または範囲外の場合]
# }
def _require_int(name: str, value: object, low: int, high: int) -> None:
    # boolはintの派生型なので、型検証では明示的に除外する
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if not low <= value <= high:
        raise ValueError(f"{name} は {low} 以上 {high} 以下で指定してください")


# {
#   責務: [PseudoExpansionPolicy: 擬似データ拡張のON/OFF・上限・比率・変動軸を保持し検証する]
#   フィールド: [
#     enabled: 拡張を行うか（Falseなら擬似サンプルを計画しない）
#     max_per_original: 元画像1枚あたりの擬似サンプル上限
#     max_total_synthetic: 擬似サンプル全体の上限
#     min_original_percent: データセット全体に占める元画像の最低割合（%）
#     variation_axes: 変動軸の順序付きタプル
#   ]
#   処理: [
#     1: enabledがboolか検証する
#     2: 各上限と割合が許容範囲内の整数か検証する
#     3: variation_axesが空でなく既知の重複のない軸か検証する
#   ]
#   エラー: [ValueError: いずれかの入力が不正な場合]
# }
@dataclass(frozen=True)
class PseudoExpansionPolicy:
    enabled: bool = False
    max_per_original: int = 3
    max_total_synthetic: int = 12
    min_original_percent: int = 25
    variation_axes: tuple[str, ...] = VARIATION_AXES

    # {
    #   責務: [__post_init__: 生成直後に方針の値を検証する]
    #   処理: [
    #     1: enabledがboolか検証する
    #     2: max_per_original・max_total_synthetic・min_original_percentを範囲で検証する
    #     3: variation_axesが空でなく既知の軸のみか検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled は真偽値で指定してください")
        _require_int("max_per_original", self.max_per_original, MIN_PER_ORIGINAL, MAX_PER_ORIGINAL)
        _require_int("max_total_synthetic", self.max_total_synthetic, 0, MAX_TOTAL_SYNTHETIC)
        _require_int(
            "min_original_percent",
            self.min_original_percent,
            MIN_ORIGINAL_PERCENT,
            MAX_ORIGINAL_PERCENT,
        )
        if not isinstance(self.variation_axes, tuple) or not self.variation_axes:
            raise ValueError("variation_axes は1つ以上の軸のタプルで指定してください")
        if len(set(self.variation_axes)) != len(self.variation_axes):
            raise ValueError("variation_axes に重複した軸は指定できません")
        for axis in self.variation_axes:
            if axis not in VARIATION_AXES:
                raise ValueError(f"未知の変動軸です: {axis!r}")


# {
#   責務: [SyntheticCandidate: 計画された1件の擬似サンプルと出自情報を保持する]
#   フィールド: [
#     candidate_id: 擬似サンプルの一意なID
#     source_sample_id: 生成元の元画像ID
#     variation_axis: 変動させる軸
#     variation_round: 元画像ごとの連番（0始まり）
#     seed: 決定的に導いた生成用seed（32bit）
#   ]
# }
@dataclass(frozen=True)
class SyntheticCandidate:
    candidate_id: str
    source_sample_id: str
    variation_axis: str
    variation_round: int
    seed: int


# {
#   責務: [DatasetEntry: 組み立て後のデータセット1件と出自を保持する]
#   フィールド: [
#     entry_id: データセット内の一意なID
#     origin: 出自（original / synthetic）
#     source_sample_id: 元画像のID（元画像自身の場合は自分のID）
#     variation_axis: 変動軸（元画像は None）
#     variation_round: 連番（元画像は None）
#     seed: 擬似サンプルのseed（元画像は None）
#   ]
# }
@dataclass(frozen=True)
class DatasetEntry:
    entry_id: str
    origin: str
    source_sample_id: str
    variation_axis: str | None
    variation_round: int | None
    seed: int | None


# {
#   責務: [_validate_original_sample_ids: 元画像IDの件数・形式・一意性を検証する]
#   処理: [
#     1: 文字列ではない列であることを確認する
#     2: 件数が1〜5枚の範囲か確認する
#     3: 各IDが空でない文字列で、重複しないことを確認する
#   ]
#   引数: [
#     original_sample_ids: 元画像IDの列
#   ]
#   戻り値: []
#   エラー: [ValueError: 形式・件数・重複のいずれかが不正な場合]
# }
def _validate_original_sample_ids(original_sample_ids: Sequence[str]) -> None:
    # 文字列自体は列とみなさない（"abc" を3件として扱わないため）
    if isinstance(original_sample_ids, str) or not isinstance(original_sample_ids, Sequence):
        raise ValueError("original_sample_ids は文字列のリストまたはタプルで指定してください")
    count = len(original_sample_ids)
    if not MIN_ORIGINAL_SAMPLES <= count <= MAX_ORIGINAL_SAMPLES:
        raise ValueError(
            f"元画像は {MIN_ORIGINAL_SAMPLES} 枚以上 {MAX_ORIGINAL_SAMPLES} 枚以下で指定してください"
        )
    for sample_id in original_sample_ids:
        if not isinstance(sample_id, str) or not sample_id:
            raise ValueError("元画像IDは空でない文字列で指定してください")
    if len(set(original_sample_ids)) != count:
        raise ValueError("元画像IDが重複しています")


# {
#   責務: [_synthetic_budget: 元画像数と方針から擬似サンプルの総数上限を決める]
#   処理: [
#     1: 比率制御による上限（元画像の割合がmin_original_percent以上になる件数）を整数で求める
#     2: 総数上限と比較し、小さい方を返す
#   ]
#   引数: [
#     original_count: 元画像の枚数
#     policy: 擬似データ拡張の方針
#   ]
#   戻り値: [
#     budget: 生成してよい擬似サンプルの総数
#   ]
# }
def _synthetic_budget(original_count: int, policy: PseudoExpansionPolicy) -> int:
    # 元画像の割合 n/(n+s) >= p/100 を満たす最大の s は n*(100-p)/p（整数除算で切り捨て）
    ratio_limit = (
        original_count
        * (MAX_ORIGINAL_PERCENT - policy.min_original_percent)
        // (policy.min_original_percent)
    )
    return min(policy.max_total_synthetic, ratio_limit)


# {
#   責務: [_stable_seed: 生成元・軸・連番から環境に依らない32bitのseedを導く]
#   処理: [
#     1: 生成元・軸・連番を区切り文字付きの文字列にまとめる
#     2: SHA-256のダイジェストを求める
#     3: 先頭4バイトを整数として返す
#   ]
#   引数: [
#     source_sample_id: 生成元の元画像ID
#     variation_axis: 変動軸
#     variation_round: 元画像ごとの連番
#   ]
#   戻り値: [
#     seed: 0以上2^32未満の整数
#   ]
# }
def _stable_seed(source_sample_id: str, variation_axis: str, variation_round: int) -> int:
    # Python標準のhash()は実行ごとに変わるため使わず、SHA-256で決定的にする
    key = f"{source_sample_id}|{variation_axis}|{variation_round}".encode()
    return int.from_bytes(hashlib.sha256(key).digest()[:4], "big")


# {
#   責務: [_unique_candidate_id: 擬似サンプルのIDを既存IDと衝突しないよう決定的に割り当てる]
#   処理: [
#     1: 生成元・連番から基本のIDを作る
#     2: 既に使用中のIDと衝突する間、-1, -2 … の接尾辞を付けて候補を変える
#   ]
#   引数: [
#     source_sample_id: 生成元の元画像ID
#     variation_round: 元画像ごとの連番
#     used_ids: 元画像IDと既に割り当て済みの擬似IDの集合
#   ]
#   戻り値: [
#     candidate_id: used_ids に含まれない擬似サンプルID
#   ]
# }
def _unique_candidate_id(source_sample_id: str, variation_round: int, used_ids: set[str]) -> str:
    # 同じ入力・同じ順序なら同じIDになるよう、接尾辞は1から順に試す
    base = f"{source_sample_id}-syn-{variation_round:02d}"
    candidate_id = base
    suffix = 1
    while candidate_id in used_ids:
        candidate_id = f"{base}-{suffix}"
        suffix += 1
    return candidate_id


# {
#   責務: [plan_pseudo_expansion: 元画像と方針から擬似サンプルの計画を決定的に作る]
#   処理: [
#     1: 元画像IDの件数と形式を検証する
#     2: 拡張がOFFなら空の計画を返す
#     3: 比率制御と総数上限から予算を求める
#     4: 連番ごとに元画像を順番に巡回し、予算に達するまで擬似サンプルを追加する
#     5: 擬似サンプルのIDは元画像IDと既存の擬似IDに衝突しないよう割り当てる
#   ]
#   引数: [
#     original_sample_ids: 元画像IDの列（1〜5枚、重複なし）
#     policy: 擬似データ拡張の方針
#   ]
#   戻り値: [
#     candidates: 計画された擬似サンプルのタプル（元画像の順序と連番で決まる）
#   ]
#   エラー: [ValueError: 元画像IDが不正な場合]
# }
def plan_pseudo_expansion(
    original_sample_ids: Sequence[str], policy: PseudoExpansionPolicy
) -> tuple[SyntheticCandidate, ...]:
    _validate_original_sample_ids(original_sample_ids)
    if not policy.enabled:
        return ()
    budget = _synthetic_budget(len(original_sample_ids), policy)
    candidates: list[SyntheticCandidate] = []
    # 元画像IDと割り当て済みの擬似IDを集め、擬似IDが既存IDと衝突しないようにする
    used_ids: set[str] = set(original_sample_ids)
    # 連番を外側、元画像を内側にして、枚数が少なくても元画像ごとに偏らないようにする
    for variation_round in range(policy.max_per_original):
        for source_sample_id in original_sample_ids:
            if len(candidates) >= budget:
                return tuple(candidates)
            axis = policy.variation_axes[variation_round % len(policy.variation_axes)]
            candidate_id = _unique_candidate_id(source_sample_id, variation_round, used_ids)
            used_ids.add(candidate_id)
            candidates.append(
                SyntheticCandidate(
                    candidate_id=candidate_id,
                    source_sample_id=source_sample_id,
                    variation_axis=axis,
                    variation_round=variation_round,
                    seed=_stable_seed(source_sample_id, axis, variation_round),
                )
            )
    return tuple(candidates)


# {
#   責務: [assemble_pseudo_dataset: 元画像と擬似サンプルを出自付きの決定的な順序で並べる]
#   処理: [
#     1: 元画像IDの件数と形式を検証する
#     2: 各擬似サンプルの生成元が元画像に含まれるか確認する
#     3: 元画像を入力順に、originalとして追加する
#     4: 擬似サンプルを計画順に、syntheticとして追加する
#   ]
#   引数: [
#     original_sample_ids: 元画像IDの列
#     candidates: plan_pseudo_expansionが返した擬似サンプルの列
#   ]
#   戻り値: [
#     entries: 元画像・擬似サンプルの順に並んだデータセット項目のタプル
#   ]
#   エラー: [ValueError: 元画像IDが不正、生成元が元画像に無い、またはIDが重複する場合]
# }
def assemble_pseudo_dataset(
    original_sample_ids: Sequence[str], candidates: Sequence[SyntheticCandidate]
) -> tuple[DatasetEntry, ...]:
    _validate_original_sample_ids(original_sample_ids)
    known_ids = set(original_sample_ids)
    entries: list[DatasetEntry] = [
        DatasetEntry(
            entry_id=sample_id,
            origin=ORIGIN_ORIGINAL,
            source_sample_id=sample_id,
            variation_axis=None,
            variation_round=None,
            seed=None,
        )
        for sample_id in original_sample_ids
    ]
    # 元画像IDと擬似IDを合わせて一意であることを、外部から渡された候補でも保証する
    used_ids = set(original_sample_ids)
    for candidate in candidates:
        if candidate.source_sample_id not in known_ids:
            raise ValueError(f"生成元が元画像に含まれていません: {candidate.source_sample_id!r}")
        if candidate.candidate_id in used_ids:
            raise ValueError(f"データセット内でIDが重複しています: {candidate.candidate_id!r}")
        used_ids.add(candidate.candidate_id)
        entries.append(
            DatasetEntry(
                entry_id=candidate.candidate_id,
                origin=ORIGIN_SYNTHETIC,
                source_sample_id=candidate.source_sample_id,
                variation_axis=candidate.variation_axis,
                variation_round=candidate.variation_round,
                seed=candidate.seed,
            )
        )
    return tuple(entries)


# {
#   責務: [original_share_percent: データセット全体に占める元画像の割合を整数%で返す]
#   処理: [
#     1: 出自がoriginalの項目数を数える
#     2: 全項目数に対する割合を整数除算で切り捨てる
#   ]
#   引数: [
#     entries: データセット項目の列
#   ]
#   戻り値: [
#     percent: 元画像の割合（%、切り捨て）。項目が0件なら0
#   ]
# }
def original_share_percent(entries: Sequence[DatasetEntry]) -> int:
    total = len(entries)
    if total == 0:
        return 0
    originals = sum(1 for entry in entries if entry.origin == ORIGIN_ORIGINAL)
    return originals * 100 // total
