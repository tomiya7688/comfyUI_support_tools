from __future__ import annotations

import unittest

from scripts.backend.random_image_options import resolve_random_image_options


# {
#   責務: [RandomImageOptionsTests: Random Imageのoptional機能の解決順序と既定値を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class RandomImageOptionsTests(unittest.TestCase):
    # {
    #   責務: [test_missing_values_default_to_off: 保存値も上書きも無い時に全機能がOFFになることを検証する]
    #   処理: [空の設定で解決し、全機能がFalseになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_values_default_to_off(self):
        result = resolve_random_image_options({})
        self.assertEqual(set(result.values()), {False})
        self.assertEqual(len(result), 3)

    # {
    #   責務: [test_saved_value_is_used_without_override: 保存済みの値が上書き無しで使われることを検証する]
    #   処理: [保存値をTrueにして解決し、対応する機能だけTrueになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_saved_value_is_used_without_override(self):
        result = resolve_random_image_options({"enable_nsfw_mosaic": True})
        self.assertTrue(result["random_image.nsfw_mosaic"])
        self.assertFalse(result["random_image.prompt_correction"])

    # {
    #   責務: [test_per_run_override_wins_over_saved: 実行単位の上書きが保存値より優先されることを検証する]
    #   処理: [保存値をTrueにし、実行単位の上書きをFalseにして、Falseになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_per_run_override_wins_over_saved(self):
        result = resolve_random_image_options(
            {"enable_failure_isolation": True},
            {"random_image.failure_isolation": False},
        )
        self.assertFalse(result["random_image.failure_isolation"])

    # {
    #   責務: [test_per_run_override_can_enable_without_saved: 保存値が無くても実行単位の上書きでONにできることを検証する]
    #   処理: [保存値なしで実行単位の上書きをTrueにし、Trueになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_per_run_override_can_enable_without_saved(self):
        result = resolve_random_image_options({}, {"random_image.nsfw_mosaic": True})
        self.assertTrue(result["random_image.nsfw_mosaic"])

    # {
    #   責務: [test_application_override_wins_over_saved: アプリ単位の上書きが保存値より優先されることを検証する]
    #   処理: [保存値をTrueにし、アプリ単位の上書きをFalseにして、Falseになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_application_override_wins_over_saved(self):
        result = resolve_random_image_options(
            {"enable_nsfw_mosaic": True},
            application={"random_image.nsfw_mosaic": False},
        )
        self.assertFalse(result["random_image.nsfw_mosaic"])

    # {
    #   責務: [test_per_run_override_wins_over_application: 実行単位の上書きがアプリ単位より優先されることを検証する]
    #   処理: [アプリ単位をFalse、実行単位をTrueにして、Trueになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_per_run_override_wins_over_application(self):
        result = resolve_random_image_options(
            {},
            per_run={"random_image.prompt_correction": True},
            application={"random_image.prompt_correction": False},
        )
        self.assertTrue(result["random_image.prompt_correction"])


if __name__ == "__main__":
    unittest.main()
