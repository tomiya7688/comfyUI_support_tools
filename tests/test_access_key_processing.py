from __future__ import annotations

import unittest

from comfyui_support_tools.applications.main_gui.ui.processing.access_key_processing import (
    AccessKeySpec,
    display_access_key_label,
    find_access_key_conflicts,
    normalize_access_key,
    resolve_access_key,
)

# 共通のメニュー定義（scope: menu）
MENU_SPECS = (
    AccessKeySpec("menu", "file.save", "Save", "s"),
    AccessKeySpec("menu", "file.open", "Open", "O"),
    AccessKeySpec("menu", "edit.undo", "Undo", "U"),
)


# {
#   責務: [NormalizeAccessKeyTests: アクセスキー文字の正規化と検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class NormalizeAccessKeyTests(unittest.TestCase):
    # {
    #   責務: [test_lowercase_letter_is_uppercased: 小文字が大文字へ正規化されることを確認する]
    #   処理: [
    #     1: 小文字fを正規化する
    #     2: 大文字Fになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_lowercase_letter_is_uppercased(self) -> None:
        self.assertEqual(normalize_access_key("f"), "F")

    # {
    #   責務: [test_surrounding_spaces_are_removed: 前後の空白が取り除かれることを確認する]
    #   処理: [
    #     1: 空白付きのeを正規化する
    #     2: Eになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_surrounding_spaces_are_removed(self) -> None:
        self.assertEqual(normalize_access_key(" e "), "E")

    # {
    #   責務: [test_digit_is_accepted: 数字1文字が許可されることを確認する]
    #   処理: [
    #     1: 数字9を正規化する
    #     2: 9のまま返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_digit_is_accepted(self) -> None:
        self.assertEqual(normalize_access_key("9"), "9")

    # {
    #   責務: [test_invalid_values_are_rejected: 空・複数文字・非ASCII・記号が拒否されることを確認する]
    #   処理: [
    #     1: 不正な値の一覧を順に正規化する
    #     2: 各値でValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_values_are_rejected(self) -> None:
        for value in ("", "AB", "é", "F4", "-", "  "):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    normalize_access_key(value)


# {
#   責務: [ConflictDetectionTests: 同一scopeの重複と予約キーとの衝突検出を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ConflictDetectionTests(unittest.TestCase):
    # {
    #   責務: [test_no_conflict_for_distinct_keys: 重複が無ければ衝突が無いことを確認する]
    #   処理: [
    #     1: 重複の無いメニュー定義で衝突検出する
    #     2: 空のタプルになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_conflict_for_distinct_keys(self) -> None:
        self.assertEqual(find_access_key_conflicts(MENU_SPECS), ())

    # {
    #   責務: [test_duplicate_key_in_same_scope_is_reported: 同一scopeの重複が検出されることを確認する]
    #   処理: [
    #     1: 同じFを大文字小文字違いで2件定義する
    #     2: duplicate衝突が1件、両Action IDを含むことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_key_in_same_scope_is_reported(self) -> None:
        specs = (
            AccessKeySpec("menu", "file.save", "Save", "F"),
            AccessKeySpec("menu", "file.open", "Open", "f"),
        )
        conflicts = find_access_key_conflicts(specs)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].scope, "menu")
        self.assertEqual(conflicts[0].access_key, "F")
        self.assertEqual(conflicts[0].action_ids, ("file.save", "file.open"))
        self.assertEqual(conflicts[0].reason, "duplicate")

    # {
    #   責務: [test_same_key_in_different_scopes_is_allowed: 異なるscopeの同一文字が許可されることを確認する]
    #   処理: [
    #     1: menuとpanelで同じSを定義する
    #     2: 衝突が無いことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_key_in_different_scopes_is_allowed(self) -> None:
        specs = (
            AccessKeySpec("menu", "file.save", "Save", "S"),
            AccessKeySpec("panel", "library.search", "Search", "S"),
        )
        self.assertEqual(find_access_key_conflicts(specs), ())

    # {
    #   責務: [test_reserved_key_conflict_is_reported: 予約キーとの衝突がreservedとして検出されることを確認する]
    #   処理: [
    #     1: 小文字xを定義し、予約集合にXを渡す
    #     2: reserved衝突が1件、該当Action IDを含むことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_reserved_key_conflict_is_reported(self) -> None:
        specs = (AccessKeySpec("menu", "help.about", "About", "x"),)
        conflicts = find_access_key_conflicts(specs, reserved={"X"})
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].reason, "reserved")
        self.assertEqual(conflicts[0].action_ids, ("help.about",))

    # {
    #   責務: [test_invalid_key_in_specs_raises: 定義内の不正なキーが例外になることを確認する]
    #   処理: [
    #     1: F10を含む定義で衝突検出する
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_key_in_specs_raises(self) -> None:
        specs = (AccessKeySpec("menu", "file.save", "Save", "F10"),)
        with self.assertRaises(ValueError):
            find_access_key_conflicts(specs)


# {
#   責務: [ResolveAccessKeyTests: キーからAction IDへの解決と拒否条件を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ResolveAccessKeyTests(unittest.TestCase):
    # {
    #   責務: [test_key_resolves_to_action_id_in_scope: 同一scopeのキーがAction IDへ解決されることを確認する]
    #   処理: [
    #     1: menuのoキーを解決する
    #     2: file.openになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_key_resolves_to_action_id_in_scope(self) -> None:
        self.assertEqual(resolve_access_key(MENU_SPECS, "menu", "o"), "file.open")

    # {
    #   責務: [test_unknown_key_returns_none: 定義の無いキーが解決されないことを確認する]
    #   処理: [
    #     1: menuのZを解決する
    #     2: Noneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_key_returns_none(self) -> None:
        self.assertIsNone(resolve_access_key(MENU_SPECS, "menu", "Z"))

    # {
    #   責務: [test_other_scope_does_not_match: 別scopeの定義が一致しないことを確認する]
    #   処理: [
    #     1: panelのscopeでOを解決する
    #     2: Noneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_other_scope_does_not_match(self) -> None:
        self.assertIsNone(resolve_access_key(MENU_SPECS, "panel", "O"))

    # {
    #   責務: [test_disabled_action_is_not_resolved: 無効化された定義が解決されないことを確認する]
    #   処理: [
    #     1: enabled=Falseの定義を作る
    #     2: Sで解決してNoneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_disabled_action_is_not_resolved(self) -> None:
        specs = (AccessKeySpec("menu", "file.save", "Save", "S", enabled=False),)
        self.assertIsNone(resolve_access_key(specs, "menu", "S"))

    # {
    #   責務: [test_ambiguous_key_raises: 同一scopeで複数一致した場合に例外になることを確認する]
    #   処理: [
    #     1: 同じSを持つ2件の定義を作る
    #     2: Sで解決してValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ambiguous_key_raises(self) -> None:
        specs = (
            AccessKeySpec("menu", "file.save", "Save", "S"),
            AccessKeySpec("menu", "file.search", "Search", "S"),
        )
        with self.assertRaises(ValueError):
            resolve_access_key(specs, "menu", "S")


# {
#   責務: [DisplayLabelTests: 表示ラベルの下線位置と「ラベル(キー)」形式を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class DisplayLabelTests(unittest.TestCase):
    # {
    #   責務: [test_key_inside_latin_label_is_underlined: ラベル先頭の一致文字に下線位置が付くことを確認する]
    #   処理: [
    #     1: Fileラベルにfを割り当てて表示ラベルを作る
    #     2: 文字列が変わらず、下線位置が0になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_key_inside_latin_label_is_underlined(self) -> None:
        display = display_access_key_label("File", "f")
        self.assertEqual(display.text, "File")
        self.assertEqual(display.underline, 0)

    # {
    #   責務: [test_key_later_in_label_is_underlined_at_first_match: 途中の最初の一致文字に下線位置が付くことを確認する]
    #   処理: [
    #     1: Open Fileラベルにfを割り当てて表示ラベルを作る
    #     2: 下線位置が5になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_key_later_in_label_is_underlined_at_first_match(self) -> None:
        display = display_access_key_label("Open File", "f")
        self.assertEqual(display.text, "Open File")
        self.assertEqual(display.underline, 5)

    # {
    #   責務: [test_japanese_label_gets_key_suffix: 日本語ラベルに「(キー)」が付くことを確認する]
    #   処理: [
    #     1: ファイルラベルにFを割り当てて表示ラベルを作る
    #     2: 「ファイル(F)」になり、下線位置が-1になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_japanese_label_gets_key_suffix(self) -> None:
        display = display_access_key_label("ファイル", "F")
        self.assertEqual(display.text, "ファイル(F)")
        self.assertEqual(display.underline, -1)

    # {
    #   責務: [test_invalid_key_raises: 不正なキーで表示ラベル生成が例外になることを確認する]
    #   処理: [
    #     1: 空のキーで表示ラベルを作る
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_key_raises(self) -> None:
        with self.assertRaises(ValueError):
            display_access_key_label("ファイル", "")


if __name__ == "__main__":
    unittest.main()
