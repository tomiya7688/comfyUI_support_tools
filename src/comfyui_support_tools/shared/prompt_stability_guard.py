from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

# 内容モード（SFW / NSFW の品質安定化profileの切替キー）
CONTENT_MODES: tuple[str, ...] = ("sfw", "nsfw")
# 重大度の許容値（低い順）
SEVERITIES: tuple[str, ...] = ("low", "medium", "high")
# 全体リスクの許容値（低い順）
RISK_LEVELS: tuple[str, ...] = ("low", "medium", "high", "extreme")
# 調整提案の操作の許容値
ADJUSTMENT_ACTIONS: tuple[str, ...] = (
    "remove_duplicate",
    "remove_contradiction_term",
    "clamp_weight",
    "review_tags",
)
# タグ数の目安（これを超えると項目の多さを指摘する）
MAX_TAG_COUNT = 40
# 人物指定の合計の上限（超えると複数人物の破綻を指摘する）
MAX_CHARACTER_COUNT = 3
# 重み付けの上限（超える強調は指摘し、上限値への縮小を提案する）
MAX_SAFE_WEIGHT = 1.5
# 括弧1段あたりの重み倍率（A1111系の慣習）
_PAREN_STEP = 1.1
# 細部指定タグの同時指定数がこの値以上なら過積載とみなす
DETAIL_OVERLOAD_THRESHOLD = 3
# 視点・構図タグの同時指定数がこの値以上なら構図の競合とみなす
COMPOSITION_CONFLICT_THRESHOLD = 2

# 矛盾しやすい正規化済みタグの組み合わせ
CONTRADICTION_PAIRS: tuple[tuple[str, str], ...] = (
    ("standing", "sitting"),
    ("standing", "lying"),
    ("sitting", "lying"),
    ("day", "night"),
    ("daytime", "night"),
    ("open eyes", "closed eyes"),
    ("long hair", "short hair"),
    ("smile", "frown"),
    ("indoors", "outdoors"),
    ("white background", "black background"),
    ("happy", "sad"),
)
# 細部指定として過積載の対象になりやすい正規化済みタグ
DETAIL_TAGS: frozenset[str] = frozenset(
    {
        "hands",
        "detailed hands",
        "fingers",
        "detailed fingers",
        "face",
        "detailed face",
        "detailed eyes",
        "full body",
        "detailed background",
        "intricate background",
        "complex background",
    }
)
# 視点・構図の正規化済みタグ（同時指定すると互いに競合しやすい）
COMPOSITION_VIEW_TAGS: frozenset[str] = frozenset(
    {
        "from above",
        "from below",
        "bird's eye view",
        "worm's eye view",
        "dutch angle",
        "extreme perspective",
    }
)
# 人物指定（例: 1girl, 2boys, 3people）。先頭の数を人数として読む
_CHARACTER_PATTERN = re.compile(r"^(\d+)\+?\s*(girls?|boys?|women|men|people|persons?|others?)$")
# 明示的な重み指定（例: a:1.3）
_EXPLICIT_WEIGHT_PATTERN = re.compile(r"^(.*):\s*(\d+(?:\.\d+)?)$", re.DOTALL)


# {
# 責務: [ PromptToken: プロンプトを区切った1タグと、その正規化結果および重みを保持する不変の値 ]
# フィールド: [ index: 解析後の先頭からの位置（0始まり）, raw: 元の文字列（調整しない場合にそのまま使う）, core: 括弧・重み指定を除いたタグ本文, text: 小文字化・アンダースコア置換・空白正規化したタグ本文, weight: 実効の重み（明示指定があればその値、無ければ括弧・角括弧の段数から算出） ]
# }
@dataclass(frozen=True)
class PromptToken:
    index: int
    raw: str
    core: str
    text: str
    weight: float


# {
# 責務: [ RiskFinding: 検出された破綻しやすい要素1件と、その根拠を保持する不変の値 ]
# フィールド: [ rule_id: 検出ルールの識別子, category: 要素の分類（redundancy/conflict/weight/composition/density）, severity: 重大度（low/medium/high）, message: 検出内容の日本語説明, evidence: 根拠となる事実の日本語の一覧, token_indices: 対象タグの位置の一覧 ]
# }
@dataclass(frozen=True)
class RiskFinding:
    rule_id: str
    category: str
    severity: str
    message: str
    evidence: tuple[str, ...]
    token_indices: tuple[int, ...]


# {
# 責務: [ SuggestedAdjustment: 検出結果に基づく調整の提案1件を保持する不変の値 ]
# フィールド: [ action: 調整の操作（remove_duplicate/remove_contradiction_term/clamp_weight/review_tags）, token_indices: 対象タグの位置の一覧, requires_confirmation: ユーザーの確認が必要かどうか, description: 提案内容の日本語説明, replacement_raw: clamp_weightのときの置換後の文字列、それ以外はNone ]
# }
@dataclass(frozen=True)
class SuggestedAdjustment:
    action: str
    token_indices: tuple[int, ...]
    requires_confirmation: bool
    description: str
    replacement_raw: str | None


# {
# 責務: [ PromptRiskReport: 1つのプロンプトの破綻リスク解析結果（全体リスク・項目・調整提案）を保持する不変の値 ]
# フィールド: [ content_mode: 解析時の内容モード（sfw/nsfw）, overall_risk: 全体リスク（low/medium/high/extreme）, token_count: 解析したタグ数, findings: 検出された項目の一覧（根拠つき）, suggested_adjustments: 調整の提案の一覧 ]
# }
@dataclass(frozen=True)
class PromptRiskReport:
    content_mode: str
    overall_risk: str
    token_count: int
    findings: tuple[RiskFinding, ...]
    suggested_adjustments: tuple[SuggestedAdjustment, ...]


# {
# 責務: [ _is_single_wrapped: 文字列全体が1組の括弧で囲まれているかを判定する ]
# 処理: [ 1: 先頭と末尾の括弧を確認する, 2: 深さを数え、途中で深さが0に戻らないかを確認する ]
# 引数: [ body: 判定する文字列, open_ch: 開き括弧, close_ch: 閉じ括弧 ]
# 戻り値: [ bool: 1組の括弧で全体が囲まれていればTrue ]
# }
def _is_single_wrapped(body: str, open_ch: str, close_ch: str) -> bool:
    if not (body.startswith(open_ch) and body.endswith(close_ch)):
        return False
    depth = 0
    for i, ch in enumerate(body):
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            # 途中で囲みが閉じるなら、全体は1組の括弧ではない（例: "(a)(b)"）
            if depth == 0 and i != len(body) - 1:
                return False
    return depth == 0


# {
# 責務: [ _split_top_level: プロンプトを括弧の外側のカンマで区切り、空でない生のタグ文字列の一覧を返す ]
# 処理: [ 1: 括弧の深さを数えながら1文字ずつ走査する, 2: 深さ0のカンマで区切る, 3: 前後の空白を除き、空の要素を除く ]
# 引数: [ prompt: 区切る前のプロンプト文字列 ]
# 戻り値: [ list[str]: 生のタグ文字列の一覧（出現順） ]
# }
def _split_top_level(prompt: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in prompt:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


# {
# 責務: [ _split_weight: 1タグの括弧・角括弧と重み指定を外し、本文と実効の重みを求める ]
# 処理: [ 1: 全体を囲む丸括弧と角括弧を1段ずつ外して段数を数える, 2: 末尾の「:数値」を明示的な重みとして読む, 3: 明示指定が無ければ丸括弧は1.1倍、角括弧は1/1.1倍として重みを算出する ]
# 引数: [ raw: 生のタグ文字列 ]
# 戻り値: [ tuple[str, float]: 本文と実効の重み（小数4桁に丸めた値） ]
# 補足: [ 明示的な重み指定がある場合は、外側の括弧による段数を無視する ]
# }
def _split_weight(raw: str) -> tuple[str, float]:
    body = raw.strip()
    paren_depth = 0
    bracket_depth = 0
    while True:
        if _is_single_wrapped(body, "(", ")"):
            paren_depth += 1
            body = body[1:-1].strip()
        elif _is_single_wrapped(body, "[", "]"):
            bracket_depth += 1
            body = body[1:-1].strip()
        else:
            break
    explicit = _EXPLICIT_WEIGHT_PATTERN.match(body)
    if explicit:
        return explicit.group(1).strip(), round(float(explicit.group(2)), 4)
    weight = _PAREN_STEP**paren_depth / _PAREN_STEP**bracket_depth
    return body, round(weight, 4)


# {
# 責務: [ _normalize_text: タグ本文を比較用に正規化する ]
# 処理: [ 1: 小文字化する, 2: アンダースコアを空白へ置換する, 3: 連続する空白を1つにまとめて前後を除く ]
# 引数: [ core: 括弧と重み指定を除いたタグ本文 ]
# 戻り値: [ str: 正規化済みのタグ本文 ]
# }
def _normalize_text(core: str) -> str:
    return " ".join(core.lower().replace("_", " ").split())


# {
# 責務: [ parse_prompt: プロンプトをタグの列へ分解し、各タグの本文と重みを決定的に求める ]
# 処理: [ 1: 括弧の外側のカンマで区切る, 2: 各タグの重みと本文を求める, 3: 本文が空のタグを除き、位置を振り直す ]
# 引数: [ prompt: 解析するプロンプト文字列 ]
# 戻り値: [ tuple[PromptToken, ...]: 出現順のタグ一覧 ]
# エラー: [ ValueError: promptが文字列でない場合 ]
# 補足: [ 空の要素（"()" や空白だけのタグ）は解析結果から除かれるため、build_adjusted_promptの出力からも除かれる ]
# }
def parse_prompt(prompt: str) -> tuple[PromptToken, ...]:
    if not isinstance(prompt, str):
        raise ValueError("promptは文字列で指定してください")
    tokens: list[PromptToken] = []
    for raw in _split_top_level(prompt):
        core, weight = _split_weight(raw)
        text = _normalize_text(core)
        if not text:
            continue
        tokens.append(PromptToken(index=len(tokens), raw=raw, core=core, text=text, weight=weight))
    return tuple(tokens)


# {
# 責務: [ _positions_by_text: 正規化済みタグごとに出現位置の一覧を出現順に作る ]
# 処理: [ 1: タグを順に走査する, 2: 正規化済み本文ごとに位置を追加する ]
# 引数: [ tokens: 解析済みのタグ一覧 ]
# 戻り値: [ dict[str, list[int]]: 正規化済み本文から位置の一覧への対応（挿入順は出現順） ]
# }
def _positions_by_text(tokens: Sequence[PromptToken]) -> dict[str, list[int]]:
    positions: dict[str, list[int]] = {}
    for token in tokens:
        positions.setdefault(token.text, []).append(token.index)
    return positions


# {
# 責務: [ _check_duplicates: 同じタグが複数回現れる項目を検出し、2回目以降の削除を提案する ]
# 処理: [ 1: 正規化済み本文ごとに出現位置を集める, 2: 2回以上出現するタグの2回目以降を対象にする, 3: 検出項目と削除提案を作り、対象位置を使用済みにする ]
# 引数: [ tokens: 解析済みのタグ一覧, consumed: 既に調整提案の対象になった位置の集合（この関数が更新する） ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案 ]
# 副作用: [ consumedへ削除対象の位置を追加する ]
# }
def _check_duplicates(
    tokens: Sequence[PromptToken], consumed: set[int]
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    findings: list[RiskFinding] = []
    adjustments: list[SuggestedAdjustment] = []
    for text, indices in _positions_by_text(tokens).items():
        if len(indices) < 2:
            continue
        later = tuple(indices[1:])
        findings.append(
            RiskFinding(
                rule_id="duplicate_tag",
                category="redundancy",
                severity="low",
                message="同じタグが重複しており、重みが実質的に強くなっています",
                evidence=(f"'{text}' が {len(indices)} 回出現しています",),
                token_indices=tuple(indices),
            )
        )
        adjustments.append(
            SuggestedAdjustment(
                action="remove_duplicate",
                token_indices=later,
                requires_confirmation=False,
                description=f"2回目以降の '{text}' を削除する",
                replacement_raw=None,
            )
        )
        consumed.update(later)
    return findings, adjustments


# {
# 責務: [ _check_contradictions: 矛盾しやすいタグの組み合わせが同時に指定されている項目を検出し、後から出現した側の削除を提案する ]
# 処理: [ 1: 矛盾組の両方が出現するかを確認する, 2: 後から出現した側を特定する, 3: 検出項目を作り、対象が未使用なら確認付きの削除提案を作る ]
# 引数: [ tokens: 解析済みのタグ一覧, consumed: 既に調整提案の対象になった位置の集合（この関数が更新する） ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案 ]
# 副作用: [ consumedへ削除対象の位置を追加する ]
# 補足: [ どちらを残すかは意図に関わるため、提案は確認必須とする ]
# }
def _check_contradictions(
    tokens: Sequence[PromptToken], consumed: set[int]
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    findings: list[RiskFinding] = []
    adjustments: list[SuggestedAdjustment] = []
    positions = _positions_by_text(tokens)
    for first, second in CONTRADICTION_PAIRS:
        if first not in positions or second not in positions:
            continue
        # 後から出現した側を削除候補にする
        if positions[first][0] > positions[second][0]:
            later_text, earlier_text = first, second
        else:
            later_text, earlier_text = second, first
        later = tuple(positions[later_text])
        findings.append(
            RiskFinding(
                rule_id="contradictory_tags",
                category="conflict",
                severity="high",
                message="互いに矛盾するタグが同時に指定されており、生成結果が不安定になりやすくなっています",
                evidence=(f"'{earlier_text}' と '{later_text}' が同時に指定されています",),
                token_indices=tuple(sorted(positions[first] + positions[second])),
            )
        )
        if consumed.isdisjoint(later):
            adjustments.append(
                SuggestedAdjustment(
                    action="remove_contradiction_term",
                    token_indices=later,
                    requires_confirmation=True,
                    description=f"後から出現した '{later_text}' の削除を検討する",
                    replacement_raw=None,
                )
            )
            consumed.update(later)
    return findings, adjustments


# {
# 責務: [ _check_excessive_weights: 上限を超える重み付けのタグを検出し、上限値への縮小を提案する ]
# 処理: [ 1: 各タグの重みを上限と比べる, 2: 超えるタグを検出項目にする, 3: 未使用のタグなら本文を使った縮小後の文字列を提案する ]
# 引数: [ tokens: 解析済みのタグ一覧, consumed: 既に調整提案の対象になった位置の集合（この関数が更新する） ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案 ]
# 副作用: [ consumedへ縮小対象の位置を追加する ]
# }
def _check_excessive_weights(
    tokens: Sequence[PromptToken], consumed: set[int]
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    findings: list[RiskFinding] = []
    adjustments: list[SuggestedAdjustment] = []
    for token in tokens:
        if token.weight <= MAX_SAFE_WEIGHT:
            continue
        findings.append(
            RiskFinding(
                rule_id="excessive_weight",
                category="weight",
                severity="medium",
                message="重み付けが強すぎ、そのタグが画面を過度に支配しやすくなっています",
                evidence=(
                    f"'{token.core}' の重み {token.weight} が上限 {MAX_SAFE_WEIGHT} を超えています",
                ),
                token_indices=(token.index,),
            )
        )
        # 別の調整と位置が重ならないよう、未使用の場合だけ提案する
        if token.index not in consumed:
            adjustments.append(
                SuggestedAdjustment(
                    action="clamp_weight",
                    token_indices=(token.index,),
                    requires_confirmation=True,
                    description=f"'{token.core}' の重みを上限 {MAX_SAFE_WEIGHT} へ下げる",
                    replacement_raw=f"({token.core}:{MAX_SAFE_WEIGHT})",
                )
            )
            consumed.add(token.index)
    return findings, adjustments


# {
# 責務: [ _check_character_count: 人物指定の合計が上限を超える項目を検出し、人物指定の見直しを提案する ]
# 処理: [ 1: 人物指定に一致するタグの先頭の数を合計する, 2: 合計が上限を超えるかを確認する, 3: 超える場合に検出項目と確認必須の見直し提案を作る ]
# 引数: [ tokens: 解析済みのタグ一覧 ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案（上限以内なら空） ]
# }
def _check_character_count(
    tokens: Sequence[PromptToken],
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    total = 0
    matched: list[int] = []
    for token in tokens:
        match = _CHARACTER_PATTERN.match(token.text)
        if match:
            total += int(match.group(1))
            matched.append(token.index)
    if total <= MAX_CHARACTER_COUNT:
        return [], []
    finding = RiskFinding(
        rule_id="too_many_characters",
        category="composition",
        severity="medium",
        message="人物指定の合計が多く、複数人物の破綻が起きやすくなっています",
        evidence=(f"人物指定の合計は {total} 人です（上限 {MAX_CHARACTER_COUNT} 人）",),
        token_indices=tuple(matched),
    )
    adjustment = SuggestedAdjustment(
        action="review_tags",
        token_indices=tuple(matched),
        requires_confirmation=True,
        description="人物数を減らすか、人物ごとの指定を整理する",
        replacement_raw=None,
    )
    return [finding], [adjustment]


# {
# 責務: [ _check_detail_overload: 細部指定タグの過積載を検出し、優先度の見直しを提案する ]
# 処理: [ 1: 細部指定タグの出現位置を集める, 2: 同時指定数が閾値以上かを確認する, 3: 閾値以上なら検出項目と確認必須の見直し提案を作る ]
# 引数: [ tokens: 解析済みのタグ一覧 ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案（閾値未満なら空） ]
# }
def _check_detail_overload(
    tokens: Sequence[PromptToken],
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    matched = tuple(token.index for token in tokens if token.text in DETAIL_TAGS)
    if len(matched) < DETAIL_OVERLOAD_THRESHOLD:
        return [], []
    finding = RiskFinding(
        rule_id="detail_overload",
        category="density",
        severity="medium",
        message="手・顔・全身・背景などの細部を同時に強く要求しており、破綻しやすくなっています",
        evidence=(
            f"細部指定が {len(matched)} 件同時に指定されています（閾値 {DETAIL_OVERLOAD_THRESHOLD} 件）",
        ),
        token_indices=matched,
    )
    adjustment = SuggestedAdjustment(
        action="review_tags",
        token_indices=matched,
        requires_confirmation=True,
        description="重要度の低い細部指定を減らす",
        replacement_raw=None,
    )
    return [finding], [adjustment]


# {
# 責務: [ _check_composition_conflict: 視点・構図の指定が同時に複数ある項目を検出し、どれを残すかの見直しを提案する ]
# 処理: [ 1: 視点・構図タグの出現位置を集める, 2: 同時指定数が閾値以上かを確認する, 3: 閾値以上なら検出項目と確認必須の見直し提案を作る ]
# 引数: [ tokens: 解析済みのタグ一覧 ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案（閾値未満なら空） ]
# }
def _check_composition_conflict(
    tokens: Sequence[PromptToken],
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    matched = tuple(token.index for token in tokens if token.text in COMPOSITION_VIEW_TAGS)
    if len(matched) < COMPOSITION_CONFLICT_THRESHOLD:
        return [], []
    finding = RiskFinding(
        rule_id="composition_conflict",
        category="composition",
        severity="medium",
        message="視点・構図の指定が複数あり、互いに競合しやすくなっています",
        evidence=(f"視点・構図の指定が {len(matched)} 件同時に指定されています",),
        token_indices=matched,
    )
    adjustment = SuggestedAdjustment(
        action="review_tags",
        token_indices=matched,
        requires_confirmation=True,
        description="視点・構図の指定を1つに絞るか、優先するものを決める",
        replacement_raw=None,
    )
    return [finding], [adjustment]


# {
# 責務: [ _check_tag_density: タグ数が目安を超える項目を検出し、タグの整理を提案する ]
# 処理: [ 1: タグ数を目安と比べる, 2: 超える場合に検出項目と確認必須の整理提案を作る ]
# 引数: [ tokens: 解析済みのタグ一覧 ]
# 戻り値: [ tuple[list[RiskFinding], list[SuggestedAdjustment]]: 検出項目と調整提案（目安以内なら空） ]
# }
def _check_tag_density(
    tokens: Sequence[PromptToken],
) -> tuple[list[RiskFinding], list[SuggestedAdjustment]]:
    if len(tokens) <= MAX_TAG_COUNT:
        return [], []
    finding = RiskFinding(
        rule_id="tag_density",
        category="density",
        severity="low",
        message="制約の数が多く、同時に満たすことが難しくなっています",
        evidence=(f"タグ数は {len(tokens)} 件です（目安 {MAX_TAG_COUNT} 件）",),
        token_indices=(),
    )
    adjustment = SuggestedAdjustment(
        action="review_tags",
        token_indices=(),
        requires_confirmation=True,
        description="重要度の低いタグを減らす候補を確認する",
        replacement_raw=None,
    )
    return [finding], [adjustment]


# {
# 責務: [ _overall_risk: 検出項目から全体リスクを決定的に求める ]
# 処理: [ 1: 項目がなければlowとする, 2: highの項目が2件以上ならextremeとする, 3: それ以外は最大の重大度を全体リスクとする ]
# 引数: [ findings: 検出項目の一覧 ]
# 戻り値: [ str: 全体リスク（low/medium/high/extreme） ]
# }
def _overall_risk(findings: Sequence[RiskFinding]) -> str:
    if not findings:
        return "low"
    high_count = sum(1 for finding in findings if finding.severity == "high")
    if high_count >= 2:
        return "extreme"
    worst = max(SEVERITIES.index(finding.severity) for finding in findings)
    return SEVERITIES[worst]


# {
# 責務: [ analyze_prompt_risk: プロンプトを解析し、破綻しやすい要素の根拠つき検出結果と調整提案を返す ]
# 処理: [ 1: プロンプトと内容モードを検証する, 2: タグへ分解する, 3: 重複・矛盾・過剰な重み・人物数・細部過積載・構図競合・タグ数の各ルールで項目と提案を集める, 4: 最大の重大度から全体リスクを決める ]
# 引数: [ prompt: 解析するプロンプト文字列, content_mode: 内容モード（"sfw" または "nsfw"） ]
# 戻り値: [ PromptRiskReport: 全体リスク、項目（根拠つき）、調整提案を含む解析結果 ]
# エラー: [ ValueError: promptが文字列でない、またはcontent_modeが許容値でない場合 ]
# 副作用: [ なし（同じ入力には常に同じ結果を返す） ]
# 補足: [ SFW/NSFWの違いは本段階では報告に記録するだけで、検出ルールと閾値は共通。モデル固有の閾値と内容モード別の分岐は後続段階で扱う ]
# }
def analyze_prompt_risk(prompt: str, content_mode: str) -> PromptRiskReport:
    if not isinstance(prompt, str):
        raise ValueError("promptは文字列で指定してください")
    if content_mode not in CONTENT_MODES:
        raise ValueError(
            f"content_modeは{'/'.join(CONTENT_MODES)}のいずれかで指定してください: {content_mode}"
        )
    tokens = parse_prompt(prompt)
    # 既に調整提案の対象になった位置。1タグに複数の調整が重ならないようにする
    consumed: set[int] = set()
    rule_results = [
        _check_duplicates(tokens, consumed),
        _check_contradictions(tokens, consumed),
        _check_excessive_weights(tokens, consumed),
        _check_character_count(tokens),
        _check_detail_overload(tokens),
        _check_composition_conflict(tokens),
        _check_tag_density(tokens),
    ]
    findings: list[RiskFinding] = []
    adjustments: list[SuggestedAdjustment] = []
    for rule_findings, rule_adjustments in rule_results:
        findings.extend(rule_findings)
        adjustments.extend(rule_adjustments)
    return PromptRiskReport(
        content_mode=content_mode,
        overall_risk=_overall_risk(findings),
        token_count=len(tokens),
        findings=tuple(findings),
        suggested_adjustments=tuple(adjustments),
    )


# {
# 責務: [ build_adjusted_prompt: 採用された調整提案をプロンプトへ適用し、調整後の文字列を返す ]
# 処理: [ 1: プロンプトをタグへ分解する, 2: 各提案の位置が範囲内で重複していないかを確認する, 3: 削除と重み置換を適用し、残ったタグを出現順に連結する ]
# 引数: [ prompt: 調整前のプロンプト文字列, adjustments: 呼び出し側が採用した調整提案の一覧（未採用のものは含めない） ]
# 戻り値: [ str: 調整後のプロンプト文字列（タグは ", " で連結する） ]
# エラー: [ ValueError: 位置が範囲外、同じタグへの調整が重複、または操作・置換値が不正な場合 ]
# 副作用: [ なし ]
# 補足: [ review_tagsは確認用の提案のため文字列を変えない。調整しないタグは元の文字列を保つ ]
# }
def build_adjusted_prompt(prompt: str, adjustments: Sequence[SuggestedAdjustment]) -> str:
    tokens = parse_prompt(prompt)
    count = len(tokens)
    touched: set[int] = set()
    dropped: set[int] = set()
    replaced: dict[int, str] = {}
    for adjustment in adjustments:
        if adjustment.action not in ADJUSTMENT_ACTIONS:
            raise ValueError(f"未知の調整操作です: {adjustment.action}")
        if adjustment.action == "review_tags":
            continue
        for index in adjustment.token_indices:
            if not 0 <= index < count:
                raise ValueError(f"調整対象のタグ位置が範囲外です: {index}")
            if index in touched:
                raise ValueError(f"同じタグへの調整が重複しています: {index}")
            touched.add(index)
        if adjustment.action == "clamp_weight":
            if len(adjustment.token_indices) != 1 or adjustment.replacement_raw is None:
                raise ValueError("clamp_weightには1つの位置と置換後の文字列が必要です")
            replaced[adjustment.token_indices[0]] = adjustment.replacement_raw
        else:
            dropped.update(adjustment.token_indices)
    kept = [
        replaced.get(index, tokens[index].raw) for index in range(count) if index not in dropped
    ]
    return ", ".join(kept)
