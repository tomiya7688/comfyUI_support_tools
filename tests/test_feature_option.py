from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.feature_option import FeatureOption


# {
#   責務: [FeatureOptionTests: FeatureOptionの解決順序と旧preset移行を検証する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class FeatureOptionTests(unittest.TestCase):
    # {
    #   責務: [test_default_is_off: 既存出力を変えない既定OFFを検証する]
    #   処理: [指定なしでresolveがFalseになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_default_is_off(self):
        self.assertIs(FeatureOption("post.repair").resolve(), False)

    # {
    #   責務: [test_override_order: per-run > application > global > defaultを検証する]
    #   処理: [上書きを1段ずつ足して結果が優先順に変わることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_override_order(self):
        opt = FeatureOption("f", default_enabled=False, global_value=True)
        self.assertIs(opt.resolve(), True)
        opt = FeatureOption("f", global_value=True, application_override=False)
        self.assertIs(opt.resolve(), False)
        opt = FeatureOption(
            "f", global_value=False, application_override=False, per_run_override=True
        )
        self.assertIs(opt.resolve(), True)

    # {
    #   責務: [test_roundtrip_drops_per_run: preset保存でper-run上書きが残らないことを検証する]
    #   処理: [to_dictからfrom_dictで復元し, per_runがNoneになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_roundtrip_drops_per_run(self):
        opt = FeatureOption("f", global_value=True, per_run_override=False)
        restored = FeatureOption.from_dict(opt.to_dict())
        assert restored.per_run_override is None
        self.assertIs(restored.resolve(), True)

    # {
    #   責務: [test_old_preset_missing_fields: 旧presetの欠損fieldが既定値で補完されることを検証する]
    #   処理: [feature_idのみのmappingを復元し, 既定値引数が使われることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_old_preset_missing_fields(self):
        self.assertIs(FeatureOption.from_dict({"feature_id": "f"}).resolve(), False)
        self.assertIs(
            FeatureOption.from_dict({"feature_id": "f"}, default_enabled=True).resolve(), True
        )

    # {
    #   責務: [test_rejects_invalid: 不正な値の拒否を検証する]
    #   処理: [空IDと非bool値でValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid(self):
        with self.assertRaises(ValueError):
            FeatureOption(" ")
        with self.assertRaises(ValueError):
            FeatureOption("f", global_value="yes")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
