"""ツール定義の単一の正本となる登録簿と、その整合性検査を提供する共有モジュール。

GUI・app.py・settings には依存しない純粋なロジックだけを置く。
各ツールの安定ID・表示名キー・有効状態・settingsキーを ToolEntry に一度だけ書き、
登録簿から検索する。重複と参照切れは例外ではなくデータ（RegistryIssue）として返す。
"""

from dataclasses import dataclass

# 整合性検査で見つかる問題の種類（RegistryIssue.kind に入る値）
KIND_DUPLICATE_ID = "duplicate_id"
KIND_DUPLICATE_SETTINGS_KEY = "duplicate_settings_key"
KIND_MISSING_LABEL_KEY = "missing_label_key"
KIND_MISSING_SETTINGS_KEY = "missing_settings_key"


# {
#   責務: [ToolEntry: 1ツールの安定ID・表示名キー・有効状態・settingsキーを保持する不変な定義を表す]
#   フィールド: [
#     id: ツールの安定ID（class名やファイル名ではなく、この値を識別子とする）
#     label_key: 表示名を引くためのキー（表示文字列そのものは持たない）
#     enabled: 有効なら True、無効なら False
#     settings_keys: このツールが持つsettingsキーの列（登録順を保持する）
#   ]
#   処理: [
#     1: id と label_key が空でない文字列であることを確認する
#     2: enabled が bool であることを確認する
#     3: settings_keys を文字列のタプルに正規化し、各要素が空でない文字列か確認する
#   ]
#   エラー: [ValueError: 文字列でない・空の項目、または型の違う値がある場合]
# }
@dataclass(frozen=True)
class ToolEntry:
    id: str
    label_key: str
    enabled: bool = True
    settings_keys: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 1ツールの定義が構造として正しいことを検証し、settings_keysをタプルに正規化する]
    #   処理: [
    #     1: id と label_key が空でない文字列か確認する
    #     2: enabled が bool か確認する
    #     3: settings_keys が文字列ではない反復可能な値か確認し、タプルにする
    #     4: 各settingsキーが空でない文字列か確認する
    #   ]
    #   引数: [self: 生成直後のToolEntry]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: 空・非文字列の項目、非bool の enabled、不正な settings_keys がある場合]
    # }
    def __post_init__(self) -> None:
        for name in ("id", "label_key"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} は空でない文字列にしてください: {value!r}")
        if not isinstance(self.enabled, bool):
            raise ValueError(f"enabled は bool にしてください: {self.enabled!r}")
        # 文字列を渡すと1文字ずつに分かれてしまうため、明示的に拒否する
        if isinstance(self.settings_keys, str):
            raise ValueError("settings_keys は文字列ではなく、キーの列にしてください")
        keys = tuple(self.settings_keys)
        for key in keys:
            if not isinstance(key, str) or not key:
                raise ValueError(f"settingsキーは空でない文字列にしてください: {key!r}")
        # frozen のため、正規化した値は object.__setattr__ で入れ直す
        object.__setattr__(self, "settings_keys", keys)


# {
#   責務: [RegistryIssue: 整合性検査で見つかった1件の問題をデータとして保持する]
#   フィールド: [
#     kind: 問題の種類（KIND_* の定数のいずれか）
#     subject: 問題の対象（ツールIDまたはsettingsキー・表示名キー）
#     detail: 人が読むための説明文
#   ]
#   処理: [
#     1: 問題の種類・対象・説明を不変なデータとして持つ
#   ]
# }
@dataclass(frozen=True)
class RegistryIssue:
    kind: str
    subject: str
    detail: str


# {
#   責務: [check_consistency: ツール定義の列から重複と参照切れを検出し、問題の一覧をデータとして返す]
#   処理: [
#     1: 各ツールのIDが既出でないか確かめ、重複なら duplicate_id を記録する
#     2: 各settingsキーが既出でないか確かめ、重複なら duplicate_settings_key を記録する
#     3: known_settings_keys が指定されていれば、未知のsettingsキーを missing_settings_key として記録する
#     4: known_label_keys が指定されていれば、未知の表示名キーを missing_label_key として記録する
#     5: 問題の無い場合は空のタプルを返す（例外は投げない）
#   ]
#   引数: [
#     entries: 検査するToolEntryの列（登録順）
#     known_label_keys: 既知の表示名キーの集合。None なら表示名キーの参照検査を省く
#     known_settings_keys: 既知のsettingsキーの集合。None ならsettingsキーの参照検査を省く
#   ]
#   戻り値: [
#     tuple[RegistryIssue, ...]: 見つかった問題の一覧（登録順）
#   ]
# }
def check_consistency(
    entries,
    *,
    known_label_keys=None,
    known_settings_keys=None,
) -> tuple[RegistryIssue, ...]:
    issues: list[RegistryIssue] = []
    seen_ids: set[str] = set()
    # settingsキー → 最初に持っていたツールID（重複時の説明に使う）
    settings_owner: dict[str, str] = {}
    for entry in entries:
        if entry.id in seen_ids:
            issues.append(
                RegistryIssue(KIND_DUPLICATE_ID, entry.id, f"ツールIDが重複しています: {entry.id}")
            )
        seen_ids.add(entry.id)
        for key in entry.settings_keys:
            if key in settings_owner:
                owner = settings_owner[key]
                issues.append(
                    RegistryIssue(
                        KIND_DUPLICATE_SETTINGS_KEY,
                        key,
                        f"settingsキーが重複しています: {key}（{owner} と {entry.id}）",
                    )
                )
            else:
                settings_owner[key] = entry.id
            if known_settings_keys is not None and key not in known_settings_keys:
                issues.append(
                    RegistryIssue(
                        KIND_MISSING_SETTINGS_KEY,
                        key,
                        f"既知のsettingsキーにありません: {key}（ツール {entry.id}）",
                    )
                )
        if known_label_keys is not None and entry.label_key not in known_label_keys:
            issues.append(
                RegistryIssue(
                    KIND_MISSING_LABEL_KEY,
                    entry.label_key,
                    f"既知の表示名キーにありません: {entry.label_key}（ツール {entry.id}）",
                )
            )
    return tuple(issues)


# {
#   責務: [ToolRegistry: ツール定義を登録順に保持し、IDで引ける不変な登録簿を表す]
#   フィールド: [
#     entries: 登録順に並んだToolEntryのタプル（IDは重複しない）
#   ]
#   処理: [
#     1: 生成時に各要素がToolEntryか確認し、タプルに正規化する
#     2: 重複するID・settingsキーがあれば拒否する（検査結果のうち重複だけを例外にする）
#     3: IDや settingsキー で定義を引く。参照切れの判定は check_consistency に任せる
#     4: 有効状態の変更は元の登録簿を変えず、新しい登録簿を返す
#   ]
#   エラー: [ValueError: ToolEntryでない要素、またはIDやsettingsキーが重複する場合]
# }
@dataclass(frozen=True)
class ToolRegistry:
    entries: tuple[ToolEntry, ...] = ()

    # {
    #   責務: [__post_init__: 登録内容が ToolEntry の列で、IDとsettingsキーが重複しないことを検証する]
    #   処理: [
    #     1: entries をタプルに正規化する
    #     2: 各要素が ToolEntry か確認する
    #     3: check_consistency の結果から重複の問題があれば ValueError にする
    #   ]
    #   引数: [self: 生成直後のToolRegistry]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: ToolEntryでない要素、またはIDやsettingsキーが重複する場合]
    # }
    def __post_init__(self) -> None:
        entries = tuple(self.entries)
        for entry in entries:
            if not isinstance(entry, ToolEntry):
                raise ValueError(f"ToolEntryではありません: {entry!r}")
        # frozen のため、正規化した値は object.__setattr__ で入れ直す
        object.__setattr__(self, "entries", entries)
        duplicates = [
            issue.detail
            for issue in check_consistency(entries)
            if issue.kind in (KIND_DUPLICATE_ID, KIND_DUPLICATE_SETTINGS_KEY)
        ]
        if duplicates:
            raise ValueError("; ".join(duplicates))

    # {
    #   責務: [find: IDに対応するToolEntryを返し、無ければ None を返す]
    #   処理: [
    #     1: 登録順に ID が一致する定義を探す
    #     2: 見つからなければ None を返す
    #   ]
    #   引数: [tool_id: 探すツールの安定ID]
    #   戻り値: [ToolEntry | None: 見つかった定義、無ければ None]
    # }
    def find(self, tool_id: str) -> ToolEntry | None:
        for entry in self.entries:
            if entry.id == tool_id:
                return entry
        return None

    # {
    #   責務: [get: IDに対応するToolEntryを返し、無ければ例外にする]
    #   処理: [
    #     1: find でIDに対応する定義を探す
    #     2: 見つからなければ ValueError にする
    #   ]
    #   引数: [tool_id: 探すツールの安定ID]
    #   戻り値: [ToolEntry: 見つかった定義]
    #   エラー: [ValueError: 未知のツールIDの場合]
    # }
    def get(self, tool_id: str) -> ToolEntry:
        entry = self.find(tool_id)
        if entry is None:
            raise ValueError(f"未知のツールIDです: {tool_id}")
        return entry

    # {
    #   責務: [ids: 登録順のツールIDをタプルで返す]
    #   処理: [1: 各定義のIDを登録順に集める]
    #   引数: []
    #   戻り値: [tuple[str, ...]: 登録順のツールID]
    # }
    def ids(self) -> tuple[str, ...]:
        return tuple(entry.id for entry in self.entries)

    # {
    #   責務: [enabled_ids: 有効なツールのIDを登録順にタプルで返す]
    #   処理: [1: enabled が True の定義のIDを登録順に集める]
    #   引数: []
    #   戻り値: [tuple[str, ...]: 有効なツールIDの登録順の列]
    # }
    def enabled_ids(self) -> tuple[str, ...]:
        return tuple(entry.id for entry in self.entries if entry.enabled)

    # {
    #   責務: [owner_of_settings_key: settingsキーを持つツールのIDを返し、無ければ None を返す]
    #   処理: [
    #     1: 登録順に settings_keys を調べ、キーを含む最初の定義を探す
    #     2: 見つかればそのIDを返し、無ければ None を返す
    #   ]
    #   引数: [settings_key: 探すsettingsキー]
    #   戻り値: [str | None: キーを持つツールのID、無ければ None]
    # }
    def owner_of_settings_key(self, settings_key: str) -> str | None:
        for entry in self.entries:
            if settings_key in entry.settings_keys:
                return entry.id
        return None

    # {
    #   責務: [with_enabled: 指定ツールの有効状態を変えた新しい登録簿を返し、元の登録簿は変えない]
    #   処理: [
    #     1: get で対象の定義があることを確かめる
    #     2: 対象の定義だけ enabled を差し替えた新しい定義の列を作る
    #     3: 新しい列から ToolRegistry を作って返す
    #   ]
    #   引数: [
    #     tool_id: 有効状態を変えるツールの安定ID
    #     enabled: 新しい有効状態（bool）
    #   ]
    #   戻り値: [ToolRegistry: 有効状態だけ変えた新しい登録簿]
    #   エラー: [ValueError: 未知のツールID、または enabled が bool でない場合]
    # }
    def with_enabled(self, tool_id: str, enabled: bool) -> "ToolRegistry":
        self.get(tool_id)
        changed = tuple(
            ToolEntry(entry.id, entry.label_key, enabled, entry.settings_keys)
            if entry.id == tool_id
            else entry
            for entry in self.entries
        )
        return ToolRegistry(changed)
