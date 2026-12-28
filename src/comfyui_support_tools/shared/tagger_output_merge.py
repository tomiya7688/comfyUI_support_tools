"""複数Taggerの出力（タグ・信頼度の組）を統合する純粋関数を提供する。

モデル推論・外部Tagger呼び出し・GUIは行わず、与えられた出力列だけを扱う。
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Iterable, Mapping, Sequence

from comfyui_support_tools.shared.contracts.inspector_contracts import ScoredLabel

# 信頼度の統合方式: 同じタグの最大信頼度を採用する
STRATEGY_MAX = "max"
# 信頼度の統合方式: 同じタグを報告したタガーの信頼度の平均を採用する
STRATEGY_MEAN = "mean"
_STRATEGIES = (STRATEGY_MAX, STRATEGY_MEAN)
_MAX_NAME_CHARS = 256


# {
#   責務: [_validate_threshold: 閾値が0以上1以下の有限な実数かを検証する]
#   処理: [bool・非数・NaN・無限大・範囲外を除外する]
#   引数: [threshold: 検証する閾値]
#   戻り値: [float: 検証済みの閾値]
#   エラー: [ValueError: 閾値が不正な場合]
# }
def _validate_threshold(threshold: object) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, numbers.Real):
        raise ValueError("thresholdは0〜1の実数で指定してください")
    value = float(threshold)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("thresholdは0〜1の実数で指定してください")
    return value


# {
#   責務: [_validate_strategy: 信頼度の統合方式が許可された名前かを検証する]
#   処理: [STRATEGY_MAX・STRATEGY_MEAN以外を拒否する]
#   引数: [strategy: 検証する統合方式の名前]
#   戻り値: [str: 検証済みの統合方式の名前]
#   エラー: [ValueError: 統合方式が不正な場合]
# }
def _validate_strategy(strategy: object) -> str:
    if strategy not in _STRATEGIES:
        raise ValueError("strategyは'max'か'mean'で指定してください")
    return str(strategy)


# {
#   責務: [canonical_tag_name: タグ名を同義判定用の正規形に変換する]
#   処理: [文字列か・空でないか・制御文字を含まないかを確認し、小文字化して空白をアンダースコアに置換する]
#   引数: [name: 変換するタグ名]
#   戻り値: [str: 正規形のタグ名]
#   エラー: [ValueError: タグ名が文字列でない、空、長すぎる、または制御文字を含む場合]
#   補足: [「1girl」と「1Girl」「blue hair」と「blue_hair」は同じ正規形になる]
# }
def canonical_tag_name(name: object) -> str:
    if not isinstance(name, str):
        raise ValueError("タグ名は文字列で指定してください")
    text = name.strip()
    if not text or len(text) > _MAX_NAME_CHARS or any(ord(char) < 32 for char in text):
        raise ValueError("タグ名が空、長すぎる、または制御文字を含みます")
    return "_".join(text.lower().split())


# {
#   責務: [_validate_label: Taggerの出力1件を検証し、正規形のタグ名の組にする]
#   処理: [ScoredLabelか確認し、タグ名を正規形にし、信頼度が0以上1以下の有限な実数か確認する]
#   引数: [label: 検証するタグ・信頼度の組]
#   戻り値: [ScoredLabel: 正規形のタグ名と検証済み信頼度の組]
#   エラー: [ValueError: 型・タグ名・信頼度が不正な場合]
# }
def _validate_label(label: object) -> ScoredLabel:
    if not isinstance(label, ScoredLabel):
        raise ValueError("タガーの出力はScoredLabelの列で指定してください")
    score = label.score
    if isinstance(score, bool) or not isinstance(score, numbers.Real):
        raise ValueError("信頼度は0〜1の実数で指定してください")
    value = float(score)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("信頼度は0〜1の実数で指定してください")
    return ScoredLabel(canonical_tag_name(label.name), value)


# {
#   責務: [_validate_synonyms: 同義語表を正規形の別名から代表名への対応に変換する]
#   処理: [別名と代表名を正規形にし、同じ別名に異なる代表名が指定された場合を拒否する]
#   引数: [synonyms: 別名をキー、代表名を値とする対応表。Noneは空の対応表とみなす]
#   戻り値: [dict[str, str]: 正規形の別名から正規形の代表名への対応]
#   エラー: [ValueError: 対応表の型が不正、タグ名が不正、または同じ別名に異なる代表名がある場合]
#   補足: [代表名の先の連鎖は解決しない。1段の対応だけを扱う]
# }
def _validate_synonyms(synonyms: Mapping[str, str] | None) -> dict[str, str]:
    if synonyms is None:
        return {}
    if not isinstance(synonyms, Mapping):
        raise ValueError("synonymsは別名から代表名への対応表で指定してください")
    table: dict[str, str] = {}
    for alias, target in synonyms.items():
        key = canonical_tag_name(alias)
        value = canonical_tag_name(target)
        if table.get(key, value) != value:
            raise ValueError("同じ別名に異なる代表名が指定されています")
        table[key] = value
    return table


# {
#   責務: [_best_per_tagger: 1つのタガーの出力から同義タグごとの最大信頼度を1件ずつ求める]
#   処理: [各出力を検証し、同義語表で代表名に寄せ、同じタグの中では最大の信頼度だけを残す]
#   引数: [
#     output: 1つのタガーが出力したタグ・信頼度の列
#     alias_map: 正規形の別名から代表名への対応表
#   ]
#   戻り値: [dict[str, float]: 代表名をキー、そのタガー内での最大信頼度を値とする対応]
#   エラー: [ValueError: 出力が文字列やScoredLabel単体、または要素が不正な場合]
#   補足: [同じタガーが同じタグを複数回出しても、そのタガーの票は1票にする]
# }
def _best_per_tagger(output: Iterable[ScoredLabel], alias_map: Mapping[str, str]) -> dict[str, float]:
    if isinstance(output, (str, bytes, ScoredLabel)):
        raise ValueError("タガーの出力はScoredLabelの列で指定してください")
    best: dict[str, float] = {}
    for raw in output:
        label = _validate_label(raw)
        name = alias_map.get(label.name, label.name)
        if label.score > best.get(name, -1.0):
            best[name] = label.score
    return best


# {
#   責務: [_aggregate: 同じタグを報告したタガーごとの信頼度を1つの値にまとめる]
#   処理: [最大方式ではmaxを、平均方式ではfsumによる平均を返す]
#   引数: [
#     scores: 同じタグを報告したタガーごとの信頼度の列（空でないこと）
#     method: STRATEGY_MAXまたはSTRATEGY_MEAN
#   ]
#   戻り値: [float: 統合後の信頼度]
# }
def _aggregate(scores: Sequence[float], method: str) -> float:
    if method == STRATEGY_MAX:
        return max(scores)
    # fsumは加算順序に依らず正確に丸めるため、タガーの並び順に結果が左右されない
    return math.fsum(scores) / len(scores)


# {
#   責務: [merge_tagger_outputs: 複数タガーの出力を同義タグ統合・信頼度統合・閾値フィルタして決定的な順序で返す]
#   処理: [
#     1: 各タガーの出力を検証し、同義語表で代表名に寄せる
#     2: タガーごとに同じタグの最大信頼度を1票にする
#     3: タグごとにstrategyで信頼度を統合する
#     4: 統合後の信頼度がthreshold以上のタグだけ残す
#     5: 信頼度の降順、同順位はタグ名の昇順で並べる
#   ]
#   引数: [
#     outputs: タガーごとのタグ・信頼度の列の列
#     threshold: 統合後の信頼度の下限（0以上1以下）。この値と同じタグは残す
#     strategy: 信頼度の統合方式（"max" または "mean"）。meanは同じタグを報告したタガーだけで平均する
#     synonyms: 別名をキー、代表名を値とする同義語表（省略可）
#   ]
#   戻り値: [tuple[ScoredLabel, ...]: 統合・フィルタ・並べ替え済みのタグ列。入力が空なら空のtuple]
#   エラー: [ValueError: 入力の要素、閾値、統合方式、同義語表のいずれかが不正な場合]
#   補足: [出力の順序に結果は依存しない。タグ名は正規形で返す]
# }
def merge_tagger_outputs(
    outputs: Iterable[Iterable[ScoredLabel]],
    threshold: float = 0.0,
    strategy: str = STRATEGY_MAX,
    synonyms: Mapping[str, str] | None = None,
) -> tuple[ScoredLabel, ...]:
    limit = _validate_threshold(threshold)
    method = _validate_strategy(strategy)
    alias_map = _validate_synonyms(synonyms)
    scores_by_tag: dict[str, list[float]] = {}
    for output in outputs:
        for name, score in _best_per_tagger(output, alias_map).items():
            scores_by_tag.setdefault(name, []).append(score)
    merged = [
        ScoredLabel(name, _aggregate(scores, method))
        for name, scores in scores_by_tag.items()
    ]
    kept = [label for label in merged if label.score >= limit]
    kept.sort(key=lambda label: (-label.score, label.name))
    return tuple(kept)
