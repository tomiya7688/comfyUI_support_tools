from __future__ import annotations

import random
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass

# 指定枚数の数え方: 候補枚数（候補をsampleし、dropされた分は減ってよい）
COUNT_MODE_CANDIDATE = "candidate_count"
# 指定枚数の数え方: 目標keep枚数（dropされた分だけ同じ時間帯から補充する）
COUNT_MODE_TARGET_KEPT = "target_kept_count"

# 結果の状態: 指定枚数を満たした
STATUS_COMPLETE = "complete"
# 結果の状態: 指定枚数を満たせなかった（理由は exhausted_reason に入る）
STATUS_INSUFFICIENT = "insufficient"

# 補充が尽きた理由: 同じ時間帯を含め未使用の補充候補が残っていない
EXHAUSTED_RESERVE = "reserve_exhausted"
# 補充が尽きた理由: 補充候補の評価回数が max_attempts に達した
EXHAUSTED_MAX_ATTEMPTS = "max_attempts_reached"

# 世代: 最初の候補群から選ばれたframe
GENERATION_INITIAL = "initial"
# 世代: dropされたframeの代わりに補充されたframe
GENERATION_REPLACEMENT = "replacement"

# フィルタ結果: keepされた
FILTER_KEPT = "kept"
# フィルタ結果: dropされた
FILTER_DROPPED = "dropped"


# {
#   責務: [
#     _require_non_negative_int: 整数引数が0以上の通常の整数であることを検証する
#   ]
#   処理: [
#     1: 値が bool ではない int であることを確認する
#     2: 0未満でないことを確認する
#   ]
#   引数: [
#     name: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: [
#     None: 検証に成功した場合（値は変更しない）
#   ]
#   エラー: [
#     ValueError: 値が整数でない、bool、または0未満の場合
#   ]
# }
def _require_non_negative_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}は整数で指定してください")
    if value < 0:
        raise ValueError(f"{name}は0以上で指定してください")


# {
#   責務: [
#     FrameCandidate: サンプリング候補となる動画frame1件の不変の値
#   ]
#   フィールド: [
#     candidate_id: 候補の一意なID（0以上の整数。初期候補と補充候補をまたいで一意）
#     requested_time: 要求した時刻（秒、0以上の数値）
#     time_bin: 時間帯のbin番号（0以上の整数。近い番号ほど近い時間帯とみなす）
#   ]
#   処理: [
#     1: 生成時に各フィールドの型と値の範囲を検証する
#     2: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     ValueError: フィールドの型が不正、または値が範囲外の場合
#   ]
# }
@dataclass(frozen=True)
class FrameCandidate:
    candidate_id: int
    requested_time: float
    time_bin: int

    # {
    #   責務: [
    #     __post_init__: 生成直後の候補の全フィールドを検証する
    #   ]
    #   処理: [
    #     1: candidate_id と time_bin が0以上の整数であることを確認する
    #     2: requested_time が0以上の有限な数値であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: 検証に成功した場合
    #   ]
    #   エラー: [
    #     ValueError: 値が範囲外、または型が不正な場合
    #   ]
    # }
    def __post_init__(self) -> None:
        _require_non_negative_int("candidate_id", self.candidate_id)
        _require_non_negative_int("time_bin", self.time_bin)
        if isinstance(self.requested_time, bool) or not isinstance(
            self.requested_time, (int, float)
        ):
            raise ValueError("requested_timeは数値で指定してください")
        if not (self.requested_time >= 0) or self.requested_time == float("inf"):
            raise ValueError("requested_timeは0以上の有限な値で指定してください")


# {
#   責務: [
#     SampledFrame: 採用されたframe1件と、その世代・系譜・フィルタ結果を表す不変の値
#   ]
#   フィールド: [
#     candidate: 採用された候補
#     generation: 世代（initial または replacement）
#     replaced_candidate_id: 補充元のdropされた候補ID（initial の場合は None）
#     filter_result: フィルタ結果（kept）
#   ]
#   処理: [
#     1: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     なし（値の検証は生成元の関数で行う）
#   ]
# }
@dataclass(frozen=True)
class SampledFrame:
    candidate: FrameCandidate
    generation: str
    replaced_candidate_id: int | None
    filter_result: str


# {
#   責務: [
#     DroppedFrame: フィルタで捨てられたframe1件と、その系譜を表す不変の値
#   ]
#   フィールド: [
#     candidate: 捨てられた候補
#     generation: 世代（initial または replacement）
#     replaced_candidate_id: 補充対象だった候補ID（initial の場合は None）
#     filter_result: フィルタ結果（dropped）
#   ]
#   処理: [
#     1: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     なし（値の検証は生成元の関数で行う）
#   ]
# }
@dataclass(frozen=True)
class DroppedFrame:
    candidate: FrameCandidate
    generation: str
    replaced_candidate_id: int | None
    filter_result: str


# {
#   責務: [
#     FrameSamplingResult: サンプリング結果（採用frame、捨てたframe、状態、理由）を表す不変の値
#   ]
#   フィールド: [
#     count_mode: 指定枚数の数え方（candidate_count または target_kept_count）
#     requested_count: 指定枚数
#     seed: 補充に使った乱数seed（candidate_count の場合は None）
#     status: 状態（complete または insufficient）
#     exhausted_reason: 指定枚数に届かなかった理由（満たした場合は空文字）
#     kept: 採用されたframe（時刻の昇順）
#     dropped: 捨てられたframe（評価順）
#     replacement_attempts: 補充候補をフィルタ評価した回数
#   ]
#   処理: [
#     1: 生成後は値を変更できないようにする（frozen）
#     2: sampled_timestamps で採用frameの要求時刻を昇順に返す
#   ]
#   エラー: [
#     なし（値の検証は生成元の関数で行う）
#   ]
# }
@dataclass(frozen=True)
class FrameSamplingResult:
    count_mode: str
    requested_count: int
    seed: int | None
    status: str
    exhausted_reason: str
    kept: tuple[SampledFrame, ...]
    dropped: tuple[DroppedFrame, ...]
    replacement_attempts: int

    # {
    #   責務: [
    #     sampled_timestamps: 採用frameの要求時刻を昇順に並べて返す
    #   ]
    #   処理: [
    #     1: kept の要求時刻を取り出す
    #     2: 昇順に並べたtupleを返す
    #   ]
    #   引数: []
    #   戻り値: [
    #     timestamps: 採用frameの要求時刻（秒）の昇順tuple
    #   ]
    # }
    @property
    def sampled_timestamps(self) -> tuple[float, ...]:
        return tuple(sorted(frame.candidate.requested_time for frame in self.kept))


# {
#   責務: [
#     _validate_candidates: 候補列の型と candidate_id の一意性を検証する
#   ]
#   処理: [
#     1: 各要素が FrameCandidate であることを確認する
#     2: 候補ID が全体で一意であることを確認する
#   ]
#   引数: [
#     candidates: 検証する候補の列
#   ]
#   戻り値: [
#     None: 検証に成功した場合
#   ]
#   エラー: [
#     ValueError: 型が不正、または candidate_id が重複する場合
#   ]
# }
def _validate_candidates(candidates: Sequence[FrameCandidate]) -> None:
    seen: set[int] = set()
    for candidate in candidates:
        if not isinstance(candidate, FrameCandidate):
            raise ValueError("候補はFrameCandidateで指定してください")
        if candidate.candidate_id in seen:
            raise ValueError(f"candidate_idが重複しています: {candidate.candidate_id}")
        seen.add(candidate.candidate_id)


# {
#   責務: [
#     _pop_nearest_bin: 指定時間帯に最も近い未使用の補充候補を1件取り出す
#   ]
#   処理: [
#     1: 候補が残っているbinの中から、指定binとの距離が最小のものを選ぶ（同距離は番号の小さい方）
#     2: 選んだbinの先頭候補を取り出し、空になったbinを削除する
#     3: 残りが無ければ None を返す
#   ]
#   引数: [
#     buckets: bin番号から未使用候補の deque への対応（候補順は乱数で決定済み）
#     target_bin: 補充対象のdropされた候補のbin番号
#   ]
#   戻り値: [
#     candidate: 取り出した補充候補、残りが無ければ None
#   ]
# }
def _pop_nearest_bin(
    buckets: dict[int, deque[FrameCandidate]], target_bin: int
) -> FrameCandidate | None:
    if not buckets:
        return None
    nearest = min(buckets, key=lambda key: (abs(key - target_bin), key))
    candidate = buckets[nearest].popleft()
    if not buckets[nearest]:
        del buckets[nearest]
    return candidate


# {
#   責務: [
#     sample_candidate_count_frames: 候補枚数モードで候補をフィルタし、dropされた分は減らしたまま返す
#   ]
#   処理: [
#     1: 候補の型と候補IDの一意性を検証する
#     2: 候補の件数が requested_count と一致することを確認する
#     3: 各候補を is_kept で評価し、keep と drop に振り分ける（補充はしない）
#     4: keep 0件でも例外にせず、状態 complete として返す
#   ]
#   引数: [
#     candidates: 最初にsampleした候補（件数は requested_count と一致させる）
#     requested_count: 指定枚数（候補の件数）
#     is_kept: 候補を受け取りkeepするならTrueを返すフィルタ（決定的であること）
#   ]
#   戻り値: [
#     result: 採用・捨てたframeと状態を含む FrameSamplingResult（補充は行わない）
#   ]
#   エラー: [
#     ValueError: 候補の型・IDが不正、または件数が requested_count と一致しない場合
#   ]
# }
def sample_candidate_count_frames(
    candidates: Sequence[FrameCandidate],
    requested_count: int,
    is_kept: Callable[[FrameCandidate], bool],
) -> FrameSamplingResult:
    _require_non_negative_int("requested_count", requested_count)
    _validate_candidates(candidates)
    if len(candidates) != requested_count:
        raise ValueError("候補の件数はrequested_countと一致させてください")

    kept: list[SampledFrame] = []
    dropped: list[DroppedFrame] = []
    for candidate in candidates:
        if is_kept(candidate):
            kept.append(SampledFrame(candidate, GENERATION_INITIAL, None, FILTER_KEPT))
        else:
            dropped.append(DroppedFrame(candidate, GENERATION_INITIAL, None, FILTER_DROPPED))
    kept.sort(key=lambda frame: (frame.candidate.requested_time, frame.candidate.candidate_id))
    return FrameSamplingResult(
        count_mode=COUNT_MODE_CANDIDATE,
        requested_count=requested_count,
        seed=None,
        status=STATUS_COMPLETE,
        exhausted_reason="",
        kept=tuple(kept),
        dropped=tuple(dropped),
        replacement_attempts=0,
    )


# {
#   責務: [
#     sample_target_kept_frames: 目標keep枚数になるまで、dropされた分を同じ時間帯の候補で補充する
#   ]
#   処理: [
#     1: 引数と候補の型・IDの一意性を検証し、初期候補の件数が target_count と一致することを確認する
#     2: 初期候補を is_kept で評価し、dropされたものを補充対象の順に記録する
#     3: 補充候補を seed で決定的に並べ替え、時間帯ごとのキューに分ける
#     4: 補充対象ごとに、最も近い時間帯の候補から取り出して評価し、keepされるまで繰り返す
#     5: max_attempts に達した、または補充候補が尽きた場合は補充を打ち切り、理由を記録する
#     6: 採用frameを要求時刻の昇順に並べ、目標に届いたかで状態を決める
#   引数: [
#     initial: 最初にsampleした候補（件数は target_count と一致させる）
#     reserve: 補充に使える未sampleの候補（順序によらず、seed と candidate_id で決定的に並ぶ）
#     target_count: 目標keep枚数
#     seed: 補充候補の並べ替えに使う乱数seed（同じ入力と seed で同じ結果）
#     max_attempts: 補充候補をフィルタ評価してよい上限回数（無限ループ防止）
#     is_kept: 候補を受け取りkeepするならTrueを返すフィルタ（決定的であること）
#   ]
#   戻り値: [
#     result: 採用・捨てたframe、系譜、状態と理由を含む FrameSamplingResult
#   ]
#   エラー: [
#     ValueError: 引数の型・範囲が不正、候補IDが重複、または初期候補の件数が target_count と一致しない場合
#   ]
# }
def sample_target_kept_frames(
    initial: Sequence[FrameCandidate],
    reserve: Sequence[FrameCandidate],
    target_count: int,
    seed: int,
    max_attempts: int,
    is_kept: Callable[[FrameCandidate], bool],
) -> FrameSamplingResult:
    _require_non_negative_int("target_count", target_count)
    _require_non_negative_int("seed", seed)
    _require_non_negative_int("max_attempts", max_attempts)
    _validate_candidates(list(initial) + list(reserve))
    if len(initial) != target_count:
        raise ValueError("初期候補の件数はtarget_countと一致させてください")

    kept: list[SampledFrame] = []
    dropped: list[DroppedFrame] = []
    # 補充対象（dropされた初期候補）を評価順のまま保持する
    origins: list[FrameCandidate] = []
    for candidate in initial:
        if is_kept(candidate):
            kept.append(SampledFrame(candidate, GENERATION_INITIAL, None, FILTER_KEPT))
        else:
            dropped.append(DroppedFrame(candidate, GENERATION_INITIAL, None, FILTER_DROPPED))
            origins.append(candidate)

    # 補充候補は candidate_id 順に並べてから seed で並べ替え、入力の並び順に依存しないようにする
    shuffled = sorted(reserve, key=lambda candidate: candidate.candidate_id)
    random.Random(seed).shuffle(shuffled)
    buckets: dict[int, deque[FrameCandidate]] = {}
    for candidate in shuffled:
        buckets.setdefault(candidate.time_bin, deque()).append(candidate)

    attempts = 0
    exhausted_reason = ""
    for origin in origins:
        filled = False
        while True:
            # 評価回数の上限に達したら、以降の補充を打ち切る（無限ループしない）
            if attempts >= max_attempts:
                exhausted_reason = EXHAUSTED_MAX_ATTEMPTS
                break
            replacement = _pop_nearest_bin(buckets, origin.time_bin)
            if replacement is None:
                exhausted_reason = EXHAUSTED_RESERVE
                break
            attempts += 1
            if is_kept(replacement):
                kept.append(
                    SampledFrame(
                        replacement,
                        GENERATION_REPLACEMENT,
                        origin.candidate_id,
                        FILTER_KEPT,
                    )
                )
                filled = True
                break
            dropped.append(
                DroppedFrame(
                    replacement,
                    GENERATION_REPLACEMENT,
                    origin.candidate_id,
                    FILTER_DROPPED,
                )
            )
        if not filled:
            # 1件でも補充できなければ残りの補充対象も満たせないため打ち切る
            break

    kept.sort(key=lambda frame: (frame.candidate.requested_time, frame.candidate.candidate_id))
    complete = len(kept) == target_count
    return FrameSamplingResult(
        count_mode=COUNT_MODE_TARGET_KEPT,
        requested_count=target_count,
        seed=seed,
        status=STATUS_COMPLETE if complete else STATUS_INSUFFICIENT,
        exhausted_reason="" if complete else exhausted_reason,
        kept=tuple(kept),
        dropped=tuple(dropped),
        replacement_attempts=attempts,
    )
