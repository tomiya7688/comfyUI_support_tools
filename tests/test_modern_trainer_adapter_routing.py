from __future__ import annotations

import unittest

from comfyui_support_tools.shared.modern_trainer.adapter_routing import (
    TrainerAdapterKind,
    known_architecture_ids,
    normalize_architecture_name,
    resolve_adapter_route,
)


# {
#   責務: [ModernTrainerAdapterRoutingTests: architecture から adapter 種別を決める純粋ロジックを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ModernTrainerAdapterRoutingTests(unittest.TestCase):
    # {
    #   責務: [test_normalize_ignores_case_and_separators: 大文字小文字と区切り文字の差を無視することを確認する]
    #   処理: [
    #     1: 区切り文字・大文字小文字だけが違う表記を正規化する
    #     2: 同じ照合キーになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_ignores_case_and_separators(self) -> None:
        self.assertEqual(normalize_architecture_name("Qwen-Image 2.1"), "qwenimage21")
        self.assertEqual(normalize_architecture_name("qwen_image_2_1"), "qwenimage21")

    # {
    #   責務: [test_flux2_dev_and_klein_are_separate_rows: FLUX.2 の dev と klein を別 architecture として扱うことを確認する]
    #   処理: [
    #     1: FLUX.2 dev の表記を判定する
    #     2: FLUX.2 klein 9B の表記を判定する
    #     3: 別の architecture_id になり、どちらも AI Toolkit を採用することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_flux2_dev_and_klein_are_separate_rows(self) -> None:
        dev = resolve_adapter_route("FLUX.2 dev")
        klein = resolve_adapter_route("FLUX.2 klein 9B")
        self.assertEqual(dev.architecture_id, "flux2_dev")
        self.assertEqual(klein.architecture_id, "flux2_klein")
        self.assertEqual(dev.adapter_kind, TrainerAdapterKind.AI_TOOLKIT)
        self.assertEqual(klein.adapter_kind, TrainerAdapterKind.AI_TOOLKIT)

    # {
    #   責務: [test_qwen_image_2_1_prefers_simpletuner: Qwen-Image 2.1 が model 固有経路を持つ SimpleTuner を優先することを確認する]
    #   処理: [
    #     1: Qwen Image 2.1 の表記を判定する
    #     2: architecture_id と採用 adapter を確認する
    #     3: 予備として AI Toolkit が対応一覧に残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_qwen_image_2_1_prefers_simpletuner(self) -> None:
        route = resolve_adapter_route("Qwen Image 2.1")
        self.assertEqual(route.architecture_id, "qwen_image_2_1")
        self.assertEqual(route.adapter_kind, TrainerAdapterKind.SIMPLETUNER)
        self.assertIn(TrainerAdapterKind.AI_TOOLKIT, route.supported_adapters)

    # {
    #   責務: [test_qwen_image_edit_is_not_qwen_image: Qwen-Image Edit が通常の Qwen-Image と別行になることを確認する]
    #   処理: [
    #     1: Qwen-Image Edit の表記を判定する
    #     2: 通常の Qwen-Image の表記を判定する
    #     3: それぞれ別の architecture_id になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_qwen_image_edit_is_not_qwen_image(self) -> None:
        edit = resolve_adapter_route("Qwen-Image Edit")
        plain = resolve_adapter_route("Qwen Image")
        self.assertEqual(edit.architecture_id, "qwen_image_edit")
        self.assertEqual(plain.architecture_id, "qwen_image")
        self.assertNotEqual(edit.architecture_id, plain.architecture_id)

    # {
    #   責務: [test_existing_families_reuse_model_family_values: 既存の家族値を流用して判定することを確認する]
    #   処理: [
    #     1: ModelFamily の値に相当する sdxl / flux / anima を判定する
    #     2: 既存経路の sd-scripts が採用されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_existing_families_reuse_model_family_values(self) -> None:
        self.assertEqual(resolve_adapter_route("sdxl").adapter_kind, TrainerAdapterKind.SD_SCRIPTS)
        self.assertEqual(resolve_adapter_route("flux").architecture_id, "flux")
        self.assertEqual(resolve_adapter_route("FLUX.1").architecture_id, "flux")
        self.assertEqual(resolve_adapter_route("anima").adapter_kind, TrainerAdapterKind.SD_SCRIPTS)

    # {
    #   責務: [test_unknown_architecture_is_unsupported: 対応表に無い architecture を自動選択しないことを確認する]
    #   処理: [
    #     1: 対応表に無い Qwen Image 2512 を判定する
    #     2: architecture_id が None、採用が UNSUPPORTED になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_architecture_is_unsupported(self) -> None:
        route = resolve_adapter_route("Qwen Image 2512")
        self.assertIsNone(route.architecture_id)
        self.assertIs(route.adapter_kind, TrainerAdapterKind.UNSUPPORTED)
        self.assertEqual(route.supported_adapters, ())

    # {
    #   責務: [test_every_known_architecture_has_auto_adapter: 対応表の全 architecture が自動選択できることを確認する]
    #   処理: [
    #     1: 登録済みの architecture_id をそれぞれ判定する
    #     2: 採用 adapter が UNSUPPORTED でないことを確認する
    #     3: 採用 adapter が対応一覧の先頭と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_every_known_architecture_has_auto_adapter(self) -> None:
        for architecture_id in known_architecture_ids():
            with self.subTest(architecture=architecture_id):
                route = resolve_adapter_route(architecture_id)
                self.assertNotEqual(route.adapter_kind, TrainerAdapterKind.UNSUPPORTED)
                self.assertEqual(route.adapter_kind, route.supported_adapters[0])

    # {
    #   責務: [test_pinned_adapter_is_honored_when_supported: 対応する adapter の手動固定を尊重することを確認する]
    #   処理: [
    #     1: SD3 を SimpleTuner へ手動固定して判定する
    #     2: 固定した adapter が採用されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pinned_adapter_is_honored_when_supported(self) -> None:
        route = resolve_adapter_route("sd3", pinned_adapter="simpletuner")
        self.assertEqual(route.adapter_kind, TrainerAdapterKind.SIMPLETUNER)

    # {
    #   責務: [test_pinned_adapter_not_supported_is_not_auto_switched: 非対応の手動固定を別 adapter へ黙って切り替えないことを確認する]
    #   処理: [
    #     1: SD3 を AI Toolkit へ手動固定して判定する（SD3 の対応一覧に無い）
    #     2: 採用が UNSUPPORTED になり、対応一覧は元の値のままであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pinned_adapter_not_supported_is_not_auto_switched(self) -> None:
        route = resolve_adapter_route("sd3", pinned_adapter="ai_toolkit")
        self.assertIs(route.adapter_kind, TrainerAdapterKind.UNSUPPORTED)
        self.assertNotIn(TrainerAdapterKind.AI_TOOLKIT, route.supported_adapters)

    # {
    #   責務: [test_invalid_pin_raises: 未知の値や unsupported の手動固定を拒否することを確認する]
    #   処理: [
    #     1: 未知の adapter 名を固定すると ValueError になることを確認する
    #     2: unsupported を固定すると ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_pin_raises(self) -> None:
        with self.assertRaises(ValueError):
            resolve_adapter_route("sdxl", pinned_adapter="unknown_trainer")
        with self.assertRaises(ValueError):
            resolve_adapter_route("sdxl", pinned_adapter="unsupported")


if __name__ == "__main__":
    unittest.main()
