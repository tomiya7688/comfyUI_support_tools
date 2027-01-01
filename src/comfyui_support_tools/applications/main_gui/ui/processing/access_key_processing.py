"""Alt系アクセスキー（Mnemonic）の割当・衝突検出・表示ラベル生成を行う純粋処理。

Tkウィジェットやアプリケーション固有のActionを扱わず、文字列とアクセスキー定義だけを扱う。
キーイベントの解決結果はAction IDで返し、実際の処理はCommander側が実行する。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 英字1文字または数字1文字だけをアクセスキーとして許可する。
_ACCESS_KEY_PATTERN = re.compile(r"^[A-Z0-9]$")


# {
# 責務: [ AccessKeySpec: 1つのUI Actionに割り当てたアクセスキーの定義を保持する ]
# フィールド: [ scope: 衝突判定の範囲（例: menu, workspace）, action_id: 実行対象のAction ID, label: 表示用ラベル, access_key: 正規化前のアクセスキー文字, enabled: 有効かどうか ]
# }
@dataclass(frozen=True)
class AccessKeySpec:
    scope: str
    action_id: str
    label: str
    access_key: str
    enabled: bool = True


# {
# 責務: [ AccessKeyConflict: 同一scopeで重複したアクセスキーまたは予約キーとの衝突を保持する ]
# フィールド: [ scope: 衝突が起きたscope, access_key: 正規化済みアクセスキー, action_ids: 衝突しているAction IDの順序付きタプル, reason: 衝突理由（duplicate または reserved） ]
# }
@dataclass(frozen=True)
class AccessKeyConflict:
    scope: str
    access_key: str
    action_ids: tuple[str, ...]
    reason: str


# {
# 責務: [ AccessKeyLabel: 表示用のラベル文字列と下線位置を保持する ]
# フィールド: [ text: 表示する文字列, underline: 下線を引く文字位置（-1は下線なし） ]
# }
@dataclass(frozen=True)
class AccessKeyLabel:
    text: str
    underline: int


# {
# 責務: [ normalize_access_key: アクセスキー文字を大文字の1文字へ正規化して検証する ]
# 処理: [ 1: 前後の空白を除く, 2: 大文字へ変換する, 3: 英字1文字または数字1文字か検証する, 4: 正規化済みの文字を返す ]
# 引数: [ value: 入力されたアクセスキー文字 ]
# 戻り値: [ key: 大文字1文字のアクセスキー ]
# エラー: [ ValueError: 英字1文字・数字1文字のどちらでもない ]
# }
def normalize_access_key(value: str) -> str:
    # 前後の空白を除いて大文字にそろえる
    key = value.strip().upper()
    if not _ACCESS_KEY_PATTERN.match(key):
        raise ValueError(f"invalid access key: {value!r}")
    return key


# {
# 責務: [ find_access_key_conflicts: 同一scopeの重複と予約キーとの衝突を検出する ]
# 処理: [ 1: 各定義のアクセスキーを正規化する, 2: scopeとアクセスキーの組ごとにAction IDを集める, 3: 2件以上の組を重複衝突として記録する, 4: 予約キーに一致する組を予約衝突として記録する, 5: 出現順に衝突一覧を返す ]
# 引数: [ specs: アクセスキー定義の列, reserved: 予約済みのアクセスキー集合（正規化前後どちらでも可） ]
# 戻り値: [ conflicts: 検出された衝突の順序付きタプル。衝突が無ければ空 ]
# 副作用: [ なし ]
# エラー: [ ValueError: いずれかのアクセスキーが不正 ]
# 補足: [ scopeが異なる同一文字は衝突としない。予約キーは既定では空で、呼び出し側が渡す ]
# }
def find_access_key_conflicts(
    specs: tuple[AccessKeySpec, ...] | list[AccessKeySpec],
    reserved: frozenset[str] | set[str] = frozenset(),
) -> tuple[AccessKeyConflict, ...]:
    reserved_keys = {normalize_access_key(item) for item in reserved}
    # (scope, アクセスキー) ごとに Action ID を出現順で集める
    grouped: dict[tuple[str, str], list[str]] = {}
    for spec in specs:
        key = normalize_access_key(spec.access_key)
        grouped.setdefault((spec.scope, key), []).append(spec.action_id)

    conflicts: list[AccessKeyConflict] = []
    for (scope, key), action_ids in grouped.items():
        if len(action_ids) > 1:
            conflicts.append(AccessKeyConflict(scope, key, tuple(action_ids), "duplicate"))
        elif key in reserved_keys:
            conflicts.append(AccessKeyConflict(scope, key, tuple(action_ids), "reserved"))
    return tuple(conflicts)


# {
# 責務: [ resolve_access_key: scopeとアクセスキーから有効なAction IDを1つ解決する ]
# 処理: [ 1: アクセスキーを正規化する, 2: 同一scopeで一致する定義を集める, 3: 2件以上なら衝突として拒否する, 4: 無効化された定義なら解決しない, 5: 一致が無ければNoneを返す ]
# 引数: [ specs: アクセスキー定義の列, scope: 入力があったscope, access_key: 押された文字 ]
# 戻り値: [ action_id: 実行するAction ID。解決できなければNone ]
# 副作用: [ なし ]
# エラー: [ ValueError: アクセスキーが不正、または同一scopeで複数の定義が一致する ]
# 補足: [ マウス操作と同じAction IDを返すため、実行はマウス経由と同じCommandへ渡せる ]
# }
def resolve_access_key(
    specs: tuple[AccessKeySpec, ...] | list[AccessKeySpec],
    scope: str,
    access_key: str,
) -> str | None:
    key = normalize_access_key(access_key)
    matched = [
        spec
        for spec in specs
        if spec.scope == scope and normalize_access_key(spec.access_key) == key
    ]
    if not matched:
        return None
    if len(matched) > 1:
        raise ValueError(f"ambiguous access key {key!r} in scope {scope!r}")
    spec = matched[0]
    return spec.action_id if spec.enabled else None


# {
# 責務: [ display_access_key_label: ラベルへアクセスキーを表示する文字列と下線位置を作る ]
# 処理: [ 1: アクセスキーを正規化する, 2: ラベル内に同じ文字があれば下線位置を求める, 3: 無ければ末尾に(キー)を付ける, 4: 表示文字列と下線位置を返す ]
# 引数: [ label: 表示用ラベル（日本語を含んでよい）, access_key: 割り当てたアクセスキー ]
# 戻り値: [ display: 表示文字列と下線位置 ]
# エラー: [ ValueError: アクセスキーが不正 ]
# 補足: [ 日本語ラベルなどキー文字を含まないラベルは「ラベル(F)」形式にする ]
# }
def display_access_key_label(label: str, access_key: str) -> AccessKeyLabel:
    key = normalize_access_key(access_key)
    # ラベル内の最初の一致文字（大文字小文字は区別しない）に下線を引く
    for index, char in enumerate(label):
        if char.upper() == key:
            return AccessKeyLabel(text=label, underline=index)
    return AccessKeyLabel(text=f"{label}({key})", underline=-1)
