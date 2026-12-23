"""モデル家族判定の署名ルール（tensor名とshapeの宣言データ）と、その純粋な評価関数。

ファイル・torch・safetensorsを読まず、与えられた「tensor名→shape」の対応だけを入力とする。
新しい家族は、ルールを registry へ登録するだけで追加できる（既存の判定関数は変更しない）。
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# 家族を判定できなかった時の値（安全側のfallback）
UNKNOWN_FAMILY = "unknown"
# 期待shapeの次元で「任意の大きさ」を表す値
ANY_DIM = None
# 適用種別を限定しないルールの値（全種別に適用する）
ALL_KINDS = None


# {
#   責務: [
#     SignatureClause: tensor名パターンと期待shapeの組を表す不変データ
#   ]
#   フィールド: [
#     key_pattern: tensor名に全体一致させる正規表現
#     expected_shape: 期待shape（各次元は正の整数、またはANY_DIM）
#   ]
#   補足: [
#     1つのclauseは「いずれかのtensor名が正規表現とshapeの両方を満たす」時に成立する
#     不正な正規表現・次元は生成時に拒否する
#   ]
# }
@dataclass(frozen=True)
class SignatureClause:
    """tensor名パターンと期待shapeの組を表す不変データ。"""

    key_pattern: str
    expected_shape: tuple[int | None, ...]

    # {
    #   責務: [
    #     __post_init__: 正規表現と期待shapeの形式を生成時に検証する
    #   ]
    #   処理: [
    #     1: key_patternが正規表現として解釈できるか確認する
    #     2: expected_shapeが空でなく、各次元が正の整数またはANY_DIMか確認する
    #   ]
    #   引数: []
    #   戻り値: [ None ]
    #   エラー: [ ValueError: 正規表現・shapeの形式が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        """生成時に不正な正規表現とshape形式を拒否する。"""
        try:
            re.compile(self.key_pattern)
        except re.error as error:
            raise ValueError(f"invalid key_pattern {self.key_pattern!r}: {error}") from error
        if not self.expected_shape:
            raise ValueError("expected_shape must not be empty.")
        for dimension in self.expected_shape:
            if dimension is ANY_DIM:
                continue
            if isinstance(dimension, bool) or not isinstance(dimension, int) or dimension <= 0:
                raise ValueError(
                    f"expected_shape dimension must be a positive int or None: {dimension!r}"
                )


# {
#   責務: [
#     SignatureRule: 家族1つ分の版付き署名ルールを表す不変データ
#   ]
#   フィールド: [
#     rule_id: ルールの一意な識別子
#     family: ルールが支持する家族の値（unknownは「認識したが非対応」の印）
#     version: 署名ルールの版（1以上）
#     clauses: 全てが成立した時に一致するclauseの列
#     kinds: 適用するモデル種別の集合（ALL_KINDSなら全種別に適用）
#     description: 人が読める説明（由来の表示に使う）
#   ]
#   補足: [
#     clausesは空にできない。空のルールは何にでも一致してしまうため拒否する
#   ]
# }
@dataclass(frozen=True)
class SignatureRule:
    """家族1つ分の版付き署名ルールを表す不変データ。"""

    rule_id: str
    family: str
    version: int
    clauses: tuple[SignatureClause, ...]
    kinds: frozenset[str] | None = ALL_KINDS
    description: str = ""

    # {
    #   責務: [
    #     __post_init__: ルールの識別子・版・clauseの形式を生成時に検証する
    #   ]
    #   処理: [
    #     1: rule_idとfamilyが空でないか確認する
    #     2: versionが1以上の整数か確認する
    #     3: clausesが空でなく、全てSignatureClauseか確認する
    #   ]
    #   引数: []
    #   戻り値: [ None ]
    #   エラー: [ ValueError: 識別子・版・clauseの形式が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        """生成時に不正なルール定義を拒否する。"""
        if not self.rule_id:
            raise ValueError("rule_id must not be empty.")
        if not self.family:
            raise ValueError(f"family must not be empty: rule {self.rule_id!r}")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError(f"version must be an int >= 1: rule {self.rule_id!r}")
        if not self.clauses:
            raise ValueError(f"clauses must not be empty: rule {self.rule_id!r}")
        for clause in self.clauses:
            if not isinstance(clause, SignatureClause):
                raise ValueError(f"clauses must contain SignatureClause: rule {self.rule_id!r}")


# {
#   責務: [
#     RuleMatch: 1つのルールが一致したことと、clauseごとの一致tensor名を表す不変データ
#   ]
#   フィールド: [
#     rule_id: 一致したルールの識別子
#     family: 一致したルールが支持する家族の値
#     version: 一致したルールの版
#     matched_keys: clauseの順に並んだ、一致したtensor名（決定的に最小の名前）
#   ]
# }
@dataclass(frozen=True)
class RuleMatch:
    """一致したルールとその由来（provenance）を表す不変データ。"""

    rule_id: str
    family: str
    version: int
    matched_keys: tuple[str, ...]


# {
#   責務: [
#     FamilyRuleResult: 署名ルールの評価結果（家族・理由・一致一覧）を表す不変データ
#   ]
#   フィールド: [
#     family: 解決後の家族の値（判定できなければunknown）
#     reason: 判定理由の説明文
#     matches: 一致したルールの一覧（登録順）
#   ]
# }
@dataclass(frozen=True)
class FamilyRuleResult:
    """署名ルールの評価結果を表す不変データ。"""

    family: str
    reason: str
    matches: tuple[RuleMatch, ...]


# {
#   責務: [
#     _valid_shape: shapeの値が正の整数だけからなるtupleかを確認して返す
#   ]
#   処理: [
#     1: list/tupleでなく空でない値はNoneを返す
#     2: boolや非整数・0以下の次元が含まれる場合はNoneを返す
#     3: 全次元が正の整数ならtupleにして返す
#   ]
#   引数: [
#     value: tensorのshapeとして与えられた値
#   ]
#   戻り値: [
#     shape: 検証済みのshape、不正ならNone
#   ]
# }
def _valid_shape(value: object) -> tuple[int, ...] | None:
    """shapeとして有効なら整数tupleを返し、不正ならNoneを返す。"""
    if not isinstance(value, (list, tuple)) or not value:
        return None
    for dimension in value:
        if isinstance(dimension, bool) or not isinstance(dimension, int) or dimension <= 0:
            return None
    return tuple(value)


# {
#   責務: [
#     _matching_key: clauseに一致するtensor名のうち決定的に最小の名前を返す
#   ]
#   処理: [
#     1: tensor名を昇順に並べて走査する
#     2: 正規表現へ全体一致し、shapeの階数と各次元が期待値に合うか確認する
#     3: 最初に一致したtensor名を返す
#   ]
#   引数: [
#     clause: 照合する署名clause
#     shapes: tensor名からshapeへの対応
#   ]
#   戻り値: [
#     key: 一致したtensor名、無ければNone
#   ]
# }
def _matching_key(clause: SignatureClause, shapes: Mapping[str, object]) -> str | None:
    """clauseに一致する最小のtensor名を返す。"""
    pattern = re.compile(clause.key_pattern)
    for name in sorted(name for name in shapes if isinstance(name, str)):
        if pattern.fullmatch(name) is None:
            continue
        shape = _valid_shape(shapes[name])
        if shape is None or len(shape) != len(clause.expected_shape):
            continue
        if all(
            expected is ANY_DIM or expected == actual
            for expected, actual in zip(clause.expected_shape, shape, strict=True)
        ):
            return name
    return None


# {
#   責務: [
#     match_rule: 1つのルールが全clauseに一致するかを判定する
#   ]
#   処理: [
#     1: 各clauseについて一致するtensor名を探す
#     2: どれか1つでも一致しないclauseがあればNoneを返す
#     3: 全clauseが一致すればRuleMatchを作る
#   ]
#   引数: [
#     rule: 判定する署名ルール
#     shapes: tensor名からshapeへの対応
#   ]
#   戻り値: [
#     match: 一致した場合のRuleMatch、一致しなければNone
#   ]
# }
def match_rule(rule: SignatureRule, shapes: Mapping[str, object]) -> RuleMatch | None:
    """ルールの全clauseが一致する場合だけRuleMatchを返す。"""
    matched_keys: list[str] = []
    for clause in rule.clauses:
        key = _matching_key(clause, shapes)
        if key is None:
            return None
        matched_keys.append(key)
    return RuleMatch(
        rule_id=rule.rule_id,
        family=rule.family,
        version=rule.version,
        matched_keys=tuple(matched_keys),
    )


# {
#   責務: [
#     resolve_rule_matches: 一致したルールの一覧を1つの家族判定結果へ解決する
#   ]
#   処理: [
#     1: 一致が無ければunknownにする（未登録・変換済み・量子化済みの変種の安全なfallback）
#     2: 家族が2種類以上なら競合としてunknownにする
#     3: 家族がunknownだけなら「認識したが非対応」として返す
#     4: 単一の家族なら一致ルールの由来を並べて返す
#   ]
#   引数: [
#     matches: 一致したルールの一覧（登録順）
#   ]
#   戻り値: [
#     result: 解決後の家族・理由・一致一覧
#   ]
# }
def resolve_rule_matches(matches: Sequence[RuleMatch]) -> FamilyRuleResult:
    """一致したルールを競合解決し、家族判定結果を返す。"""
    if not matches:
        return FamilyRuleResult(
            family=UNKNOWN_FAMILY,
            reason="No registered signature rule matched; the variant is treated as unknown.",
            matches=(),
        )
    families = sorted({match.family for match in matches})
    details = ", ".join(f"{match.rule_id} v{match.version}" for match in matches)
    if len(families) > 1:
        conflict = ", ".join(f"{match.rule_id} -> {match.family}" for match in matches)
        return FamilyRuleResult(
            family=UNKNOWN_FAMILY,
            reason=f"Conflicting signature rules: {conflict}.",
            matches=tuple(matches),
        )
    if families == [UNKNOWN_FAMILY]:
        return FamilyRuleResult(
            family=UNKNOWN_FAMILY,
            reason=f"Recognized unsupported signature: {details}.",
            matches=tuple(matches),
        )
    return FamilyRuleResult(
        family=families[0],
        reason=f"Matched {details}.",
        matches=tuple(matches),
    )


# {
#   責務: [
#     SignatureRuleRegistry: 署名ルールの登録と、種別に応じた評価を管理する
#   ]
#   フィールド: [
#     _rules: 登録順に保持する署名ルールの一覧
#   ]
#   処理: [
#     1: 登録時にrule_idの重複を拒否する
#     2: 評価時に種別が適用対象のルールだけを登録順に照合する
#     3: 一致結果をresolve_rule_matchesで家族判定へ解決する
#   ]
#   補足: [
#     本モジュールは標準ルールを持たない。家族の追加はregisterで行い、判定関数を編集しない
#   ]
# }
class SignatureRuleRegistry:
    """署名ルールを登録順に保持し、tensor shapeから家族を判定するregistry。"""

    # {
    #   責務: [
    #     __init__: 初期ルールを登録したregistryを作る
    #   ]
    #   処理: [
    #     1: 空のルール一覧を作る
    #     2: 引数の各ルールをregisterで登録する
    #   ]
    #   引数: [
    #     rules: 初期登録するSignatureRuleの列
    #   ]
    #   戻り値: [ None ]
    #   エラー: [ ValueError: rule_idが重複している場合 ]
    # }
    def __init__(self, rules: Sequence[SignatureRule] = ()) -> None:
        """初期ルールを登録順に登録する。"""
        self._rules: list[SignatureRule] = []
        for rule in rules:
            self.register(rule)

    # {
    #   責務: [
    #     rule_ids: 登録済みルールの識別子一覧を返す
    #   ]
    #   処理: [
    #     1: 登録順にrule_idを集める
    #   ]
    #   引数: []
    #   戻り値: [
    #     ids: rule_idのタプル（登録順）
    #   ]
    # }
    @property
    def rule_ids(self) -> tuple[str, ...]:
        """登録済みルールの識別子を登録順に返す。"""
        return tuple(rule.rule_id for rule in self._rules)

    # {
    #   責務: [
    #     register: ルールを重複確認のうえ末尾に登録する
    #   ]
    #   処理: [
    #     1: rule_idが既存と重複しないことを確認する
    #     2: ルールを末尾へ追加する
    #   ]
    #   引数: [
    #     rule: 登録するSignatureRule
    #   ]
    #   戻り値: [ None ]
    #   エラー: [ ValueError: rule_idが既存と重複している場合 ]
    # }
    def register(self, rule: SignatureRule) -> None:
        """ルールを末尾に登録する。"""
        if rule.rule_id in self.rule_ids:
            raise ValueError(f"rule_id {rule.rule_id!r} is already registered.")
        self._rules.append(rule)

    # {
    #   責務: [
    #     evaluate: 指定種別に適用されるルールを照合し、家族判定結果を返す
    #   ]
    #   処理: [
    #     1: shapesがNoneなら空の対応として扱う
    #     2: 種別が適用対象のルールを登録順に選ぶ
    #     3: 各ルールをmatch_ruleで照合する
    #     4: 一致一覧をresolve_rule_matchesで解決する
    #   ]
    #   引数: [
    #     shapes: tensor名からshapeへの対応（Noneなら空）
    #     kind: 判定対象のモデル種別の値
    #   ]
    #   戻り値: [
    #     result: 解決後の家族・理由・一致一覧
    #   ]
    # }
    def evaluate(self, shapes: Mapping[str, object] | None, kind: str) -> FamilyRuleResult:
        """tensor shapeから家族を判定し、理由付きの結果を返す。"""
        shape_map: Mapping[str, object] = {} if shapes is None else shapes
        matches: list[RuleMatch] = []
        for rule in self._rules:
            if rule.kinds is not None and kind not in rule.kinds:
                continue
            match = match_rule(rule, shape_map)
            if match is not None:
                matches.append(match)
        return resolve_rule_matches(matches)
