from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction


# {
# 責務: [ _is_finite_real: 値がbool以外の有限な実数（int/float）かを判定する ]
# 処理: [ 1: boolを除外する, 2: int/floatかを確認する, 3: 有限値かを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 有限な実数ならTrue、それ以外はFalse ]
# }
def _is_finite_real(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


# {
# 責務: [ _exact_duration: 区間の長さを誤差のない有理数として返す ]
# 処理: [ 1: 開始と終了を有理数へ変換する, 2: 終了から開始を引く ]
# 引数: [ start_sec: 開始秒, end_sec: 終了秒 ]
# 戻り値: [ Fraction: 区間の長さ（秒）の有理数 ]
# }
def _exact_duration(start_sec: float, end_sec: float) -> Fraction:
    return Fraction(end_sec) - Fraction(start_sec)


# {
# 責務: [ SegmentScore: 外部から与えられた1区間のスコアと時刻範囲を保持する不変の値 ]
# フィールド: [ segment_id: 区間の識別子, start_sec: 開始秒, end_sec: 終了秒, score: 外部評価によるスコア（大きいほど残す価値が高い） ]
# 処理: [ 1: 識別子が空でない文字列かを検証する, 2: 各数値が有限な実数かを検証する, 3: 開始が0以上で終了が開始より後かを検証する, 4: 数値をfloatへ正規化する ]
# 補足: [ スコアの算出（AI推論・動画解析）はこの型の外で行い、ここでは値を受け取るだけにする ]
# }
@dataclass(frozen=True)
class SegmentScore:
    segment_id: str
    start_sec: float
    end_sec: float
    score: float

    # {
    # 責務: [ __post_init__: 生成直後の区間の整合性を検証し、数値をfloatへ正規化する ]
    # 処理: [ 1: 識別子を確認する, 2: 各数値が有限な実数かを確認する, 3: 時刻範囲を確認する, 4: 数値をfloatへ変換する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 識別子・数値・時刻範囲が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.segment_id, str) or not self.segment_id:
            raise ValueError("segment_idは空でない文字列で指定してください")
        for name in ("start_sec", "end_sec", "score"):
            if not _is_finite_real(getattr(self, name)):
                raise ValueError(f"{name}は有限な実数で指定してください: {getattr(self, name)!r}")
        if self.start_sec < 0:
            raise ValueError(f"start_secは0以上で指定してください: {self.start_sec}")
        if self.end_sec <= self.start_sec:
            raise ValueError(
                f"end_secはstart_secより大きく指定してください: {self.start_sec}〜{self.end_sec}"
            )
        # 同じ値でも型が揺れないようfloatへ正規化する
        object.__setattr__(self, "start_sec", float(self.start_sec))
        object.__setattr__(self, "end_sec", float(self.end_sec))
        object.__setattr__(self, "score", float(self.score))

    # {
    # 責務: [ duration_sec: 区間の長さ（秒）を返す ]
    # 処理: [ 1: 終了から開始を引いた長さをfloatで返す ]
    # 引数: [ なし ]
    # 戻り値: [ float: 区間の長さ（秒） ]
    # }
    @property
    def duration_sec(self) -> float:
        return float(_exact_duration(self.start_sec, self.end_sec))


# {
# 責務: [ DigestPlan: 目標尺に対して選ばれた区間の並びを保持する不変のダイジェスト計画 ]
# フィールド: [ target_duration_sec: 目標尺（秒）, segments: 採用区間の列（時刻順） ]
# 処理: [ 1: 目標尺が正の有限な実数かを検証する, 2: 採用区間が全てSegmentScoreかを検証する, 3: 採用区間の合計が目標尺を超えないかを検証する, 4: 区間列をtupleにする ]
# 補足: [ 計画の決定は select_digest_segments が行う。この型は結果の保持と整合性確認だけを担う ]
# }
@dataclass(frozen=True)
class DigestPlan:
    target_duration_sec: float
    segments: tuple[SegmentScore, ...]

    # {
    # 責務: [ __post_init__: 計画の整合性（目標尺・区間の型・合計尺）を検証する ]
    # 処理: [ 1: 目標尺を確認する, 2: 区間列をtupleにして型を確認する, 3: 合計尺が目標尺以下かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 目標尺・区間の型・合計尺が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        if not _is_finite_real(self.target_duration_sec) or self.target_duration_sec <= 0:
            raise ValueError(
                f"target_duration_secは正の有限な実数で指定してください: {self.target_duration_sec!r}"
            )
        segments = tuple(self.segments)
        if not all(isinstance(segment, SegmentScore) for segment in segments):
            raise ValueError("segmentsはSegmentScoreの列で指定してください")
        object.__setattr__(self, "target_duration_sec", float(self.target_duration_sec))
        object.__setattr__(self, "segments", segments)
        total = sum((_exact_duration(s.start_sec, s.end_sec) for s in segments), Fraction(0))
        if total > Fraction(self.target_duration_sec):
            raise ValueError(
                f"採用区間の合計尺が目標尺を超えています: {float(total)} > {self.target_duration_sec}"
            )

    # {
    # 責務: [ total_duration_sec: 採用区間の合計尺（秒）を返す ]
    # 処理: [ 1: 各区間の長さを誤差なしで合計する, 2: floatへ変換する ]
    # 引数: [ なし ]
    # 戻り値: [ float: 採用区間の合計尺（秒）、区間が無い場合は0.0 ]
    # }
    @property
    def total_duration_sec(self) -> float:
        total = sum((_exact_duration(s.start_sec, s.end_sec) for s in self.segments), Fraction(0))
        return float(total)


# {
# 責務: [ _overlaps: 2つの区間の時刻範囲が重なるかを判定する ]
# 処理: [ 1: 一方の開始が他方の終了より前で、かつ互いの開始が相手の終了より前かを確認する ]
# 引数: [ left: 区間A, right: 区間B ]
# 戻り値: [ bool: 重なる場合True、端点が接するだけの場合はFalse ]
# }
def _overlaps(left: SegmentScore, right: SegmentScore) -> bool:
    return left.start_sec < right.end_sec and right.start_sec < left.end_sec


# {
# 責務: [ select_digest_segments: スコアと目標尺から、重複せず目標尺を超えないダイジェスト計画を決定的に作る ]
# 処理: [ 1: 目標尺を検証する, 2: 候補の型と識別子の重複を検証する, 3: スコア降順（同点は開始秒・終了秒・識別子の昇順）に並べる, 4: 目標尺を超えず既採用区間と重ならない区間を順に採用する, 5: 採用区間を時刻順に並べて計画を作る ]
# 引数: [ candidates: 外部から与えられた区間スコアの列（空でもよい）, target_duration_sec: 目標尺（秒、正の有限な実数） ]
# 戻り値: [ DigestPlan: 採用区間と目標尺を持つ計画。候補が空または全て入らない場合は区間が空の計画 ]
# エラー: [ ValueError: 目標尺が不正、候補の型が不正、または識別子が重複する場合 ]
# 補足: [ 同じ入力（候補の並び順を問わない）には常に同じ結果を返す。浮動小数の合計判定は有理数で行い誤差を入れない ]
# }
def select_digest_segments(
    candidates: Sequence[SegmentScore],
    target_duration_sec: float,
) -> DigestPlan:
    if not _is_finite_real(target_duration_sec) or target_duration_sec <= 0:
        raise ValueError(
            f"target_duration_secは正の有限な実数で指定してください: {target_duration_sec!r}"
        )
    items = list(candidates)
    if not all(isinstance(item, SegmentScore) for item in items):
        raise ValueError("candidatesはSegmentScoreの列で指定してください")
    ids = [item.segment_id for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError("candidatesの segment_id が重複しています")

    # 決定的な順序: スコア降順、同点は時刻の早い順、最後に識別子で並べる
    ordered = sorted(
        items,
        key=lambda item: (-item.score, item.start_sec, item.end_sec, item.segment_id),
    )
    limit = Fraction(float(target_duration_sec))
    total = Fraction(0)
    chosen: list[SegmentScore] = []
    for item in ordered:
        length = _exact_duration(item.start_sec, item.end_sec)
        # 目標尺を超える区間は採用しない
        if total + length > limit:
            continue
        # 既に採用した区間と重なる区間は採用しない（内容の重複を避ける）
        if any(_overlaps(item, picked) for picked in chosen):
            continue
        chosen.append(item)
        total += length

    # 出力は時刻順に並べ、同じ入力から同じ計画を得られるようにする
    chosen.sort(key=lambda item: (item.start_sec, item.end_sec, item.segment_id))
    return DigestPlan(target_duration_sec=float(target_duration_sec), segments=tuple(chosen))
