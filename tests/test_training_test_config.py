import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.training_test_config import (  # noqa: E402
    OFFLOAD_ORDER,
    TrainingTestConfig,
    TrainingTestConfigError,
    build_completion_report_items,
)


# {
# 責務: [ TrainingTestConfigTests: 学習テスト設定の既定値・拒否条件・完了報告の未確認表示を検証する ]
# 処理: [ 既定値を確認する, cpuの理由必須を確認する, bf16拒否を確認する, ワーカー数の拒否と理由付き許可を確認する, オフロード順の固定を確認する, 完了報告の未確認表示を確認する ]
# フィールド: [ なし ]
# 補足: [ GPU・torch・学習は一切importも実行もしない ]
# }
class TrainingTestConfigTests(unittest.TestCase):
    # {
    # 責務: [ test_default_values_are_cuda_fp16_single_worker: 既定値がcuda・fp16・1ワーカー・未確認であることを確認する ]
    # 処理: [ 1: 既定値の設定を生成して各フィールドを比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_default_values_are_cuda_fp16_single_worker(self):
        config = TrainingTestConfig()

        self.assertEqual(config.device, "cuda")
        self.assertEqual(config.precision, "fp16")
        self.assertEqual(config.workers, 1)
        self.assertIsNone(config.offload_methods)
        self.assertIsNone(config.memory_gib)

    # {
    # 責務: [ test_cpu_requires_reason: cpu指定時に理由が必須であることを確認する ]
    # 処理: [ 1: 理由なし・空白のみを拒否し、理由ありを許可する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_cpu_requires_reason(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(device="cpu")
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(device="cpu", device_reason="   ")

        config = TrainingTestConfig(device="cpu", device_reason="GPU非対応ライブラリのため")
        self.assertEqual(config.device, "cpu")

    # {
    # 責務: [ test_unknown_device_is_rejected: 未対応のデバイスを拒否することを確認する ]
    # 処理: [ 1: mpsを指定して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_device_is_rejected(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(device="mps")

    # {
    # 責務: [ test_bf16_is_rejected: bf16が拒否されることを確認する ]
    # 処理: [ 1: bf16を指定して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bf16_is_rejected(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(precision="bf16")

    # {
    # 責務: [ test_unknown_precision_is_rejected: fp16以外の精度を拒否することを確認する ]
    # 処理: [ 1: fp32を指定して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_precision_is_rejected(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(precision="fp32")

    # {
    # 責務: [ test_zero_or_negative_workers_are_rejected: ワーカー数0以下を拒否することを確認する ]
    # 処理: [ 1: 0と-1を指定して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_zero_or_negative_workers_are_rejected(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(workers=0)
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(workers=-1)

    # {
    # 責務: [ test_workers_above_one_require_reason: 1より大きいワーカー数に理由が必要なことを確認する ]
    # 処理: [ 1: 理由なしを拒否し、理由ありを許可する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_workers_above_one_require_reason(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(workers=4)

        config = TrainingTestConfig(workers=4, workers_reason="並列作業との競合を確認するため")
        self.assertEqual(config.workers, 4)

    # {
    # 責務: [ test_offload_methods_in_fixed_order_are_accepted: 固定順の部分列が受け入れられることを確認する ]
    # 処理: [ 1: 順序を保った2手法を生成し、固定順の定義も確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_offload_methods_in_fixed_order_are_accepted(self):
        config = TrainingTestConfig(
            offload_methods=("gradient_checkpointing", "cpu_offload"),
        )
        self.assertEqual(config.offload_methods, ("gradient_checkpointing", "cpu_offload"))
        self.assertEqual(
            OFFLOAD_ORDER,
            (
                "gradient_checkpointing",
                "gradient_accumulation",
                "optimizer_8bit",
                "cpu_offload",
            ),
        )

    # {
    # 責務: [ test_offload_methods_out_of_order_are_rejected: 順序違反のオフロード設定を拒否することを確認する ]
    # 処理: [ 1: 逆順の並びを生成して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_offload_methods_out_of_order_are_rejected(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(offload_methods=("cpu_offload", "gradient_checkpointing"))
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(offload_methods=("optimizer_8bit", "gradient_accumulation"))

    # {
    # 責務: [ test_offload_methods_duplicate_or_unknown_are_rejected: 重複と未知のオフロード手法を拒否することを確認する ]
    # 処理: [ 1: 重複と未知の名前をそれぞれ生成して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_offload_methods_duplicate_or_unknown_are_rejected(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(offload_methods=("cpu_offload", "cpu_offload"))
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(offload_methods=("unknown_method",))

    # {
    # 責務: [ test_memory_must_be_positive_when_given: メモリ量が正の値のみ許可されることを確認する ]
    # 処理: [ 1: 0を拒否し、正の値を許可する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_memory_must_be_positive_when_given(self):
        with self.assertRaises(TrainingTestConfigError):
            TrainingTestConfig(memory_gib=0)
        self.assertEqual(TrainingTestConfig(memory_gib=8.0).memory_gib, 8.0)

    # {
    # 責務: [ test_completion_report_shows_unconfirmed_for_missing_values: 未計測の項目が未確認と表示されることを確認する ]
    # 処理: [ 1: 既定設定から完了報告項目を作り、未確認の表示を比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_completion_report_shows_unconfirmed_for_missing_values(self):
        items = build_completion_report_items(TrainingTestConfig())

        self.assertEqual(items.device, "cuda")
        self.assertEqual(items.precision, "fp16")
        self.assertEqual(items.workers, "1")
        self.assertEqual(items.offload_methods, "未確認")
        self.assertEqual(items.memory_gib, "未確認")

    # {
    # 責務: [ test_completion_report_shows_confirmed_values: 計測済みの項目が表示されることを確認する ]
    # 処理: [ 1: 空のオフロードと8GiBを設定し、なし・8 GiBの表示を比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_completion_report_shows_confirmed_values(self):
        config = TrainingTestConfig(
            offload_methods=(),
            memory_gib=8.0,
        )
        items = build_completion_report_items(config)

        self.assertEqual(items.offload_methods, "なし")
        self.assertEqual(items.memory_gib, "8 GiB")

    # {
    # 責務: [ test_completion_report_includes_cpu_reason: cpu指定時に理由が完了報告へ含まれることを確認する ]
    # 処理: [ 1: cpu設定を作り、デバイス・オフロード・メモリの表示を比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_completion_report_includes_cpu_reason(self):
        config = TrainingTestConfig(
            device="cpu",
            device_reason="GPU非対応ライブラリのため",
            offload_methods=("gradient_checkpointing", "optimizer_8bit"),
            memory_gib=6.5,
        )
        items = build_completion_report_items(config)

        self.assertEqual(items.device, "cpu（理由: GPU非対応ライブラリのため）")
        self.assertEqual(items.offload_methods, "gradient_checkpointing、optimizer_8bit")
        self.assertEqual(items.memory_gib, "6.5 GiB")


if __name__ == "__main__":
    unittest.main()
