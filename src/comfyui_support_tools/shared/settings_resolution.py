"""設定項目の定義から、値の検証・既定値の解決・差分の算出を行う共有モジュール。

GUI・ファイル保存・外部呼出しには依存しない純粋なロジックだけを置く。
設定項目の定義 SettingSpec の列を正本とし、値の検証は SettingIssue、
既定値を補った有効な設定は dict、2つの設定の差分は SettingChange として返す。
"""

from dataclasses import dataclass
from typing import Any

# 整合性検査で見つかる問題の種類（SettingIssue.kind に入る値）
KIND_UNKNOWN_KEY = "unknown_key"
KIND_INVALID_VALUE = "invalid_value"

# 設定値として許す型（bool は int の部分型なので、型の判定では区別する）
SUPPORTED_TYPES = (bool, int, str)


# {
#   責務: [SettingSpec: 1つの設定項目の定義（キー・型・既定値・許容範囲）を不変な値として表す]
#   フィールド: [
#     key: 設定キー（空でない文字列。保存キーの正本）
#     value_type: 値の型（bool・int・str のいずれか）
#     default: 既定値（この定義自身の検証に通る値）
#     choices: 許容する値の列。None なら制限しない
#     minimum: int の下限（含む）。None なら下限を置かない
#     maximum: int の上限（含む）。None なら上限を置かない
#   ]
#   処理: [
#     1: key が空でない文字列か確認する
#     2: value_type が対応する型か確認する
#     3: min・max は int 型のときだけ指定でき、minimum <= maximum か確認する
#     4: choices をタプルに正規化する
#     5: default が自分の定義の検証に通るか確認する
#   ]
#   エラー: [ValueError: 不正なキー・型・範囲、または既定値が定義に合わない場合]
# }
@dataclass(frozen=True)
class SettingSpec:
    key: str
    value_type: type
    default: Any
    choices: tuple[Any, ...] | None = None
    minimum: int | None = None
    maximum: int | None = None

    # {
    #   責務: [__post_init__: 設定項目の定義が正しく、既定値が自分の定義に合うことを検証する]
    #   処理: [
    #     1: key が空でない文字列か確認する
    #     2: value_type が SUPPORTED_TYPES にあるか確認する
    #     3: minimum・maximum が int 型のときだけ指定され、下限が上限以下か確認する
    #     4: choices があればタプルに正規化する
    #     5: default を validate_value で検証し、問題があれば拒否する
    #   ]
    #   引数: [self: 生成直後のSettingSpec]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: 不正な定義、または既定値が定義に合わない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not self.key:
            raise ValueError(f"設定キーは空でない文字列にしてください: {self.key!r}")
        if self.value_type not in SUPPORTED_TYPES:
            raise ValueError(f"未対応の型です: {self.value_type!r}")
        has_range = self.minimum is not None or self.maximum is not None
        if has_range and self.value_type is not int:
            raise ValueError(f"範囲は int 型の設定にだけ指定できます: {self.key}")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError(f"下限が上限を超えています: {self.key}")
        if self.choices is not None:
            # frozen のため、正規化した値は object.__setattr__ で入れ直す
            object.__setattr__(self, "choices", tuple(self.choices))
        problem = validate_value(self, self.default)
        if problem is not None:
            raise ValueError(f"既定値が定義に合いません（{self.key}）: {problem}")


# {
#   責務: [SettingIssue: 設定の検証で見つかった1件の問題をデータとして保持する]
#   フィールド: [
#     kind: 問題の種類（KIND_* の定数のいずれか）
#     key: 問題の対象の設定キー
#     detail: 人が読むための説明文
#   ]
#   処理: [
#     1: 問題の種類・対象・説明を不変なデータとして持つ
#   ]
# }
@dataclass(frozen=True)
class SettingIssue:
    kind: str
    key: str
    detail: str


# {
#   責務: [SettingChange: 2つの設定の間で値が変わった1項目をデータとして保持する]
#   フィールド: [
#     key: 変わった設定キー
#     old: 変更前の値（無かった場合は None）
#     new: 変更後の値（無くなった場合は None）
#   ]
#   処理: [
#     1: キーと前後の値を不変なデータとして持つ
#   ]
# }
@dataclass(frozen=True)
class SettingChange:
    key: str
    old: Any
    new: Any


# {
#   責務: [_index_specs: 設定項目の定義の列をキーで引ける辞書にし、キーの重複を拒否する]
#   処理: [
#     1: 登録順に各定義のキーを辞書へ入れる
#     2: 既に同じキーがあれば ValueError にする
#   ]
#   引数: [specs: SettingSpec の列]
#   戻り値: [dict[str, SettingSpec]: キーから定義を引く辞書（登録順）]
#   エラー: [ValueError: 同じキーの定義が複数ある場合]
# }
def _index_specs(specs) -> dict[str, SettingSpec]:
    index: dict[str, SettingSpec] = {}
    for spec in specs:
        if spec.key in index:
            raise ValueError(f"設定キーが重複しています: {spec.key}")
        index[spec.key] = spec
    return index


# {
#   責務: [validate_value: 1つの値が設定項目の型・許容値・範囲に合うか確かめ、問題の説明を返す]
#   処理: [
#     1: 値の型が value_type と一致するか確認する（bool を int とみなさない）
#     2: choices があれば、値がその中に含まれるか確認する
#     3: int 型で範囲があれば、下限と上限の内側か確認する
#     4: 問題が無ければ None を返す
#   ]
#   引数: [
#     spec: 値を検証する設定項目の定義
#     value: 検証する値
#   ]
#   戻り値: [str | None: 問題の説明。問題が無ければ None]
# }
def validate_value(spec: SettingSpec, value: Any) -> str | None:
    # bool は int の部分型なので、int 指定のときは bool を除外する
    if spec.value_type is int:
        type_ok = isinstance(value, int) and not isinstance(value, bool)
    else:
        type_ok = isinstance(value, spec.value_type)
    if not type_ok:
        return f"{spec.value_type.__name__} にしてください: {value!r}"
    if spec.choices is not None and value not in spec.choices:
        return f"許容されない値です: {value!r}"
    if spec.minimum is not None and value < spec.minimum:
        return f"下限 {spec.minimum} 未満です: {value!r}"
    if spec.maximum is not None and value > spec.maximum:
        return f"上限 {spec.maximum} を超えています: {value!r}"
    return None


# {
#   責務: [check_settings: 設定値の列を定義と照らし、未知のキーと不正な値を問題の一覧として返す]
#   処理: [
#     1: 定義をキーで引ける辞書にする（キーの重複は ValueError）
#     2: 設定値を順に見て、定義が無いキーは unknown_key として記録する
#     3: 定義があるキーは validate_value で検査し、不正なら invalid_value として記録する
#     4: 問題の無い場合は空のタプルを返す（検証の失敗では例外を投げない）
#   ]
#   引数: [
#     specs: 設定項目の定義の列
#     values: 検査する設定値（キーから値への辞書）
#   ]
#   戻り値: [tuple[SettingIssue, ...]: 見つかった問題の一覧（設定値の順）]
#   エラー: [ValueError: 定義のキーが重複している場合]
# }
def check_settings(specs, values) -> tuple[SettingIssue, ...]:
    index = _index_specs(specs)
    issues: list[SettingIssue] = []
    for key, value in values.items():
        spec = index.get(key)
        if spec is None:
            issues.append(SettingIssue(KIND_UNKNOWN_KEY, key, f"未知の設定キーです: {key}"))
            continue
        problem = validate_value(spec, value)
        if problem is not None:
            issues.append(SettingIssue(KIND_INVALID_VALUE, key, f"{key}: {problem}"))
    return tuple(issues)


# {
#   責務: [resolve_settings: 既定値に設定値を重ねた有効な設定を作る。不正な入力は例外にする]
#   処理: [
#     1: specs を list に一度だけ読み込み、以降の検査と既定値の組み立てで共有する（iterator の消費を防ぐ）
#     2: check_settings で未知のキーと不正な値が無いか確かめる
#     3: 問題があれば、その説明を連ねて ValueError にする
#     4: 定義の登録順に既定値を入れた辞書を作り、設定値で上書きする
#     5: 引数の辞書は変えず、新しい辞書を返す
#   ]
#   引数: [
#     specs: 設定項目の定義の列
#     values: 利用者が指定した設定値（省略したキーは既定値になる）
#   ]
#   戻り値: [dict[str, Any]: 全項目の値を持つ有効な設定（定義の登録順）]
#   エラー: [ValueError: 未知のキー・不正な値・定義の重複がある場合]
# }
def resolve_settings(specs, values) -> dict[str, Any]:
    # iterator や generator は一度しか読めないため、先に list にして両方の処理で共有する
    spec_list = list(specs)
    issues = check_settings(spec_list, values)
    if issues:
        raise ValueError("; ".join(issue.detail for issue in issues))
    resolved = {spec.key: spec.default for spec in spec_list}
    resolved.update(values)
    return resolved


# {
#   責務: [diff_settings: 変更前と変更後の設定を比べ、値が変わったキーの一覧を返す]
#   処理: [
#     1: 変更前のキーを順に見て、後で値・型が違うか無くなったものを記録する
#     2: 変更後にだけあるキーを順に見て、新しく増えたものを記録する
#     3: 値と型が同じキーは含めない。無いキーは None として比べる
#     4: 型も比べるため、True と 1 や False と 0 は変更として扱う
#   ]
#   引数: [
#     before: 変更前の設定（キーから値への辞書）
#     after: 変更後の設定（キーから値への辞書）
#   ]
#   戻り値: [tuple[SettingChange, ...]: 変わった項目（変更前のキー順、続けて新規のキー順）]
# }
def diff_settings(before, after) -> tuple[SettingChange, ...]:
    changes: list[SettingChange] = []
    for key, old in before.items():
        new = after.get(key)
        # Python の == は True と 1 を等しいとみなすため、型が違えば変更として扱う
        if type(old) is not type(new) or old != new:
            changes.append(SettingChange(key, old, new))
    for key, new in after.items():
        if key not in before and new is not None:
            changes.append(SettingChange(key, None, new))
    return tuple(changes)
