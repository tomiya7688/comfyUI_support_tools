from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.tag_to_prompt_settings import TagToPromptSettings
from scripts.backend.tag_prompt_formatter import compose_prompt, normalize_tags


# {
#   責務: [TagToPromptSettingsTests: タグ整形タブ設定のキー互換と整形の純粋関数を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class TagToPromptSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys(self):
        self.assertEqual(
            set(TagToPromptSettings().to_preset()),
            {"input_file", "output_file", "prefix", "suffix", "source"},
        )

    # {
    #   責務: [test_from_preset_empty_keeps_current: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [現在値を持つ設定と空dictからfrom_presetし、現在値と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_empty_keeps_current(self):
        current = TagToPromptSettings(
            input_file="a.txt", output_file="o.txt", prefix="p", suffix="s", source="x"
        )
        self.assertEqual(TagToPromptSettings.from_preset({}, current), current)

    # {
    #   責務: [test_normalize_tags_ignores_underscore_and_case: アンダースコアと大小文字の違いを同一タグとして扱うことを検証する]
    #   処理: [表記違いの同一タグを含む文字列を渡し、初出の1件だけが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_normalize_tags_ignores_underscore_and_case(self):
        self.assertEqual(
            normalize_tags("1girl, Blue_Hair\nblue hair,,smile"), ["1girl", "Blue_Hair", "smile"]
        )

    # {
    #   責務: [test_compose_prompt_skips_empty_parts: 空の先頭・末尾を出力に含めないことを検証する]
    #   処理: [先頭と末尾が空白だけの場合に、タグ列だけが連結されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compose_prompt_skips_empty_parts(self):
        self.assertEqual(compose_prompt("  ", ["a", "b"], ""), "a, b")


if __name__ == "__main__":
    unittest.main()
