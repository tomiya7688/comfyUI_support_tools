from __future__ import annotations

import re

from comfyui_support_tools.shared.contracts.body_retouch_intent import (
    BodyRetouchIntent,
    BodyRetouchOperation,
    BodyRetouchParseResult,
    BodyRetouchStrength,
    BodyRetouchTarget,
)

# 節の区切り文字。読点・句点・改行などで指示を節へ分ける。
_CLAUSE_SEPARATOR_PATTERN = re.compile(r"[、。，,\n；;]+")

# 日本語の部位キーワードと、内部の部位グループの対応。長さ/太さは操作で決める。
_TARGET_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("肩幅", "shoulder_width"),
    ("身長", "height"),
    ("背", "height"),
    ("骨格", "body_frame"),
    ("体格", "body_frame"),
    ("フレーム", "body_frame"),
    ("胸", "chest_volume"),
    ("バスト", "chest_volume"),
    ("ウエスト", "waist_width"),
    ("手", "hand"),
    ("足", "leg"),
    ("脚", "leg"),
    ("腕", "arm"),
)

# 対応していない複合部位。「背」「足」「手」の部分一致で誤変換されるため、単独キーワードより先に判定して未解決にする。
_UNSUPPORTED_PART_KEYWORDS: tuple[str, ...] = ("背中", "足首", "手首")

# 部位グループ（肩幅など長さ/太さの区別がないもの）から対象部位への固定対応。
_FIXED_TARGETS: dict[str, BodyRetouchTarget] = {
    "height": BodyRetouchTarget.HEIGHT,
    "shoulder_width": BodyRetouchTarget.SHOULDER_WIDTH,
    "body_frame": BodyRetouchTarget.BODY_FRAME,
    "chest_volume": BodyRetouchTarget.CHEST_VOLUME,
    "waist_width": BodyRetouchTarget.WAIST_WIDTH,
}

# 操作キーワードと操作の対応。修復系は別に判定する。
_OPERATION_KEYWORDS: tuple[tuple[str, BodyRetouchOperation], ...] = (
    ("長く", BodyRetouchOperation.LENGTHEN),
    ("短く", BodyRetouchOperation.SHORTEN),
    ("大きく", BodyRetouchOperation.INCREASE),
    ("広く", BodyRetouchOperation.INCREASE),
    ("高く", BodyRetouchOperation.INCREASE),
    ("太く", BodyRetouchOperation.INCREASE),
    ("厚く", BodyRetouchOperation.INCREASE),
    ("小さく", BodyRetouchOperation.DECREASE),
    ("狭く", BodyRetouchOperation.DECREASE),
    ("低く", BodyRetouchOperation.DECREASE),
    ("細く", BodyRetouchOperation.DECREASE),
    ("薄く", BodyRetouchOperation.DECREASE),
)

# 修復を示すキーワード。手の修復に使う。
_REPAIR_KEYWORDS: tuple[str, ...] = ("書き直", "修復", "自然に")

# 強さのキーワードと段階の対応。一致しない場合は控えめ（subtle）にする。
_STRENGTH_KEYWORDS: tuple[tuple[str, BodyRetouchStrength], ...] = (
    ("大幅", BodyRetouchStrength.STRONG),
    ("強く", BodyRetouchStrength.STRONG),
    ("かなり", BodyRetouchStrength.STRONG),
    ("やや", BodyRetouchStrength.MODERATE),
    ("中程度", BodyRetouchStrength.MODERATE),
    ("少し", BodyRetouchStrength.SUBTLE),
    ("わずか", BodyRetouchStrength.SUBTLE),
    ("ほんの", BodyRetouchStrength.SUBTLE),
)

# 逆方向とみなす操作の組。同じ部位にこの組が同時に指定されると確認が必要になる。
_OPPOSITE_OPERATIONS: tuple[tuple[BodyRetouchOperation, BodyRetouchOperation], ...] = (
    (BodyRetouchOperation.INCREASE, BodyRetouchOperation.DECREASE),
    (BodyRetouchOperation.LENGTHEN, BodyRetouchOperation.SHORTEN),
)


# {
#   責務: [parse_body_retouch_instruction: 日本語の編集指示を構造化された編集意図へ決定的に変換する]
#   処理: [1: 空入力を確認扱いにする, 2: 節へ分割する, 3: 節ごとに部位・操作・強さを抽出する, 4: 同じ部位への逆方向操作を検出する, 5: 解釈できた意図・注意・未解決節をまとめる]
#   引数: [text: 利用者が入力した日本語の編集指示]
#   戻り値: [BodyRetouchParseResult: 解釈結果。未解決節や逆方向操作がある場合はneeds_confirmationがTrue]
#   補足: [backendや画像編集モデルには依存しない。曖昧な節は推測せず未解決として返す]
# }
def parse_body_retouch_instruction(text: str) -> BodyRetouchParseResult:
    stripped_text = (text or "").strip()
    if not stripped_text:
        return BodyRetouchParseResult(
            warnings=("編集指示が空です。",),
            needs_confirmation=True,
        )

    intents: list[BodyRetouchIntent] = []
    warnings: list[str] = []
    unresolved_clauses: list[str] = []
    for clause in _split_clauses(stripped_text):
        intent, warning = _parse_clause(clause)
        if intent is None:
            unresolved_clauses.append(clause)
            warnings.append(warning)
        else:
            intents.append(intent)

    conflict_warnings = _find_conflict_warnings(intents)
    warnings.extend(conflict_warnings)
    return BodyRetouchParseResult(
        intents=tuple(intents),
        warnings=tuple(warnings),
        unresolved_clauses=tuple(unresolved_clauses),
        needs_confirmation=bool(unresolved_clauses or conflict_warnings),
    )


# {
#   責務: [_split_clauses: 指示文を区切り文字で節へ分割する]
#   処理: [1: 区切り文字で分割する, 2: 前後の空白を除く, 3: 空の節を捨てる]
#   引数: [text: 空でない指示文]
#   戻り値: [list[str]: 空でない節のリスト]
# }
def _split_clauses(text: str) -> list[str]:
    clauses = [part.strip() for part in _CLAUSE_SEPARATOR_PATTERN.split(text)]
    return [clause for clause in clauses if clause]


# {
#   責務: [_parse_clause: 1つの節から編集意図を抽出する]
#   処理: [1: 未対応の複合部位があれば未解決にする, 2: 部位グループを集める, 3: 操作を集める, 4: 部位と操作が1つに定まるか確認する, 5: 対象部位へ解決する, 6: 強さを抽出する]
#   引数: [clause: 1つの節]
#   戻り値: [tuple[BodyRetouchIntent | None, str]: 意図と注意文。解釈できない場合は意図がNone]
# }
def _parse_clause(clause: str) -> tuple[BodyRetouchIntent | None, str]:
    unsupported_parts = _find_unsupported_parts(clause)
    if unsupported_parts:
        return None, f"対応していない部位のため解釈できません({unsupported_parts[0]}): {clause}"

    groups = _collect_target_groups(clause)
    if not groups:
        return None, f"部位を特定できません: {clause}"
    if len(groups) > 1:
        return None, f"1つの節に複数の部位があるため確認が必要です: {clause}"

    operation = _detect_operation(clause)
    if operation is None:
        return None, f"操作を特定できません: {clause}"

    group = groups[0]
    target, reason = _resolve_target(group, operation)
    if target is None:
        return None, f"{reason}: {clause}"

    intent = BodyRetouchIntent(
        target=target,
        operation=operation,
        strength=_detect_strength(clause),
        source_clause=clause,
    )
    return intent, ""


# {
#   責務: [_find_unsupported_parts: 節に含まれる未対応の複合部位を集める]
#   処理: [1: 未対応の複合部位キーワードを順に確認する, 2: 節に含まれるものを定義順に返す]
#   引数: [clause: 1つの節]
#   戻り値: [list[str]: 含まれる未対応部位の語。無ければ空リスト]
# }
def _find_unsupported_parts(clause: str) -> list[str]:
    return [keyword for keyword in _UNSUPPORTED_PART_KEYWORDS if keyword in clause]


# {
#   責務: [_collect_target_groups: 節に含まれる部位グループを重複なく出現順に集める]
#   処理: [1: 部位キーワードを順に探す, 2: 見つかったグループを重複なく追加する]
#   引数: [clause: 1つの節]
#   戻り値: [list[str]: 部位グループ名のリスト]
# }
def _collect_target_groups(clause: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for keyword, group in _TARGET_KEYWORDS:
        position = clause.find(keyword)
        if position >= 0 and group not in [name for _, name in found]:
            found.append((position, group))
    found.sort(key=lambda item: item[0])
    return [group for _, group in found]


# {
#   責務: [_detect_operation: 節から操作を1つ決める]
#   処理: [1: 修復キーワードがあれば修復とする, 2: 操作キーワードを集める, 3: 操作が1種類に定まればそれを返す]
#   引数: [clause: 1つの節]
#   戻り値: [BodyRetouchOperation | None: 操作。定まらない場合はNone]
# }
def _detect_operation(clause: str) -> BodyRetouchOperation | None:
    if any(keyword in clause for keyword in _REPAIR_KEYWORDS):
        return BodyRetouchOperation.REPAIR
    operations = {operation for keyword, operation in _OPERATION_KEYWORDS if keyword in clause}
    if len(operations) != 1:
        return None
    return operations.pop()


# {
#   責務: [_resolve_target: 部位グループと操作の組から対象部位を決める]
#   処理: [1: 脚と腕は操作により長さか太さを選ぶ, 2: 手は修復のみ対象とする, 3: その他の部位は大きく・小さくのみ対象とする]
#   引数: [group: 部位グループ名, operation: 操作]
#   戻り値: [tuple[BodyRetouchTarget | None, str]: 対象部位と理由。対応しない場合は対象部位がNone]
# }
def _resolve_target(
    group: str, operation: BodyRetouchOperation
) -> tuple[BodyRetouchTarget | None, str]:
    if group in ("leg", "arm"):
        if operation in (BodyRetouchOperation.LENGTHEN, BodyRetouchOperation.SHORTEN):
            return (
                BodyRetouchTarget.LEG_LENGTH if group == "leg" else BodyRetouchTarget.ARM_LENGTH
            ), ""
        if operation in (BodyRetouchOperation.INCREASE, BodyRetouchOperation.DECREASE):
            return (
                BodyRetouchTarget.LEG_WIDTH if group == "leg" else BodyRetouchTarget.ARM_WIDTH
            ), ""
        return None, "脚・腕は長さまたは太さの指定が必要です"

    if group == "hand":
        if operation == BodyRetouchOperation.REPAIR:
            return BodyRetouchTarget.HAND, ""
        return None, "手は修復（書き直し・自然に修復）のみ対象です"

    fixed_target = _FIXED_TARGETS.get(group)
    if fixed_target is not None and operation in (
        BodyRetouchOperation.INCREASE,
        BodyRetouchOperation.DECREASE,
    ):
        return fixed_target, ""
    return None, "この部位には大きく・小さくの指定が必要です"


# {
#   責務: [_detect_strength: 節から変形の強さを決める]
#   処理: [1: 強さキーワードを順に探す, 2: 一致したものを返す, 3: 一致しなければ控えめを返す]
#   引数: [clause: 1つの節]
#   戻り値: [BodyRetouchStrength: 強さ。既定はsubtle]
# }
def _detect_strength(clause: str) -> BodyRetouchStrength:
    for keyword, strength in _STRENGTH_KEYWORDS:
        if keyword in clause:
            return strength
    return BodyRetouchStrength.SUBTLE


# {
#   責務: [_find_conflict_warnings: 同じ部位に逆方向の操作が指定されていないかを検出する]
#   処理: [1: 部位ごとの操作集合を作る, 2: 逆方向の組があれば注意文を作る]
#   引数: [intents: 解釈できた編集意図のリスト]
#   戻り値: [list[str]: 逆方向操作の注意文。無ければ空リスト]
# }
def _find_conflict_warnings(intents: list[BodyRetouchIntent]) -> list[str]:
    operations_by_target: dict[BodyRetouchTarget, set[BodyRetouchOperation]] = {}
    for intent in intents:
        operations_by_target.setdefault(intent.target, set()).add(intent.operation)

    warnings: list[str] = []
    for target, operations in operations_by_target.items():
        for first, second in _OPPOSITE_OPERATIONS:
            if first in operations and second in operations:
                warnings.append(f"同じ部位に逆方向の操作が指定されています: {target.value}")
    return warnings
