"""設定の検証・既定値の解決・差分の算出（純粋ロジック）の検証テスト。"""

import unittest

from src.comfyui_support_tools.shared.settings_resolution import (
    KIND_INVALID_VALUE,
    KIND_UNKNOWN_KEY,
    SettingChange,
    SettingSpec,
    check_settings,
    diff_settings,
    resolve_settings,
    validate_value,
)


# {
#   責務: [_sample_specs: 検証に使う共通の設定項目の定義の列を作る]
#   処理: [1: bool・int（範囲つき）・str（選択肢つき）の3項目を登録順に返す]
#   引数: []
#   戻り値: [tuple[SettingSpec, ...]: 登録順の設定項目の定義]
# }
def _sample_specs() -> tuple[SettingSpec, ...]:
    return (
        SettingSpec("touka.enabled", bool, True),
        SettingSpec("touka.threshold", int, 128, minimum=0, maximum=255),
        SettingSpec("touka.mode", str, "auto", choices=("auto", "manual")),
    )


# {
# 責務: [ SettingSpecTest: 設定項目の定義（SettingSpec）の不正な入力の拒否を確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class SettingSpecTest(unittest.TestCase):
    # {
    #   責務: [test_rejects_invalid_definitions: 不正なキー・型・範囲・既定値の定義を拒否することを確かめる]
    #   処理: [
    #     1: 空のキー、未対応の型、int 以外の範囲、下限が上限を超える範囲を拒否する
    #     2: 既定値が定義に合わない場合（型違い・選択肢外）を拒否する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_rejects_invalid_definitions(self) -> None:
        with self.assertRaises(ValueError):
            SettingSpec("", bool, True)
        with self.assertRaises(ValueError):
            SettingSpec("k", float, 1.0)
        with self.assertRaises(ValueError):
            SettingSpec("k", str, "a", minimum=0)
        with self.assertRaises(ValueError):
            SettingSpec("k", int, 5, minimum=10, maximum=1)
        with self.assertRaises(ValueError):
            SettingSpec("k", int, "5")
        with self.assertRaises(ValueError):
            SettingSpec("k", str, "x", choices=("a", "b"))

    # {
    #   責務: [test_choices_are_normalized_to_tuple: 選択肢がリストで渡されてもタプルとして保持されることを確かめる]
    #   処理: [1: リストで選択肢を渡した定義の choices がタプルになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_choices_are_normalized_to_tuple(self) -> None:
        spec = SettingSpec("k", str, "a", choices=["a", "b"])
        self.assertEqual(spec.choices, ("a", "b"))


# {
# 責務: [ ValidateValueTest: 設定値の型・範囲・選択肢の検証を確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class ValidateValueTest(unittest.TestCase):
    # {
    #   責務: [test_bool_is_not_accepted_as_int: int 指定の設定に bool を渡すと拒否されることを確かめる]
    #   処理: [1: True を int 設定に渡すと問題になり、int 値は問題にならないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_bool_is_not_accepted_as_int(self) -> None:
        spec = SettingSpec("n", int, 1)
        self.assertIsNotNone(validate_value(spec, True))
        self.assertIsNone(validate_value(spec, 3))

    # {
    #   責務: [test_range_and_choices_are_checked: 範囲の下限・上限と選択肢の境界を確かめる]
    #   処理: [
    #     1: 範囲の下限と上限の境界値は通り、その外側は問題になることを確認する
    #     2: 選択肢に無い値は問題になり、選択肢にある値は通ることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_range_and_choices_are_checked(self) -> None:
        threshold = SettingSpec("t", int, 1, minimum=0, maximum=255)
        self.assertIsNone(validate_value(threshold, 0))
        self.assertIsNone(validate_value(threshold, 255))
        self.assertIsNotNone(validate_value(threshold, -1))
        self.assertIsNotNone(validate_value(threshold, 256))
        mode = SettingSpec("m", str, "a", choices=("a", "b"))
        self.assertIsNone(validate_value(mode, "b"))
        self.assertIsNotNone(validate_value(mode, "c"))


# {
# 責務: [ CheckSettingsTest: 設定値の検査が問題を例外でなくデータとして返すことを確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class CheckSettingsTest(unittest.TestCase):
    # {
    #   責務: [test_reports_unknown_and_invalid_as_data: 未知のキーと不正な値を例外でなくデータとして返すことを確かめる]
    #   処理: [
    #     1: 未知のキーと範囲外の値を含む設定値を検査する
    #     2: 2件の問題が設定値の順に、種類とキー付きで返ることを確認する
    #     3: 問題の無い設定値では空のタプルになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_reports_unknown_and_invalid_as_data(self) -> None:
        issues = check_settings(
            _sample_specs(),
            {"touka.threshold": 999, "touka.unknown": 1},
        )
        self.assertEqual(
            [(issue.kind, issue.key) for issue in issues],
            [
                (KIND_INVALID_VALUE, "touka.threshold"),
                (KIND_UNKNOWN_KEY, "touka.unknown"),
            ],
        )
        self.assertEqual(check_settings(_sample_specs(), {"touka.enabled": False}), ())

    # {
    #   責務: [test_duplicate_spec_keys_are_rejected: 同じキーの定義が複数あると検査が拒否することを確かめる]
    #   処理: [1: 同じキーの定義を2つ渡すと ValueError になることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_duplicate_spec_keys_are_rejected(self) -> None:
        specs = (SettingSpec("k", bool, True), SettingSpec("k", bool, False))
        with self.assertRaises(ValueError):
            check_settings(specs, {})


# {
# 責務: [ ResolveSettingsTest: 既定値の解決と入力の不変性を確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class ResolveSettingsTest(unittest.TestCase):
    # {
    #   責務: [test_fills_defaults_in_spec_order: 省いたキーに既定値が入り、定義の登録順になることを確かめる]
    #   処理: [
    #     1: 一部だけ指定した設定を解決し、残りに既定値が入ることを確認する
    #     2: 結果のキー順が定義の登録順と一致することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_fills_defaults_in_spec_order(self) -> None:
        resolved = resolve_settings(_sample_specs(), {"touka.mode": "manual"})
        self.assertEqual(
            resolved,
            {"touka.enabled": True, "touka.threshold": 128, "touka.mode": "manual"},
        )
        self.assertEqual(list(resolved), ["touka.enabled", "touka.threshold", "touka.mode"])

    # {
    #   責務: [test_does_not_mutate_input: 解決が引数の設定値を変えないことを確かめる]
    #   処理: [1: 既定値を補って解決しても、渡した辞書の内容が変わらないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_does_not_mutate_input(self) -> None:
        given = {"touka.threshold": 10}
        resolve_settings(_sample_specs(), given)
        self.assertEqual(given, {"touka.threshold": 10})

    # {
    #   責務: [test_invalid_input_raises: 不正な設定値の解決が ValueError になることを確かめる]
    #   処理: [1: 未知のキーと選択肢外の値をそれぞれ渡し、ValueError になることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_invalid_input_raises(self) -> None:
        with self.assertRaises(ValueError):
            resolve_settings(_sample_specs(), {"touka.unknown": 1})
        with self.assertRaises(ValueError):
            resolve_settings(_sample_specs(), {"touka.mode": "other"})


# {
# 責務: [ DiffSettingsTest: 設定の差分算出を確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class DiffSettingsTest(unittest.TestCase):
    # {
    #   責務: [test_reports_changed_added_and_removed_keys: 変わった・増えた・消えた項目だけを差分として返すことを確かめる]
    #   処理: [
    #     1: 値の変わったキー、新しく増えたキー、無くなったキーを含む差分を算出する
    #     2: 変わらないキーは差分に含まれないことを確認する
    #     3: 変更前のキー順に続けて新規のキーが並ぶことを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_reports_changed_added_and_removed_keys(self) -> None:
        before = {"a": 1, "b": "x", "gone": True}
        after = {"a": 2, "b": "x", "new": "y"}
        changes = diff_settings(before, after)
        self.assertEqual(
            changes,
            (
                SettingChange("a", 1, 2),
                SettingChange("gone", True, None),
                SettingChange("new", None, "y"),
            ),
        )

    # {
    #   責務: [test_no_change_gives_empty: 同じ設定同士の差分が空になることを確かめる]
    #   処理: [1: 同一内容の2つの設定の差分が空のタプルになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_no_change_gives_empty(self) -> None:
        config = resolve_settings(_sample_specs(), {"touka.threshold": 1})
        self.assertEqual(diff_settings(config, dict(config)), ())


# {
# 責務: [ FakeSettingExtensionTest: 偽の設定項目の追加が解決と検査に載ることを確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class FakeSettingExtensionTest(unittest.TestCase):
    # {
    #   責務: [test_added_fake_setting_is_resolved_and_checked: 偽の設定項目を1つ足すだけで解決と検査に載ることを確かめる]
    #   処理: [
    #     1: 既存の定義に偽の設定項目を1件足した列を作る
    #     2: 偽の項目の既定値が解決結果に入り、不正な値は拒否されることを確認する
    #     3: 既存の項目の解決結果は変わらないことを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_added_fake_setting_is_resolved_and_checked(self) -> None:
        specs = _sample_specs() + (SettingSpec("fake.level", int, 3, minimum=1, maximum=5),)
        resolved = resolve_settings(specs, {})
        self.assertEqual(resolved["fake.level"], 3)
        self.assertEqual(resolved["touka.threshold"], 128)
        with self.assertRaises(ValueError):
            resolve_settings(specs, {"fake.level": 9})


# {
# 責務: [ IteratorSpecsAndTypedDiffTest: iterator の定義の扱いと、型違いの差分検出を確かめる ]
# フィールド: [ なし: unittest.TestCaseの標準状態のみを使う ]
# }
class IteratorSpecsAndTypedDiffTest(unittest.TestCase):
    # {
    #   責務: [test_iterator_specs_fill_defaults: iterator で渡された定義でも既定値が抜けないことを確かめる]
    #   処理: [
    #     1: 1件の定義を iterator にして解決する
    #     2: 既定値が解決結果に入ることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_iterator_specs_fill_defaults(self) -> None:
        resolved = resolve_settings(iter([SettingSpec("enabled", bool, True)]), {})
        self.assertEqual(resolved, {"enabled": True})

    # {
    #   責務: [test_generator_specs_are_read_once: generator の定義を一度だけ読んで検査と既定値に共有することを確かめる]
    #   処理: [
    #     1: 2件の定義を generator にして、値を指定して解決する
    #     2: 両方の既定値が入り、指定値で上書きされることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_generator_specs_are_read_once(self) -> None:
        specs = (spec for spec in _sample_specs())
        resolved = resolve_settings(specs, {"touka.threshold": 7})
        self.assertEqual(resolved["touka.enabled"], True)
        self.assertEqual(resolved["touka.threshold"], 7)
        self.assertEqual(resolved["touka.mode"], "auto")

    # {
    #   責務: [test_bool_to_int_change_is_detected: True から 1 への型違いを変更として検出することを確かめる]
    #   処理: [
    #     1: 値は == で等しいが型が違う組を比べる
    #     2: SettingChange が1件だけ返ることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_bool_to_int_change_is_detected(self) -> None:
        changes = diff_settings({"k": True}, {"k": 1})
        self.assertEqual(changes, (SettingChange("k", True, 1),))

    # {
    #   責務: [test_none_to_none_is_not_a_change: None と None が変更にならないことを確かめる]
    #   処理: [
    #     1: 両方に None が入った同じキーを比べる
    #     2: 変更が空であることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 期待どおりなら何も返さない]
    # }
    def test_none_to_none_is_not_a_change(self) -> None:
        self.assertEqual(diff_settings({"k": None}, {"k": None}), ())


if __name__ == "__main__":
    unittest.main()
