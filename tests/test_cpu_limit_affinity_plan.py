from __future__ import annotations

import dataclasses
import unittest

from comfyui_support_tools.shared.contracts.cpu_limit_settings import (
    CPU_CORES_PRESET_KEY,
    CpuLimitSettings,
)
from comfyui_support_tools.shared.cpu_limit.affinity_plan import (
    MAX_AFFINITY_CORES,
    STATUS_APPLY,
    STATUS_INVALID,
    STATUS_NONE,
    STATUS_UNSUPPORTED,
    build_affinity_plan,
    parse_cpu_cores,
)


# {
#   責務: [CpuLimitSettingsTests: CPU制限設定の既定値とプリセット変換を確認する]
#   フィールド: [なし: 各testは独立した設定値を作る]
# }
class CpuLimitSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_default_is_unlimited: 既定値が空欄（無制限）であることを確認する]
    #   処理: [
    #     1: 引数なしで設定を作る
    #     2: cpu_coresが空文字であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_default_is_unlimited(self) -> None:
        self.assertEqual(CpuLimitSettings().cpu_cores, "")

    # {
    #   責務: [test_to_preset_uses_existing_key: 保存キーが既存の cpu_cores のままであることを確認する]
    #   処理: [
    #     1: 4コアの設定を保存用dictへ変換する
    #     2: 既存キー cpu_cores で値が保存されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_to_preset_uses_existing_key(self) -> None:
        self.assertEqual(CpuLimitSettings(cpu_cores="4").to_preset(), {"cpu_cores": "4"})
        self.assertEqual(CPU_CORES_PRESET_KEY, "cpu_cores")

    # {
    #   責務: [test_from_preset_round_trip: 保存したプリセットから同じ設定を復元できることを確認する]
    #   処理: [
    #     1: 設定をプリセットへ変換する
    #     2: 空の現在値から復元する
    #     3: 元の設定と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_from_preset_round_trip(self) -> None:
        original = CpuLimitSettings(cpu_cores="6")
        restored = CpuLimitSettings.from_preset(original.to_preset(), CpuLimitSettings())
        self.assertEqual(restored, original)

    # {
    #   責務: [test_from_preset_keeps_current_when_missing_or_wrong_type: 欠けた項目と型の合わない項目で現在値を残すことを確認する]
    #   処理: [
    #     1: キーがないプリセットで現在値が残ることを確認する
    #     2: 整数の値を渡し、現在値が残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_from_preset_keeps_current_when_missing_or_wrong_type(self) -> None:
        current = CpuLimitSettings(cpu_cores="2")
        self.assertEqual(CpuLimitSettings.from_preset({}, current), current)
        self.assertEqual(CpuLimitSettings.from_preset({"cpu_cores": 4}, current), current)

    # {
    #   責務: [test_settings_are_immutable: 設定値が生成後に変更できないことを確認する]
    #   処理: [
    #     1: 設定を作る
    #     2: 値を代入し、FrozenInstanceErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_settings_are_immutable(self) -> None:
        settings = CpuLimitSettings(cpu_cores="4")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            settings.cpu_cores = "8"  # type: ignore[misc]


# {
#   責務: [ParseCpuCoresTests: 入力文字列の変換・丸め・拒否を確認する]
#   フィールド: [なし: 各testは独立した入力を使う]
# }
class ParseCpuCoresTests(unittest.TestCase):
    # {
    #   責務: [test_blank_means_unlimited: 空欄と空白だけの入力を無制限として扱うことを確認する]
    #   処理: [
    #     1: 空文字と空白だけの入力をparseする
    #     2: どちらもNoneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_blank_means_unlimited(self) -> None:
        self.assertIsNone(parse_cpu_cores("", 8))
        self.assertIsNone(parse_cpu_cores("   ", 8))

    # {
    #   責務: [test_valid_value_is_returned_as_int: 範囲内の整数を前後の空白を除いて返すことを確認する]
    #   処理: [
    #     1: " 4 " を論理CPU数8で変換する
    #     2: 4が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_value_is_returned_as_int(self) -> None:
        self.assertEqual(parse_cpu_cores(" 4 ", 8), 4)

    # {
    #   責務: [test_value_above_logical_count_is_clamped: 論理CPU数を超える指定を丸めることを確認する]
    #   処理: [
    #     1: 16を論理CPU数8で変換する
    #     2: 8に丸められることを確認する
    #     3: 100を論理CPU数100で変換し、64を上限として丸められることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_value_above_logical_count_is_clamped(self) -> None:
        self.assertEqual(parse_cpu_cores("16", 8), 8)
        self.assertEqual(parse_cpu_cores("100", 100), MAX_AFFINITY_CORES)

    # {
    #   責務: [test_invalid_text_is_rejected: 整数でない入力と1未満の入力を拒否することを確認する]
    #   処理: [
    #     1: 文字列・小数・符号付き・全角数字・下線つきの入力を順に変換する
    #     2: いずれもValueErrorになることを確認する
    #     3: 0と負数をそれぞれ変換し、ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [test失敗: 不正入力が受理された場合]
    # }
    def test_invalid_text_is_rejected(self) -> None:
        for text in ("abc", "1.5", "+4", "-1", "\uff14", "1_0"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_cpu_cores(text, 8)
        for text in ("0", "-1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_cpu_cores(text, 8)


# {
#   責務: [BuildAffinityPlanTests: CPU制限設定から適用計画を組み立てる規則を確認する]
#   フィールド: [なし: 各testは独立した設定とOS名を使う]
# }
class BuildAffinityPlanTests(unittest.TestCase):
    # {
    #   責務: [test_windows_apply_builds_contiguous_mask: Windowsで指定コア数の連続マスクを作ることを確認する]
    #   処理: [
    #     1: 4コアの設定を論理CPU数8・nt環境で計画する
    #     2: 状態がapplyで、マスクが下位4ビット（15）になることを確認する
    #     3: 利用者向けの説明に論理CPUの範囲が含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_windows_apply_builds_contiguous_mask(self) -> None:
        plan = build_affinity_plan(
            CpuLimitSettings(cpu_cores="4"), logical_cpu_count=8, os_name="nt"
        )
        self.assertEqual(plan.status, STATUS_APPLY)
        self.assertEqual(plan.cores, 4)
        self.assertEqual(plan.mask, 0b1111)
        self.assertEqual(plan.message, "CPU制限: 論理CPU 0-3")

    # {
    #   責務: [test_blank_is_none_without_mask: 空欄は制限なしで、マスクを持たないことを確認する]
    #   処理: [
    #     1: 空欄の設定を計画する
    #     2: 状態がnoneで、cores・maskがNoneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_blank_is_none_without_mask(self) -> None:
        plan = build_affinity_plan(CpuLimitSettings(), logical_cpu_count=8, os_name="nt")
        self.assertEqual(plan.status, STATUS_NONE)
        self.assertIsNone(plan.cores)
        self.assertIsNone(plan.mask)

    # {
    #   責務: [test_unsupported_os_never_applies: 非対応OSでは指定があってもマスクを作らないことを確認する]
    #   処理: [
    #     1: 4コアの設定を posix 環境で計画する
    #     2: 状態がunsupportedで、cores・maskがNoneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unsupported_os_never_applies(self) -> None:
        plan = build_affinity_plan(
            CpuLimitSettings(cpu_cores="4"), logical_cpu_count=8, os_name="posix"
        )
        self.assertEqual(plan.status, STATUS_UNSUPPORTED)
        self.assertIsNone(plan.cores)
        self.assertIsNone(plan.mask)

    # {
    #   責務: [test_invalid_input_is_not_applied: 不正な入力では制限を適用しない計画になることを確認する]
    #   処理: [
    #     1: 数値でない設定を計画する
    #     2: 状態がinvalidで、cores・maskがNoneになることを確認する
    #     3: 説明に制限を適用しない旨が含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_input_is_not_applied(self) -> None:
        plan = build_affinity_plan(
            CpuLimitSettings(cpu_cores="many"), logical_cpu_count=8, os_name="nt"
        )
        self.assertEqual(plan.status, STATUS_INVALID)
        self.assertIsNone(plan.mask)
        self.assertIn("CPU制限を適用しません", plan.message)

    # {
    #   責務: [test_non_positive_logical_count_is_programmer_error: 論理CPU数が不正な場合は例外にすることを確認する]
    #   処理: [
    #     1: 論理CPU数0で計画する
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [test失敗: 例外が発生しない場合]
    # }
    def test_non_positive_logical_count_is_programmer_error(self) -> None:
        with self.assertRaises(ValueError):
            build_affinity_plan(CpuLimitSettings(), logical_cpu_count=0, os_name="nt")


if __name__ == "__main__":
    unittest.main()
