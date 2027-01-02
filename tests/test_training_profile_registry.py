"""Training Profile の不変データ型と登録簿の単体テスト。

学習は実行せず、プロファイルの生成検証・上書き可否・登録簿の
重複拒否、名前による取得、決定的な一覧順を確認する。
"""

import unittest
from types import MappingProxyType

from comfyui_support_tools.shared.training_profile_registry import (
    DuplicateProfileError,
    TrainingProfile,
    TrainingProfileRegistry,
    UnknownProfileError,
)


# {
#   責務: [_profile: テスト用の標準的な TrainingProfile を生成する]
#   処理: [1: 既定値と上書き可能項目を固定した TrainingProfile.create を呼ぶ]
#   引数: [
#     name: 戦略名
#     version: プロファイルのバージョン（既定は1）
#   ]
#   戻り値: [生成した TrainingProfile]
# }
def _profile(name: str, version: int = 1) -> TrainingProfile:
    return TrainingProfile.create(
        name=name,
        version=version,
        defaults={"learning_rate": 0.0001, "epochs": 10, "rank": 16},
        overridable={"learning_rate", "epochs"},
    )


# {
#   責務: [TrainingProfileTest: TrainingProfile の生成検証と不変性を確認する]
#   フィールド: [なし: テストメソッドごとに値を生成し、共有状態を持たない]
#   処理: [1: 正常な生成、読取り専用の既定値、上書き可否、不正入力の拒否を検証する]
# }
class TrainingProfileTest(unittest.TestCase):
    # {
    #   責務: [test_create_sorts_defaults_and_keeps_overridable: 既定値の名前順と上書き可能項目を確認する]
    #   処理: [1: 生成値の戦略名・版を見る 2: 既定値の並びと上書き可否を見る]
    #   引数: []
    #   戻り値: []
    # }
    def test_create_sorts_defaults_and_keeps_overridable(self):
        profile = _profile("standard")
        self.assertEqual(profile.name, "standard")
        self.assertEqual(profile.version, 1)
        self.assertEqual([key for key, _ in profile.defaults], ["epochs", "learning_rate", "rank"])
        self.assertTrue(profile.can_override("learning_rate"))
        self.assertFalse(profile.can_override("rank"))

    # {
    #   責務: [test_default_values_is_read_only: 既定値が読み取り専用で返ることを確認する]
    #   処理: [1: 既定値の Mapping を取得する 2: 読取り専用であることと値を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_default_values_is_read_only(self):
        profile = _profile("standard")
        values = profile.default_values()
        self.assertIsInstance(values, MappingProxyType)
        self.assertEqual(values["rank"], 16)
        with self.assertRaises(TypeError):
            values["rank"] = 32  # type: ignore[index]

    # {
    #   責務: [test_profile_is_immutable: 生成後の TrainingProfile が書き換えられないことを確認する]
    #   処理: [1: 版の代入を試みる 2: 代入が拒否されることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_profile_is_immutable(self):
        profile = _profile("standard")
        with self.assertRaises(AttributeError):
            profile.version = 2  # type: ignore[misc]

    # {
    #   責務: [test_equal_content_gives_equal_profiles: 同じ内容は等しく、版が違えば異なることを確認する]
    #   処理: [1: 同内容の2つを比較する 2: 版だけ違う2つを比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_equal_content_gives_equal_profiles(self):
        self.assertEqual(_profile("standard"), _profile("standard"))
        self.assertNotEqual(_profile("standard"), _profile("standard", version=2))

    # {
    #   責務: [test_rejects_invalid_name: 許可されない戦略名を拒否することを確認する]
    #   処理: [1: 空・空白・先頭記号・大文字・末尾改行・非文字列の名前で生成を試す 2: ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_name(self):
        for bad in ["", "One Shot", "-x", "UPPER", "standard\n", 3]:
            with self.subTest(name=bad):
                with self.assertRaises(ValueError):
                    _profile(bad)  # type: ignore[arg-type]

    # {
    #   責務: [test_rejects_invalid_version: 整数でない版や最小値未満の版を拒否することを確認する]
    #   処理: [1: 0・負数・bool・文字列・小数で生成を試す 2: ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_version(self):
        for bad in [0, -1, True, "1", 1.0]:
            with self.subTest(version=bad):
                with self.assertRaises(ValueError):
                    _profile("standard", version=bad)  # type: ignore[arg-type]

    # {
    #   責務: [test_rejects_override_outside_defaults: 既定値にない項目の上書き指定を拒否することを確認する]
    #   処理: [1: 既定値にない項目を上書き可能にして生成を試す 2: ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_override_outside_defaults(self):
        with self.assertRaises(ValueError):
            TrainingProfile.create(
                name="standard",
                version=1,
                defaults={"rank": 16},
                overridable={"learning_rate"},
            )

    # {
    #   責務: [test_rejects_empty_default_key: 空の項目名を既定値に含めることを拒否することを確認する]
    #   処理: [1: 空の項目名を含む既定値で生成を試す 2: ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_empty_default_key(self):
        with self.assertRaises(ValueError):
            TrainingProfile.create(name="standard", version=1, defaults={"": 1})


# {
#   責務: [TrainingProfileRegistryTest: 登録簿の登録・重複拒否・取得・決定的な一覧を確認する]
#   フィールド: [なし: テストメソッドごとに登録簿を生成し、共有状態を持たない]
#   処理: [1: 登録と取得、重複拒否、未登録の取得、名前順の一覧、空の登録簿を検証する]
# }
class TrainingProfileRegistryTest(unittest.TestCase):
    # {
    #   責務: [test_register_and_get_by_name: 登録したプロファイルを名前で取得できることを確認する]
    #   処理: [1: 登録する 2: 名前で取得し同一の値か確認する 3: 件数と所属を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_register_and_get_by_name(self):
        registry = TrainingProfileRegistry()
        profile = _profile("few-shot")
        registry.register(profile)
        self.assertIs(registry.get("few-shot"), profile)
        self.assertIn("few-shot", registry)
        self.assertEqual(len(registry), 1)

    # {
    #   責務: [test_duplicate_registration_is_rejected_and_keeps_original: 同名の再登録を拒否し元の登録を残すことを確認する]
    #   処理: [1: 登録する 2: 同名を再登録して拒否を確認する 3: 元の値と件数が残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_registration_is_rejected_and_keeps_original(self):
        registry = TrainingProfileRegistry()
        original = _profile("few-shot", version=1)
        registry.register(original)
        with self.assertRaises(DuplicateProfileError):
            registry.register(_profile("few-shot", version=2))
        self.assertIs(registry.get("few-shot"), original)
        self.assertEqual(len(registry), 1)

    # {
    #   責務: [test_get_unknown_name_raises: 未登録の戦略名の取得を失敗させることを確認する]
    #   処理: [1: 空の登録簿で取得を試す 2: UnknownProfileError と所属なしを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_get_unknown_name_raises(self):
        registry = TrainingProfileRegistry()
        with self.assertRaises(UnknownProfileError):
            registry.get("missing")
        self.assertNotIn("missing", registry)

    # {
    #   責務: [test_register_rejects_non_profile: TrainingProfile 以外の登録を拒否することを確認する]
    #   処理: [1: 文字列を登録しようとする 2: ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_register_rejects_non_profile(self):
        registry = TrainingProfileRegistry()
        with self.assertRaises(ValueError):
            registry.register("standard")  # type: ignore[arg-type]

    # {
    #   責務: [test_listing_is_sorted_by_name_regardless_of_registration_order: 一覧が登録順に依らず名前順になることを確認する]
    #   処理: [1: 同じ戦略を正順と逆順で登録する 2: 名前と一覧が両方とも名前順で一致することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_listing_is_sorted_by_name_regardless_of_registration_order(self):
        names = ["standard", "one-shot", "very-large", "few-shot", "large", "low-shot"]
        forward = TrainingProfileRegistry()
        backward = TrainingProfileRegistry()
        for name in names:
            forward.register(_profile(name))
        for name in reversed(names):
            backward.register(_profile(name))
        expected = tuple(sorted(names))
        self.assertEqual(forward.names(), expected)
        self.assertEqual(backward.names(), expected)
        self.assertEqual(tuple(p.name for p in forward.list_profiles()), expected)
        self.assertEqual(forward.list_profiles(), backward.list_profiles())

    # {
    #   責務: [test_empty_registry: 空の登録簿が空の一覧と件数0を返すことを確認する]
    #   処理: [1: 空の登録簿から名前・一覧・件数を取得する 2: いずれも空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_registry(self):
        registry = TrainingProfileRegistry()
        self.assertEqual(registry.names(), ())
        self.assertEqual(registry.list_profiles(), ())
        self.assertEqual(len(registry), 0)


if __name__ == "__main__":
    unittest.main()
