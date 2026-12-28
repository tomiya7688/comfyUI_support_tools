from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

# 欠損として扱う理由の文言。呼び出し元が表示や記録にそのまま使える固定文字列にする
REASON_MISSING = "結果が欠損している"
REASON_EMPTY = "候補が0件"


# {
#   責務: [
#     _require_non_empty_str: 文字列引数が空でないことを検証する
#   ]
#   処理: [
#     1: 値が str で、前後の空白を除いても空でないことを確認する
#     2: 条件を満たさない場合は ValueError を送出する
#   ]
#   引数: [
#     name: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: [
#     None: 検証に成功した場合（値は変更しない）
#   ]
#   エラー: [
#     ValueError: 値が文字列でない、または空の場合
#   ]
# }
def _require_non_empty_str(name: str, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name}は空でない文字列で指定してください")


# {
#   責務: [
#     _require_score: スコアが有限の実数（bool を除く）であることを検証する
#   ]
#   処理: [
#     1: 値が bool ではない int または float であることを確認する
#     2: NaN や無限大でないことを確認する
#     3: 条件を満たさない場合は ValueError を送出する
#   ]
#   引数: [
#     name: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: [
#     float: 検証済みのスコアを float に変換した値
#   ]
#   エラー: [
#     ValueError: 値が数値でない、bool、NaN、無限大の場合
#   ]
# }
def _require_score(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")
    score = float(value)
    if not math.isfinite(score):
        raise ValueError(f"{name}は有限の数値で指定してください")
    return score


# {
#   責務: [
#     _require_top_n: 上位件数が1以上の通常の整数であることを検証する
#   ]
#   処理: [
#     1: 値が bool ではない int であることを確認する（bool は整数として扱わない）
#     2: 1未満でないことを確認する
#     3: 条件を満たさない場合は ValueError を送出する
#   ]
#   引数: [
#     value: 検証する上位件数
#   ]
#   戻り値: [
#     None: 検証に成功した場合（値は変更しない）
#   ]
#   エラー: [
#     ValueError: 値が整数でない、bool、または1未満の場合
#   ]
# }
def _require_top_n(value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("top_nは整数で指定してください")
    if value < 1:
        raise ValueError("top_nは1以上で指定してください")


# {
#   責務: [
#     ScoredCandidate: ある方式が返した1つの候補と、その総合スコアを表す不変の値
#   ]
#   フィールド: [
#     method: 候補を生成した方式名（空でない文字列）
#     candidate_id: 方式内で候補を識別するID（空でない文字列）
#     score: 総合スコア（有限の数値、大きいほど良い）
#   ]
#   処理: [
#     1: 生成時に各フィールドの型と値を検証する
#     2: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     ValueError: フィールドの型が不正、または値が範囲外の場合
#   ]
# }
@dataclass(frozen=True)
class ScoredCandidate:
    method: str
    candidate_id: str
    score: float

    # {
    #   責務: [
    #     __post_init__: 生成直後の候補の全フィールドを検証し、scoreをfloatへ正規化する
    #   ]
    #   処理: [
    #     1: method と candidate_id が空でない文字列であることを確認する
    #     2: score が有限の数値であることを確認し、float として保持する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: 検証に成功した場合
    #   ]
    #   エラー: [
    #     ValueError: フィールドの型が不正、または値が範囲外の場合
    #   ]
    # }
    def __post_init__(self) -> None:
        _require_non_empty_str("method", self.method)
        _require_non_empty_str("candidate_id", self.candidate_id)
        # frozen のため object.__setattr__ で正規化する（同じ値の float 化のみ）
        object.__setattr__(self, "score", _require_score("score", self.score))


# {
#   責務: [
#     MethodResult: 1つの方式の実行結果（候補の列、または欠損）を表す不変の値
#   ]
#   フィールド: [
#     method: 方式名（空でない文字列）
#     candidates: 方式が返した候補の列。None は結果が欠損していることを表す
#   ]
#   処理: [
#     1: 生成時に method を検証し、candidates を不変のタプルへ変換する
#     2: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     ValueError: method が不正、candidates が列でない、または候補の方式名が method と一致しない場合
#   ]
# }
@dataclass(frozen=True)
class MethodResult:
    method: str
    candidates: tuple[ScoredCandidate, ...] | None

    # {
    #   責務: [
    #     __post_init__: 方式結果の整合性を検証し、candidates を不変のタプルへ正規化する
    #   ]
    #   処理: [
    #     1: method が空でない文字列であることを確認する
    #     2: candidates が None なら欠損として保持する
    #     3: candidates の各要素が ScoredCandidate で、method が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: 検証に成功した場合
    #   ]
    #   エラー: [
    #     ValueError: 検証に失敗した場合
    #   ]
    # }
    def __post_init__(self) -> None:
        _require_non_empty_str("method", self.method)
        if self.candidates is None:
            return
        if isinstance(self.candidates, (str, bytes)) or not isinstance(self.candidates, Sequence):
            raise ValueError("candidatesは候補の列または None で指定してください")
        normalized = tuple(self.candidates)
        for candidate in normalized:
            if not isinstance(candidate, ScoredCandidate):
                raise ValueError("candidatesの要素はScoredCandidateで指定してください")
            if candidate.method != self.method:
                raise ValueError("候補の方式名が結果の方式名と一致しません")
        object.__setattr__(self, "candidates", normalized)


# {
#   責務: [
#     ExcludedMethod: 集計から除外した方式と、その理由を表す不変の値
#   ]
#   フィールド: [
#     method: 除外された方式名
#     reason: 除外理由の文言（REASON_MISSING または REASON_EMPTY）
#   ]
#   処理: [
#     1: 生成後は値を変更できないようにする（frozen）
#   ]
# }
@dataclass(frozen=True)
class ExcludedMethod:
    method: str
    reason: str


# {
#   責務: [
#     EnsembleResult: Ensemble集計の結果（採用候補、除外方式）を表す不変の値
#   ]
#   フィールド: [
#     selected: 全方式の候補から選ばれた上位N件（スコア降順、同点は入力順）
#     excluded: 欠損・候補0件のため集計から除外した方式と理由（入力順）
#   ]
#   処理: [
#     1: 生成後は値を変更できないようにする（frozen）
#   ]
# }
@dataclass(frozen=True)
class EnsembleResult:
    selected: tuple[ScoredCandidate, ...] = field(default_factory=tuple)
    excluded: tuple[ExcludedMethod, ...] = field(default_factory=tuple)


# {
#   責務: [
#     select_best_of_n: 候補群から決定的に上位N件を選ぶ（Best-of-N選択）
#   ]
#   処理: [
#     1: top_n が1以上の整数であることを確認する
#     2: 各候補のスコアが有限の数値であることを確認する（ScoredCandidate の生成時に検証済み）
#     3: スコアの降順に並べる。同点は入力順を保つ（安定ソート）
#     4: 先頭から top_n 件を返す。候補数が top_n に満たない場合は全件を返す
#   ]
#   引数: [
#     candidates: 方式横断の候補の列（入力順が同点時の順序を決める）
#     top_n: 選ぶ上位件数（1以上の整数）
#   ]
#   戻り値: [
#     tuple[ScoredCandidate, ...]: 選ばれた上位候補（スコア降順、同点は入力順）
#   ]
#   エラー: [
#     ValueError: top_n が不正、または candidates の要素が ScoredCandidate でない場合
#   ]
# }
def select_best_of_n(
    candidates: Sequence[ScoredCandidate], top_n: int
) -> tuple[ScoredCandidate, ...]:
    _require_top_n(top_n)
    for candidate in candidates:
        if not isinstance(candidate, ScoredCandidate):
            raise ValueError("candidatesの要素はScoredCandidateで指定してください")
    # sorted は安定ソートのため、スコアが同じ候補は入力順を保つ
    ranked = sorted(candidates, key=lambda candidate: -candidate.score)
    return tuple(ranked[:top_n])


# {
#   責務: [
#     aggregate_ensemble: 方式ごとの結果を統合し、全体の上位N件を選ぶ（Ensemble集計）
#   ]
#   処理: [
#     1: top_n が1以上の整数であることを確認する
#     2: 方式名の重複がないことを確認する（重複は入力の取り違えとみなして拒否する）
#     3: 候補が欠損（None）または0件の方式は集計から除外し、理由を記録する
#     4: 残りの方式の候補を入力順（方式順、方式内の順）に連結する
#     5: select_best_of_n で上位N件を選ぶ
#   ]
#   引数: [
#     method_results: 方式ごとの実行結果の列（入力順が同点時の順序を決める）
#     top_n: 選ぶ上位件数（1以上の整数）
#   ]
#   戻り値: [
#     EnsembleResult: 採用された上位候補と、除外された方式と理由
#   ]
#   エラー: [
#     ValueError: top_n が不正、方式名が重複する、または要素が MethodResult でない場合
#   ]
# }
def aggregate_ensemble(
    method_results: Sequence[MethodResult], top_n: int
) -> EnsembleResult:
    _require_top_n(top_n)

    seen_methods: set[str] = set()
    pooled: list[ScoredCandidate] = []
    excluded: list[ExcludedMethod] = []

    for result in method_results:
        if not isinstance(result, MethodResult):
            raise ValueError("method_resultsの要素はMethodResultで指定してください")
        if result.method in seen_methods:
            raise ValueError(f"方式名が重複しています: {result.method}")
        seen_methods.add(result.method)

        if result.candidates is None:
            excluded.append(ExcludedMethod(method=result.method, reason=REASON_MISSING))
            continue
        if not result.candidates:
            excluded.append(ExcludedMethod(method=result.method, reason=REASON_EMPTY))
            continue
        pooled.extend(result.candidates)

    selected = select_best_of_n(pooled, top_n)
    return EnsembleResult(selected=selected, excluded=tuple(excluded))
