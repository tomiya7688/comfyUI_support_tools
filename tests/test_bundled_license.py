"""Tests for the bundled license inventory (required fields, duplicates, deterministic notice)."""

import unittest

from src.comfyui_support_tools.shared.bundled_license import (
    BundledLicenseEntry,
    build_notice_text,
    validate_bundled_license_inventory,
)


# {
# 責務: [ _record: テスト用に同梱物1件分の辞書を作る ]
# 処理: [ 1: 既定の有効な値を並べる, 2: 指定された項目で上書きする ]
# 引数: [ name: 同梱物の名前, overrides: 上書きする項目 ]
# 戻り値: [ dict: 同梱物1件分の辞書 ]
# }
def _record(name: str = "sample-model", **overrides: object) -> dict:
    base: dict = {
        "name": name,
        "version": "1.0",
        "license_name": "MIT",
        "redistributable": True,
        "notice_text": "Copyright (c) Example",
    }
    base.update(overrides)
    return base


# {
# 責務: [ BundledLicenseEntryTest: 同梱物1件の値検証と辞書からの生成を検証する ]
# フィールド: [ なし（テストケースの集まり） ]
# }
class BundledLicenseEntryTest(unittest.TestCase):
    # {
    # 責務: [ test_empty_name_is_rejected: 空の名前が拒否されることを検証する ]
    # 処理: [ 1: 空白だけの名前で生成する, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_name_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BundledLicenseEntry(
                name="  ",
                version="1.0",
                license_name="MIT",
                redistributable=True,
                notice_text="n",
            )

    # {
    # 責務: [ test_redistributable_must_be_bool: 配布可否が文字列の場合に拒否されることを検証する ]
    # 処理: [ 1: 文字列"false"の配布可否で辞書から生成する, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_redistributable_must_be_bool(self) -> None:
        with self.assertRaises(ValueError):
            BundledLicenseEntry.from_mapping(_record(redistributable="false"))

    # {
    # 責務: [ test_from_mapping_reports_all_missing_keys: 欠落した必須項目を全て報告することを検証する ]
    # 処理: [ 1: 一部の項目だけの辞書を渡す, 2: 欠落した3項目の名前がメッセージに含まれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_from_mapping_reports_all_missing_keys(self) -> None:
        with self.assertRaises(ValueError) as context:
            BundledLicenseEntry.from_mapping({"name": "x", "version": "1"})
        message = str(context.exception)
        self.assertIn("license_name", message)
        self.assertIn("redistributable", message)
        self.assertIn("notice_text", message)


# {
# 責務: [ ValidateInventoryTest: 同梱物一覧の欠落・重複・一括報告を検証する ]
# フィールド: [ なし（テストケースの集まり） ]
# }
class ValidateInventoryTest(unittest.TestCase):
    # {
    # 責務: [ test_valid_inventory_returns_entries_in_input_order: 有効な一覧が入力順で返ることを検証する ]
    # 処理: [ 1: 2件の有効な辞書を検証する, 2: 返された名前の順が入力順と一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_valid_inventory_returns_entries_in_input_order(self) -> None:
        entries = validate_bundled_license_inventory([_record("b"), _record("a")])
        self.assertEqual([entry.name for entry in entries], ["b", "a"])

    # {
    # 責務: [ test_missing_required_field_is_detected: 必須項目の欠落が件番号付きで検出されることを検証する ]
    # 処理: [ 1: notice_textを削除した辞書で検証する, 2: 件番号と項目名がメッセージに含まれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_missing_required_field_is_detected(self) -> None:
        record = _record()
        del record["notice_text"]
        with self.assertRaises(ValueError) as context:
            validate_bundled_license_inventory([record])
        self.assertIn("1件目", str(context.exception))
        self.assertIn("notice_text", str(context.exception))

    # {
    # 責務: [ test_blank_required_field_is_detected: 空の必須項目が検出されることを検証する ]
    # 処理: [ 1: license_nameを空にした辞書で検証する, 2: 項目名がメッセージに含まれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_blank_required_field_is_detected(self) -> None:
        with self.assertRaises(ValueError) as context:
            validate_bundled_license_inventory([_record(license_name="")])
        self.assertIn("license_name", str(context.exception))

    # {
    # 責務: [ test_duplicate_name_is_detected_ignoring_case_and_space: 大文字小文字と空白を無視して同名を検出することを検証する ]
    # 処理: [ 1: 'Tool'と' tool 'の2件を検証する, 2: 重複名のメッセージが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_name_is_detected_ignoring_case_and_space(self) -> None:
        with self.assertRaises(ValueError) as context:
            validate_bundled_license_inventory([_record("Tool"), _record(" tool ", version="2.0")])
        self.assertIn("重複名", str(context.exception))

    # {
    # 責務: [ test_all_problems_are_reported_together: 複数の問題を1度に全て報告することを検証する ]
    # 処理: [ 1: 重複と空項目を含む一覧を検証する, 2: 重複の報告と3件目の報告が両方含まれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_all_problems_are_reported_together(self) -> None:
        with self.assertRaises(ValueError) as context:
            validate_bundled_license_inventory(
                [_record("a"), _record("a"), _record("b", license_name="")]
            )
        message = str(context.exception)
        self.assertIn("重複名", message)
        self.assertIn("3件目", message)

    # {
    # 責務: [ test_non_mapping_record_is_detected: 辞書でない件が検出されることを検証する ]
    # 処理: [ 1: 文字列を1件として検証する, 2: 1件目の報告が含まれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_mapping_record_is_detected(self) -> None:
        with self.assertRaises(ValueError) as context:
            validate_bundled_license_inventory(["not-a-mapping"])  # type: ignore[list-item]
        self.assertIn("1件目", str(context.exception))


# {
# 責務: [ BuildNoticeTextTest: 通知文の決定性・順序非依存・形式を検証する ]
# フィールド: [ なし（テストケースの集まり） ]
# }
class BuildNoticeTextTest(unittest.TestCase):
    # {
    # 責務: [ _entries: テスト用の同梱物情報を指定順で作る ]
    # 処理: [ 1: 名前ごとの辞書を用意する, 2: 指定された順に BundledLicenseEntry を作る ]
    # 引数: [ order: 作成する項目名の順 ]
    # 戻り値: [ list[BundledLicenseEntry]: 指定順の同梱物情報 ]
    # }
    def _entries(self, order: list[str]) -> list[BundledLicenseEntry]:
        records = {
            "alpha": _record("alpha", license_name="Apache-2.0"),
            "Beta": _record("Beta", version="2.1", redistributable=False),
            "gamma": _record("gamma", notice_text="line1\nline2"),
        }
        return [BundledLicenseEntry.from_mapping(records[key]) for key in order]

    # {
    # 責務: [ test_same_input_gives_same_notice: 同じ入力から同じ通知文が生成されることを検証する ]
    # 処理: [ 1: 同じ順の同梱物から2回生成する, 2: 2つの文字列が一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_notice(self) -> None:
        first = build_notice_text(self._entries(["alpha", "Beta", "gamma"]))
        second = build_notice_text(self._entries(["alpha", "Beta", "gamma"]))
        self.assertEqual(first, second)

    # {
    # 責務: [ test_notice_does_not_depend_on_input_order: 入力順に依存せず同じ通知文になることを検証する ]
    # 処理: [ 1: 正順と逆順で生成する, 2: 2つの文字列が一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_notice_does_not_depend_on_input_order(self) -> None:
        forward = build_notice_text(self._entries(["alpha", "Beta", "gamma"]))
        reverse = build_notice_text(self._entries(["gamma", "Beta", "alpha"]))
        self.assertEqual(forward, reverse)

    # {
    # 責務: [ test_notice_contains_required_lines_and_ends_with_newline: 通知文の必須行と末尾改行を検証する ]
    # 処理: [ 1: 2件の通知文を生成する, 2: 見出し・ライセンス・配布可否・並び順と末尾改行を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_notice_contains_required_lines_and_ends_with_newline(self) -> None:
        text = build_notice_text(self._entries(["alpha", "Beta"]))
        self.assertTrue(text.endswith("\n"))
        self.assertIn("## alpha 1.0", text)
        self.assertIn("- ライセンス: Apache-2.0", text)
        self.assertIn("- 配布: 可", text)
        self.assertIn("- 配布: 不可", text)
        self.assertLess(text.index("## alpha"), text.index("## Beta"))

    # {
    # 責務: [ test_multiline_notice_is_kept: 複数行の通知文が全行残ることを検証する ]
    # 処理: [ 1: 2行の通知文を持つ項目で生成する, 2: 字下げされた2行が含まれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_multiline_notice_is_kept(self) -> None:
        text = build_notice_text(self._entries(["gamma"]))
        self.assertIn("  line1\n  line2", text)

    # {
    # 責務: [ test_empty_inventory_gives_fixed_notice: 同梱物が無い時に固定の通知文が返ることを検証する ]
    # 処理: [ 1: 空の一覧で2回生成する, 2: 同一で固定文言を含むことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_inventory_gives_fixed_notice(self) -> None:
        self.assertEqual(build_notice_text([]), build_notice_text([]))
        self.assertIn("同梱物はありません", build_notice_text([]))

    # {
    # 責務: [ test_duplicate_entries_are_rejected: 同名の重複を含む通知生成が拒否されることを検証する ]
    # 処理: [ 1: alphaと大文字のALPHAを渡す, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_entries_are_rejected(self) -> None:
        entries = self._entries(["alpha"]) + [BundledLicenseEntry.from_mapping(_record("ALPHA"))]
        with self.assertRaises(ValueError):
            build_notice_text(entries)


if __name__ == "__main__":
    unittest.main()
