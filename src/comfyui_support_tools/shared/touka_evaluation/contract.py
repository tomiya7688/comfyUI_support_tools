"""東華の候補評価契約（指標定義・正規化・重み・校正記録・決定的ランキング）。

画像処理・外部モデル呼び出し・ファイル入出力を行わず、与えられた数値だけから評価と順位を決める純粋ロジック。
固定係数の式は、名前とversionを持つ EvaluatorSpec の重みデータとして外に出す。
同じ入力からは必ず同じ結果を返す。
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

# 指標の向き。higher は大きいほど良い、lower は小さいほど良い。
DIRECTION_HIGHER = "higher"
DIRECTION_LOWER = "lower"
DIRECTIONS = frozenset({DIRECTION_HIGHER, DIRECTION_LOWER})

# 順位比較に使う点数の丸め桁数。浮動小数点の微小な差で順位が揺れないようにする。
SCORE_ROUND_DIGITS = 9


# {
#   責務: [_finite_float: 値を有限の浮動小数点数へ変換し、型と有限性を検証する]
#   処理: [1: bool以外の数値か確認する, 2: floatへ変換する, 3: 有限数か確認する]
#   引数: [name: エラー表示に使う値の名前, value: 検証する値]
#   戻り値: [float: 検証済みの有限数]
#   エラー: [ValueError: 数値でない、boolである、または有限数でない場合]
# }
def _finite_float(name: str, value: object) -> float:
    # bool は int の部分型だが、指標値としては意図しない入力なので拒否する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値である必要があります")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} は有限数である必要があります")
    return number


# {
#   責務: [_require_text: 空でない文字列であることを検証する]
#   処理: [1: str型か確認する, 2: 前後の空白を除いて空でないか確認する]
#   引数: [name: エラー表示に使う値の名前, value: 検証する値]
#   戻り値: [なし]
#   エラー: [ValueError: 文字列でない、または空の場合]
# }
def _require_text(name: str, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} は空でない文字列である必要があります")


# {
#   責務: [MetricSpec: 1つの指標の名前・向き・正規化範囲を保持する]
#   フィールド: [
#     name: 指標名（EvaluatorSpec内で一意）
#     direction: 指標の向き（higher / lower）
#     scale_min: 正規化の下限。この値以下は0点になる（higherの場合）
#     scale_max: 正規化の上限。この値以上は1点になる（higherの場合）
#   ]
#   処理: [1: 指標名が空でないか検証する, 2: 向きが既知か検証する, 3: 範囲が有限で下限<上限か検証する]
#   エラー: [ValueError: 指標名・向き・範囲のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class MetricSpec:
    name: str
    direction: str
    scale_min: float
    scale_max: float

    # {
    #   責務: [__post_init__: 指標定義の不変条件を検証する]
    #   処理: [1: 指標名を検証する, 2: 向きを検証する, 3: 範囲を有限数として検証し下限<上限を確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 指標定義が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_text("指標名", self.name)
        if self.direction not in DIRECTIONS:
            raise ValueError(f"指標 {self.name} の向きが未知です: {self.direction}")
        scale_min = _finite_float(f"指標 {self.name} の下限", self.scale_min)
        scale_max = _finite_float(f"指標 {self.name} の上限", self.scale_max)
        if scale_min >= scale_max:
            raise ValueError(f"指標 {self.name} は下限が上限未満である必要があります")


# {
#   責務: [normalize_metric: 生の指標値を0以上1以下の点数へ正規化する]
#   処理: [1: 値を有限数として検証する, 2: 範囲内の位置を求める, 3: 向きに応じて反転し0〜1へ切り詰める]
#   引数: [value: 生の指標値, metric: 正規化に使う指標定義]
#   戻り値: [float: 0以上1以下の点数（1が最良）]
#   エラー: [ValueError: 値が数値でない、または有限数でない場合]
# }
def normalize_metric(value: object, metric: MetricSpec) -> float:
    number = _finite_float(f"指標 {metric.name} の値", value)
    width = metric.scale_max - metric.scale_min
    position = (number - metric.scale_min) / width
    # lower は小さいほど良いので、位置を反転して1が最良になるようにする
    if metric.direction == DIRECTION_LOWER:
        position = 1.0 - position
    return min(1.0, max(0.0, position))


# {
#   責務: [EvaluatorSpec: 評価器の名前・version・指標・重みを1つの不変データとして保持する]
#   フィールド: [
#     name: 評価器名（例: heuristic_baseline）
#     version: 評価器のversion。式や重みを変えたら必ず変える
#     metrics: 評価に使う指標定義の列
#     weights: 指標名と重みの対の列。指標と過不足なく対応し、重みは0以上で合計が正
#   ]
#   処理: [
#     1: 名前とversionを検証する
#     2: 指標名の重複と空を検証する
#     3: 重みが指標と過不足なく対応するか検証する
#     4: 重みが有限で0以上、合計が正か検証する
#   ]
#   エラー: [ValueError: 名前・指標・重みのいずれかが不正な場合]
# }
@dataclass(frozen=True)
class EvaluatorSpec:
    name: str
    version: str
    metrics: tuple[MetricSpec, ...]
    weights: tuple[tuple[str, float], ...]

    # {
    #   責務: [__post_init__: 評価器定義の整合性（指標と重みの対応）を検証する]
    #   処理: [1: 名前とversionを検証する, 2: 指標が空でなく名前が重複しないか確認する, 3: 重みの名前が指標と一致するか確認する, 4: 重みの値と合計を検証する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 評価器定義に矛盾がある場合]
    # }
    def __post_init__(self) -> None:
        _require_text("評価器名", self.name)
        _require_text("評価器version", self.version)
        if not self.metrics:
            raise ValueError("評価器には1つ以上の指標が必要です")
        metric_names = [metric.name for metric in self.metrics]
        if len(set(metric_names)) != len(metric_names):
            raise ValueError("指標名が重複しています")
        weight_names = [name for name, _ in self.weights]
        if len(set(weight_names)) != len(weight_names):
            raise ValueError("重みの指標名が重複しています")
        if set(weight_names) != set(metric_names):
            raise ValueError("重みは指標と過不足なく対応する必要があります")
        total = 0.0
        for name, weight in self.weights:
            value = _finite_float(f"重み {name}", weight)
            if value < 0.0:
                raise ValueError(f"重み {name} は0以上である必要があります")
            total += value
        if total <= 0.0:
            raise ValueError("重みの合計は正である必要があります")


# {
#   責務: [evaluator_fingerprint: 評価器定義から変更検出用の指紋を作る]
#   処理: [1: 評価器定義を並び順の決まったJSONへ変換する, 2: UTF-8のSHA-256ハッシュを計算する]
#   引数: [spec: 指紋を作る評価器定義]
#   戻り値: [str: 64文字の16進SHA-256指紋]
# }
def evaluator_fingerprint(spec: EvaluatorSpec) -> str:
    payload = json.dumps(
        dataclasses.asdict(spec), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# {
#   責務: [CandidateEvaluation: 1候補の評価結果と、その由来（評価器名・version・指紋）を保持する]
#   フィールド: [
#     candidate_id: 候補の識別子
#     evaluator_name: 評価に使った評価器名
#     evaluator_version: 評価に使った評価器のversion
#     spec_fingerprint: 評価に使った評価器定義の指紋
#     score: 重み付き平均による総合点（0以上1以下、1が最良）
#     breakdown: 指標名と正規化後の点数の対の列（定義順）
#   ]
#   処理: [評価器の結果をそのまま保持する（生成は evaluate_candidate が行う）]
# }
@dataclass(frozen=True)
class CandidateEvaluation:
    candidate_id: str
    evaluator_name: str
    evaluator_version: str
    spec_fingerprint: str
    score: float
    breakdown: tuple[tuple[str, float], ...]


# {
#   責務: [evaluate_candidate: 1候補の生の指標値を評価器の重みで総合点へ変換する]
#   処理: [
#     1: 候補IDを検証する
#     2: 必要な指標が全て揃い、余分な指標が無いか確認する
#     3: 各指標を正規化する
#     4: 重み付き平均で総合点を求める
#     5: 由来情報と内訳を付けて結果を返す
#   ]
#   引数: [
#     spec: 使用する評価器定義
#     candidate_id: 候補の識別子
#     raw_values: 指標名から生の数値への対応
#   ]
#   戻り値: [CandidateEvaluation: 総合点・内訳・評価器の由来を含む結果]
#   エラー: [ValueError: 指標が不足・過剰、または値が不正な場合（既定値では補わない）]
# }
def evaluate_candidate(
    spec: EvaluatorSpec, candidate_id: str, raw_values: Mapping[str, object]
) -> CandidateEvaluation:
    _require_text("候補ID", candidate_id)
    expected = {metric.name for metric in spec.metrics}
    given = set(raw_values)
    missing = sorted(expected - given)
    extra = sorted(given - expected)
    if missing:
        raise ValueError(f"不足している指標があります: {missing}")
    if extra:
        raise ValueError(f"評価器が知らない指標があります: {extra}")

    weights = dict(spec.weights)
    breakdown: list[tuple[str, float]] = []
    weighted_total = 0.0
    for metric in spec.metrics:
        normalized = normalize_metric(raw_values[metric.name], metric)
        breakdown.append((metric.name, normalized))
        weighted_total += weights[metric.name] * normalized
    # 重みの合計は __post_init__ で正と検証済みなので、0除算にはならない
    score = weighted_total / sum(weights.values())
    return CandidateEvaluation(
        candidate_id=candidate_id,
        evaluator_name=spec.name,
        evaluator_version=spec.version,
        spec_fingerprint=evaluator_fingerprint(spec),
        score=score,
        breakdown=tuple(breakdown),
    )


# {
#   責務: [score_disagreement: 同一候補に対する複数評価器の点数の食い違い幅を求める]
#   処理: [1: 点数が1つ以上あるか確認する, 2: 各点数を有限数として検証する, 3: 最大値と最小値の差を返す]
#   引数: [scores: 評価器名から点数への対応]
#   戻り値: [float: 最大点と最小点の差（0以上。1評価器のみなら0）]
#   エラー: [ValueError: 点数が空、または有限数でない場合]
# }
def score_disagreement(scores: Mapping[str, float]) -> float:
    if not scores:
        raise ValueError("食い違いを求める点数が1つもありません")
    values = [_finite_float(f"点数 {name}", value) for name, value in scores.items()]
    return max(values) - min(values)


# {
#   責務: [is_uncertain: 評価器間の食い違いが判定の不確かさとして扱う閾値以上か判定する]
#   処理: [1: 閾値を0以上の有限数として検証する, 2: 食い違い幅が閾値以上か比較する]
#   引数: [disagreement: score_disagreementの結果, threshold: 不確かとみなす食い違いの閾値]
#   戻り値: [bool: 不確かとみなす場合True]
#   エラー: [ValueError: 閾値が負、または有限数でない場合]
# }
def is_uncertain(disagreement: float, threshold: float) -> bool:
    limit = _finite_float("閾値", threshold)
    if limit < 0.0:
        raise ValueError("閾値は0以上である必要があります")
    return _finite_float("食い違い幅", disagreement) >= limit


# {
#   責務: [_ranking_key: 候補評価を並べ替える決定的なキーを作る]
#   処理: [1: 点数を所定の桁数で丸める, 2: 丸めた点数を降順にし、同点は候補IDの昇順にする]
#   引数: [evaluation: 並べ替える候補評価]
#   戻り値: [tuple[float, str]: 昇順ソートに使うキー]
# }
def _ranking_key(evaluation: CandidateEvaluation) -> tuple[float, str]:
    return (-round(evaluation.score, SCORE_ROUND_DIGITS), evaluation.candidate_id)


# {
#   責務: [rank_candidates: 同一評価器の候補評価を決定的な順位に並べる]
#   処理: [
#     1: 候補IDが重複していないか確認する
#     2: 全候補が同じ評価器・version・指紋で評価されたか確認する
#     3: 丸めた点数の降順、同点は候補IDの昇順で並べる
#   ]
#   引数: [evaluations: 同一評価器で評価された候補の列]
#   戻り値: [tuple[CandidateEvaluation, ...]: 1位から順に並んだ列（空入力は空の列）]
#   エラー: [ValueError: 候補IDが重複する、または異なる評価器の結果が混在する場合]
# }
def rank_candidates(evaluations: Sequence[CandidateEvaluation]) -> tuple[CandidateEvaluation, ...]:
    if not evaluations:
        return ()
    ids = [evaluation.candidate_id for evaluation in evaluations]
    if len(set(ids)) != len(ids):
        raise ValueError("候補IDが重複しています")
    first = evaluations[0]
    origin = (first.evaluator_name, first.evaluator_version, first.spec_fingerprint)
    for evaluation in evaluations:
        if (
            evaluation.evaluator_name,
            evaluation.evaluator_version,
            evaluation.spec_fingerprint,
        ) != origin:
            raise ValueError("異なる評価器の結果を同じランキングに混ぜることはできません")
    return tuple(sorted(evaluations, key=_ranking_key))


# {
#   責務: [pairwise_ranking_accuracy: 予測点数の大小関係が参照順位と一致する割合を求める]
#   処理: [
#     1: 両列の長さが一致し2件以上あるか確認する
#     2: 参照点が異なる全ペアを列挙する
#     3: 予測の大小が一致するペアは1点、予測が同点のペアは0.5点、逆転したペアは0点として平均する
#   ]
#   引数: [predicted: 候補ごとの予測点数, reference: 同じ候補の参照点（GTや人手評価）]
#   戻り値: [float: 0以上1以下の順位一致率]
#   エラー: [ValueError: 長さが不一致、件数不足、または比較可能なペアが無い場合]
# }
def pairwise_ranking_accuracy(predicted: Sequence[float], reference: Sequence[float]) -> float:
    if len(predicted) != len(reference):
        raise ValueError("予測と参照の件数が一致しません")
    if len(predicted) < 2:
        raise ValueError("順位一致率には2件以上が必要です")
    credit = 0.0
    comparable = 0
    for left in range(len(reference)):
        for right in range(left + 1, len(reference)):
            ref_gap = reference[left] - reference[right]
            if ref_gap == 0:
                continue
            comparable += 1
            pred_gap = predicted[left] - predicted[right]
            if pred_gap == 0:
                credit += 0.5
            elif (pred_gap > 0) == (ref_gap > 0):
                credit += 1.0
    if comparable == 0:
        raise ValueError("参照点が全て同じため、順位一致率を計算できません")
    return credit / comparable


# {
#   責務: [top_k_inclusion_rate: 各サンプルの上位K件に正解候補が含まれる割合を求める]
#   処理: [
#     1: Kが1以上の整数で、サンプルが1件以上あるか確認する
#     2: 各サンプルの順位の先頭K件に正解候補が1件でもあるか判定する
#     3: 含まれたサンプルの割合を返す
#   ]
#   引数: [
#     samples: (順位付きの候補ID列, 正解候補IDの集合) の列
#     k: 上位何件を見るか
#   ]
#   戻り値: [float: 0以上1以下の包含率（k=1ならTop-1正解率）]
#   エラー: [ValueError: kが不正、サンプルが空の場合]
# }
def top_k_inclusion_rate(samples: Sequence[tuple[Sequence[str], Collection[str]]], k: int) -> float:
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("kは1以上の整数である必要があります")
    if not samples:
        raise ValueError("包含率の計算には1件以上のサンプルが必要です")
    included = 0
    for ranked_ids, good_ids in samples:
        if any(candidate_id in good_ids for candidate_id in list(ranked_ids)[:k]):
            included += 1
    return included / len(samples)


# {
#   責務: [is_ranker_adoptable: 新しいrankerの順位一致率が旧heuristicを下回らないか判定する]
#   処理: [1: 両方の率が0以上1以下の有限数か検証する, 2: 新しい率が基準以上か比較する]
#   引数: [candidate_accuracy: 新rankerの順位一致率, baseline_accuracy: 旧heuristicの順位一致率]
#   戻り値: [bool: 採用してよい（悪化していない）場合True]
#   エラー: [ValueError: 率が範囲外、または有限数でない場合]
# }
def is_ranker_adoptable(candidate_accuracy: float, baseline_accuracy: float) -> bool:
    for name, rate in (("新ranker", candidate_accuracy), ("基準", baseline_accuracy)):
        value = _finite_float(f"{name}の順位一致率", rate)
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name}の順位一致率は0以上1以下である必要があります")
    return candidate_accuracy >= baseline_accuracy


# {
#   責務: [CalibrationRecord: 評価器の校正結果を、version・指紋・対象preset付きで保存可能な形に保持する]
#   フィールド: [
#     evaluator_name: 校正した評価器名
#     evaluator_version: 校正した評価器のversion
#     spec_fingerprint: 校正した評価器定義の指紋
#     preset: 対象のobject/material preset名
#     ground_truth_source: 正解の出所（例: synthetic_gt / curated_human）
#     sample_count: 校正に使ったサンプル数（1以上）
#     pairwise_accuracy: 順位一致率（0以上1以下）
#     top1_rate: Top-1正解率（0以上1以下）
#     top_k: 包含率を見た上位件数K（1以上）
#     top_k_inclusion_rate: Top-K包含率（0以上1以下）
#   ]
#   処理: [1: 文字列フィールドが空でないか検証する, 2: 件数とKが1以上の整数か検証する, 3: 率が0以上1以下か検証する]
#   引数: []
#   戻り値: [なし]
#   エラー: [ValueError: 文字列・件数・率のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class CalibrationRecord:
    evaluator_name: str
    evaluator_version: str
    spec_fingerprint: str
    preset: str
    ground_truth_source: str
    sample_count: int
    pairwise_accuracy: float
    top1_rate: float
    top_k: int
    top_k_inclusion_rate: float

    # {
    #   責務: [__post_init__: 校正記録の値域と必須項目を検証する]
    #   処理: [1: 文字列項目を検証する, 2: 件数とKを検証する, 3: 各率を0以上1以下で検証する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 校正記録に不正な値がある場合]
    # }
    def __post_init__(self) -> None:
        for name, text in (
            ("評価器名", self.evaluator_name),
            ("評価器version", self.evaluator_version),
            ("指紋", self.spec_fingerprint),
            ("preset", self.preset),
            ("正解の出所", self.ground_truth_source),
        ):
            _require_text(name, text)
        for name, count in (("サンプル数", self.sample_count), ("K", self.top_k)):
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise ValueError(f"{name}は1以上の整数である必要があります")
        for name, rate in (
            ("順位一致率", self.pairwise_accuracy),
            ("Top-1正解率", self.top1_rate),
            ("Top-K包含率", self.top_k_inclusion_rate),
        ):
            value = _finite_float(name, rate)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name}は0以上1以下である必要があります")

    # {
    #   責務: [to_dict: 校正記録を保存用の辞書へ変換する]
    #   処理: [dataclassの全フィールドを名前付きの辞書にする]
    #   引数: []
    #   戻り値: [dict: フィールド名から値への辞書]
    # }
    def to_dict(self) -> dict:
        return dataclasses.asdict(self)
