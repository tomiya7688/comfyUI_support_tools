from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.start_webui_settings import StartWebUISettings
from scripts.backend.start_webui_launch import build_launch_command, parse_launch_args


# {
#   責務: [StartWebUISettingsTests: 起動設定の契約と起動引数の組立を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class StartWebUISettingsTests(unittest.TestCase):
    # {
    #   責務: [test_defaults_match_legacy_tk_defaults: 既定値が従来のTk初期値と一致することを検証する]
    #   処理: [既定構築した値の各項目を従来値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_defaults_match_legacy_tk_defaults(self):
        settings = StartWebUISettings()
        self.assertEqual((settings.cpu, settings.ram, settings.low_priority), ("4", "", True))
        self.assertEqual((settings.soft_stop, settings.hard_kill), ("4.0", "2.0"))

    # {
    #   責務: [test_preset_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetのキー集合を従来の6キーと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preset_keys_are_unchanged(self):
        self.assertEqual(
            set(StartWebUISettings().to_preset()),
            {"cpu", "ram", "low_priority", "soft_stop", "hard_kill", "flags"},
        )

    # {
    #   責務: [test_round_trip_keeps_values: 保存した値を読み直しても同じになることを検証する]
    #   処理: [任意値をto_presetしてfrom_presetし、元の値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_round_trip_keeps_values(self):
        original = StartWebUISettings(
            cpu="8", ram="16", low_priority=False, soft_stop="1.5", hard_kill="3", flags="--api"
        )
        restored = StartWebUISettings.from_preset(original.to_preset(), StartWebUISettings())
        self.assertEqual(restored, original)

    # {
    #   責務: [test_from_preset_coerces_and_keeps_missing: 数値の文字列化と欠損時の現在値を検証する]
    #   処理: [数値のcpuと欠損のramを含むdictを読み、cpuは文字列、ramは現在値になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_coerces_and_keeps_missing(self):
        current = StartWebUISettings(ram="12")
        restored = StartWebUISettings.from_preset({"cpu": 6, "low_priority": 0}, current)
        self.assertEqual(restored.cpu, "6")
        self.assertEqual(restored.ram, "12")
        self.assertFalse(restored.low_priority)

    # {
    #   責務: [test_parse_launch_args_handles_blank_ram: 空のRAM上限をNoneとして扱い、フラグを分割することを検証する]
    #   処理: [空白のRAMとフラグ2つを含む設定を解析し、各値を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_launch_args_handles_blank_ram(self):
        settings = StartWebUISettings(cpu=" 2 ", ram=" ", flags=" --lowvram  --api ")
        self.assertEqual(
            parse_launch_args(settings), (["--lowvram", "--api"], 2, None, True, 4.0, 2.0)
        )

    # {
    #   責務: [test_parse_launch_args_rejects_invalid_numbers: 数値でない入力をValueErrorにすることを検証する]
    #   処理: [CPU数に小数やRAM上限に文字列を入れてValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_launch_args_rejects_invalid_numbers(self):
        with self.assertRaises(ValueError):
            parse_launch_args(StartWebUISettings(cpu="2.5"))
        with self.assertRaises(ValueError):
            parse_launch_args(StartWebUISettings(ram="big"))

    # {
    #   責務: [test_build_launch_command_orders_parts: 起動コマンドが実行ファイル・スクリプト・フラグの順になることを検証する]
    #   処理: [2つのフラグを含めて組み立て、順序を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_launch_command_orders_parts(self):
        self.assertEqual(
            build_launch_command("py", "launch.py", ["--api"]), ["py", "launch.py", "--api"]
        )


if __name__ == "__main__":
    unittest.main()
