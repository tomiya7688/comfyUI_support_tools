"""ツール定義の登録簿・検索・整合性検査（純粋ロジック）の検証テスト。"""

import unittest

from src.comfyui_support_tools.shared.tool_registry import (
    KIND_DUPLICATE_ID,
    KIND_DUPLICATE_SETTINGS_KEY,
    KIND_MISSING_LABEL_KEY,
    KIND_MISSING_SETTINGS_KEY,
    ToolEntry,
    ToolRegistry,
    check_consistency,
)


# {
#   責務: [_sample_entries: 検証に使う共通のツール定義の列を作る]
#   処理: [1: 有効・無効が混ざった3件のToolEntryを登録順に返す]
#   引数: []
#   戻り値: [tuple[ToolEntry, ...]: 登録順のツール定義]
# }
def _sample_entries() -> tuple[ToolEntry, ...]:
    return (
        ToolEntry("ZipperTab", "tool.zipper", True, ("archive.zip",)),
        ToolEntry("ToukaTab", "tool.touka", False, ("image.touka", "image.touka_extra")),
        ToolEntry("CharacterTab", "tool.character"),
    )


# {
#   責務: [ToolEntryValidationTests: ToolEntryが構造の誤りを例外にすることを確かめる]
#   フィールド: []
# }
class ToolEntryValidationTests(unittest.TestCase):
    # {
    #   責務: [test_defaults_and_settings_keys_are_tuple: 既定値と settings_keys のタプル化を確かめる]
    #   処理: [
    #     1: 引数を省いた定義の既定値（有効・空のsettingsキー）を確かめる
    #     2: リストで渡した settings_keys がタプルに正規化されることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_defaults_and_settings_keys_are_tuple(self) -> None:
        entry = ToolEntry("A", "label.a")
        self.assertTrue(entry.enabled)
        self.assertEqual(entry.settings_keys, ())
        listed = ToolEntry("B", "label.b", True, ["x.y"])
        self.assertEqual(listed.settings_keys, ("x.y",))
        hash(listed)

    # {
    #   責務: [test_rejects_empty_or_wrong_fields: 空の項目・非bool・文字列のsettings_keysを拒否することを確かめる]
    #   処理: [
    #     1: 空の id・label_key を拒否することを確かめる
    #     2: 非 bool の enabled を拒否することを確かめる
    #     3: 文字列で渡された settings_keys と空のsettingsキーを拒否することを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_empty_or_wrong_fields(self) -> None:
        with self.assertRaises(ValueError):
            ToolEntry("", "label.a")
        with self.assertRaises(ValueError):
            ToolEntry("A", "")
        with self.assertRaises(ValueError):
            ToolEntry("A", "label.a", "yes")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ToolEntry("A", "label.a", True, "x.y")
        with self.assertRaises(ValueError):
            ToolEntry("A", "label.a", True, ("",))


# {
#   責務: [ToolRegistryLookupTests: 登録簿の検索・有効状態・settingsキーの所有者を確かめる]
#   フィールド: []
# }
class ToolRegistryLookupTests(unittest.TestCase):
    # {
    #   責務: [test_lookup_keeps_registration_order: ID検索と登録順の一覧を確かめる]
    #   処理: [
    #     1: 登録簿からIDで定義を引けることを確かめる
    #     2: 未知のIDは find が None、get が ValueError になることを確かめる
    #     3: ids と enabled_ids が登録順のタプルになることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_lookup_keeps_registration_order(self) -> None:
        registry = ToolRegistry(_sample_entries())
        self.assertEqual(registry.get("ToukaTab").label_key, "tool.touka")
        self.assertIsNone(registry.find("Missing"))
        with self.assertRaises(ValueError):
            registry.get("Missing")
        self.assertEqual(registry.ids(), ("ZipperTab", "ToukaTab", "CharacterTab"))
        self.assertEqual(registry.enabled_ids(), ("ZipperTab", "CharacterTab"))

    # {
    #   責務: [test_settings_key_owner: settingsキーから持ち主のツールIDを引けることを確かめる]
    #   処理: [
    #     1: 複数のキーを持つツールのキーから持ち主を引けることを確かめる
    #     2: 持ち主の無いキーは None になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_settings_key_owner(self) -> None:
        registry = ToolRegistry(_sample_entries())
        self.assertEqual(registry.owner_of_settings_key("image.touka_extra"), "ToukaTab")
        self.assertIsNone(registry.owner_of_settings_key("none.key"))

    # {
    #   責務: [test_with_enabled_returns_new_registry: 有効状態の変更が新しい登録簿だけに反映されることを確かめる]
    #   処理: [
    #     1: 無効なツールを有効にした新しい登録簿を作る
    #     2: 新しい登録簿では有効になり、元の登録簿は変わらないことを確かめる
    #     3: 未知のIDは ValueError になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_with_enabled_returns_new_registry(self) -> None:
        original = ToolRegistry(_sample_entries())
        changed = original.with_enabled("ToukaTab", True)
        self.assertIn("ToukaTab", changed.enabled_ids())
        self.assertNotIn("ToukaTab", original.enabled_ids())
        with self.assertRaises(ValueError):
            original.with_enabled("Missing", True)


# {
#   責務: [ToolRegistryIntegrityTests: 登録簿の構築時に重複が拒否されることを確かめる]
#   フィールド: []
# }
class ToolRegistryIntegrityTests(unittest.TestCase):
    # {
    #   責務: [test_rejects_duplicate_id: 同じIDの定義を拒否することを確かめる]
    #   処理: [1: 同じIDの2件を渡して ValueError になることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_duplicate_id(self) -> None:
        with self.assertRaises(ValueError):
            ToolRegistry((ToolEntry("A", "l.a"), ToolEntry("A", "l.b")))

    # {
    #   責務: [test_rejects_duplicate_settings_key: 別のツールが同じsettingsキーを持つことを拒否することを確かめる]
    #   処理: [1: 異なるIDで同じsettingsキーを持つ2件を渡して ValueError になることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_duplicate_settings_key(self) -> None:
        with self.assertRaises(ValueError):
            ToolRegistry(
                (
                    ToolEntry("A", "l.a", True, ("shared.key",)),
                    ToolEntry("B", "l.b", True, ("shared.key",)),
                )
            )

    # {
    #   責務: [test_rejects_non_entry: ToolEntry 以外の要素を拒否することを確かめる]
    #   処理: [1: 文字列を要素にした登録簿が ValueError になることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_entry(self) -> None:
        with self.assertRaises(ValueError):
            ToolRegistry(("not an entry",))  # type: ignore[arg-type]


# {
#   責務: [ConsistencyCheckTests: 整合性検査が問題をデータとして返すことを確かめる]
#   フィールド: []
# }
class ConsistencyCheckTests(unittest.TestCase):
    # {
    #   責務: [test_clean_registry_has_no_issues: 問題の無い定義では空の一覧になることを確かめる]
    #   処理: [1: 既知の参照をすべて満たす定義で検査し、問題が空であることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_clean_registry_has_no_issues(self) -> None:
        issues = check_consistency(
            _sample_entries(),
            known_label_keys={"tool.zipper", "tool.touka", "tool.character"},
            known_settings_keys={"archive.zip", "image.touka", "image.touka_extra"},
        )
        self.assertEqual(issues, ())

    # {
    #   責務: [test_reports_duplicates_as_data: 重複を例外ではなく問題の一覧として返すことを確かめる]
    #   処理: [
    #     1: 同じIDと同じsettingsキーを含む定義で検査する
    #     2: 例外にならず、重複の種類の問題が返ることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_reports_duplicates_as_data(self) -> None:
        issues = check_consistency(
            (
                ToolEntry("A", "l.a", True, ("k.1",)),
                ToolEntry("A", "l.b", True, ("k.1",)),
            )
        )
        kinds = [issue.kind for issue in issues]
        self.assertIn(KIND_DUPLICATE_ID, kinds)
        self.assertIn(KIND_DUPLICATE_SETTINGS_KEY, kinds)

    # {
    #   責務: [test_reports_missing_references_as_data: 未知の表示名キーとsettingsキーを問題として返すことを確かめる]
    #   処理: [
    #     1: 既知の集合にない表示名キーとsettingsキーを含む定義で検査する
    #     2: 参照切れの種類と対象キーが問題として返ることを確かめる
    #     3: 既知の集合を None にすると参照検査が省かれることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_reports_missing_references_as_data(self) -> None:
        entries = (ToolEntry("A", "l.missing", True, ("s.missing",)),)
        issues = check_consistency(entries, known_label_keys={"l.ok"}, known_settings_keys={"s.ok"})
        by_kind = {issue.kind: issue.subject for issue in issues}
        self.assertEqual(by_kind[KIND_MISSING_LABEL_KEY], "l.missing")
        self.assertEqual(by_kind[KIND_MISSING_SETTINGS_KEY], "s.missing")
        self.assertEqual(check_consistency(entries), ())


# {
#   責務: [ToolExtensionTests: 偽ツールの追加と改名が登録だけで扱えることを確かめる]
#   フィールド: []
# }
class ToolExtensionTests(unittest.TestCase):
    # {
    #   責務: [test_fake_tool_is_added_by_registration_only: 定義を1件足すだけで検索と検査に載ることを確かめる]
    #   処理: [
    #     1: 既存の定義の列に偽ツールの定義を1件足す
    #     2: 新しい登録簿で偽ツールが検索でき、既知の参照を満たすことを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fake_tool_is_added_by_registration_only(self) -> None:
        fake = ToolEntry("FakeTool", "tool.fake", True, ("fake.setting",))
        registry = ToolRegistry(_sample_entries() + (fake,))
        self.assertEqual(registry.get("FakeTool").settings_keys, ("fake.setting",))
        issues = check_consistency(
            registry.entries,
            known_label_keys={"tool.zipper", "tool.touka", "tool.character", "tool.fake"},
            known_settings_keys={"archive.zip", "image.touka", "image.touka_extra", "fake.setting"},
        )
        self.assertEqual(issues, ())

    # {
    #   責務: [test_rename_keeps_settings_key_owner: IDを改名しても settingsキーが同じ持ち主を指すことを確かめる]
    #   処理: [
    #     1: 同じsettingsキーを持つ定義のIDだけを変えた登録簿を作る
    #     2: settingsキーの持ち主が新しいIDになり、キー自体は変わらないことを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rename_keeps_settings_key_owner(self) -> None:
        renamed = ToolRegistry((ToolEntry("RenamedTab", "tool.zipper", True, ("archive.zip",)),))
        self.assertEqual(renamed.owner_of_settings_key("archive.zip"), "RenamedTab")


if __name__ == "__main__":
    unittest.main()
