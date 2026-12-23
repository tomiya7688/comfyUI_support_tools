from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from .ai_disclosure_sidecar import AiGenerationInfo, build_disclosure_sidecar

# 検証結果の問題コード（固定値。表示や判定の分岐に使う）
_CODE_UNEXPECTED = "unexpected_sidecar"
_CODE_MISSING = "missing_sidecar"
_CODE_INVALID_JSON = "invalid_json"
_CODE_NOT_OBJECT = "not_object"
_CODE_DUPLICATE_KEY = "duplicate_key"
_CODE_MISSING_FIELD = "missing_field"
_CODE_EXTRA_FIELD = "extra_field"
_CODE_MISMATCH = "mismatch"


# {
# 責務: [ SidecarCheckIssue: 検証で見つかった1件の不整合を保持する不変のデータ ]
# フィールド: [ code: 不整合の種類を表す固定コード, field: 対象のフィールド名（対象が無い場合は空文字） ]
# 処理: [ 1: 値は保持のみ行う ]
# 補足: [ 期待値や実値は含めない（個人情報や長い値を報告に出さないため） ]
# }
@dataclass(frozen=True)
class SidecarCheckIssue:
    code: str
    field: str


# {
# 責務: [ SidecarCheckResult: sidecarの検証結果（不整合の一覧）を保持する不変のデータ ]
# フィールド: [ ok: 不整合が1件も無いかどうか, issues: 見つかった不整合の一覧（順序は検証順で固定） ]
# 処理: [ 1: 値は保持のみ行う ]
# 補足: [ ok は技術的な整合の結果であり、法令への準拠を意味しない ]
# }
@dataclass(frozen=True)
class SidecarCheckResult:
    ok: bool
    issues: tuple[SidecarCheckIssue, ...]


# {
# 責務: [ _DuplicateKeyError: JSONオブジェクト内の重複キーを表す例外 ]
# フィールド: [ なし（例外の型だけを表す） ]
# 処理: [ 1: ValueError として扱われ、検証結果の重複キーコードへ変換される ]
# }
class _DuplicateKeyError(ValueError):
    pass


# {
# 責務: [ _parse_no_duplicate_keys: JSON文字列を辞書へ変換し、同じキーの重複を検出する ]
# 処理: [ 1: 重複キーがあれば例外を投げる, 2: 重複が無ければ辞書を返す ]
# 引数: [ pairs: JSONオブジェクトのキーと値の組の列 ]
# 戻り値: [ dict: キーと値の辞書 ]
# エラー: [ _DuplicateKeyError: 同じキーが複数ある場合 ]
# }
def _parse_no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(key)
        result[key] = value
    return result


# {
# 責務: [ _same_value: 期待値と実値が型も含めて同じかを判定する（JSONのtrueと1を区別する） ]
# 処理: [ 1: 型が同じかを確認する, 2: 値が同じかを確認する ]
# 引数: [ expected: 期待値, actual: 実値 ]
# 戻り値: [ bool: 型と値が両方一致すれば True ]
# }
def _same_value(expected: object, actual: object) -> bool:
    return type(expected) is type(actual) and expected == actual


# {
# 責務: [ verify_disclosure_sidecar: 生成情報から決まる期待sidecarと、実際のsidecar文字列が整合するかを判定する ]
# 処理: [ 1: opt-outなのにsidecarがあれば不整合、opt-inなのにsidecarが無ければ不整合とする, 2: JSONとして解釈し、重複キー・オブジェクト以外を不整合とする, 3: 期待sidecarとキー集合を比べ、不足・余分を不整合とする, 4: 各フィールドの値を型も含めて比べる ]
# 引数: [ info: AI生成の記録に使う入力情報, sidecar_text: 検証する sidecar のJSON文字列（無い場合はNone） ]
# 戻り値: [ SidecarCheckResult: 不整合の一覧と、不整合が無いかどうか ]
# エラー: [ ValueError: info の値が build_disclosure_sidecar の規則に反する場合（検証の前に伝える） ]
# 補足: [ ファイルやネットワークは読まない。同じ入力には常に同じ結果を返す ]
# }
def verify_disclosure_sidecar(
    info: AiGenerationInfo, sidecar_text: str | None
) -> SidecarCheckResult:
    expected = build_disclosure_sidecar(info)
    # opt-outでは sidecar が存在しないことが正しい状態
    if expected is None:
        if sidecar_text is None:
            return SidecarCheckResult(ok=True, issues=())
        return SidecarCheckResult(ok=False, issues=(SidecarCheckIssue(_CODE_UNEXPECTED, ""),))
    if sidecar_text is None:
        return SidecarCheckResult(ok=False, issues=(SidecarCheckIssue(_CODE_MISSING, ""),))

    try:
        actual = json.loads(sidecar_text, object_pairs_hook=_parse_no_duplicate_keys)
    except ValueError as error:
        # 重複キーは JSON 解析の失敗のうち理由を区別して報告する
        code = _CODE_DUPLICATE_KEY if isinstance(error, _DuplicateKeyError) else _CODE_INVALID_JSON
        return SidecarCheckResult(ok=False, issues=(SidecarCheckIssue(code, ""),))
    if not isinstance(actual, dict):
        return SidecarCheckResult(ok=False, issues=(SidecarCheckIssue(_CODE_NOT_OBJECT, ""),))

    expected_fields = asdict(expected)
    issues: list[SidecarCheckIssue] = []
    # 期待するフィールド順に、不足・値の不一致を見る
    for field, expected_value in expected_fields.items():
        if field not in actual:
            issues.append(SidecarCheckIssue(_CODE_MISSING_FIELD, field))
        elif not _same_value(expected_value, actual[field]):
            issues.append(SidecarCheckIssue(_CODE_MISMATCH, field))
    # 期待しないフィールドが余分に無いかを、キー名順で見る
    for field in sorted(actual):
        if field not in expected_fields:
            issues.append(SidecarCheckIssue(_CODE_EXTRA_FIELD, field))
    return SidecarCheckResult(ok=not issues, issues=tuple(issues))
