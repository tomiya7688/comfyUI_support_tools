from __future__ import annotations

import unittest

from comfyui_support_tools.shared.workflow_preset.qwen_image_catalog import (
    QWEN_IMAGE_FAMILIES,
    QWEN_IMAGE_PRESETS,
    build_qwen_image_registry,
)
from comfyui_support_tools.shared.workflow_preset.schema import (
    CAPABILITY_IMAGE_EDIT,
    CAPABILITY_MULTI_REFERENCE_EDIT,
    CAPABILITY_RGBA_OUTPUT,
    CAPABILITY_TXT2IMG,
    COMMERCIAL_NON_COMMERCIAL_ONLY,
    WorkflowPresetError,
)


# {
#   責務: [QwenImagePresetTests: Qwen-Image 系の標準 Preset と世代定義の内容を確認する]
#   フィールド: [なし: 各 test は登録簿を新しく作る]
# }
class QwenImagePresetTests(unittest.TestCase):
    # {
    #   責務: [test_registry_builds_all_families_and_presets: 登録簿が全世代と全 Preset を登録することを確認する]
    #   処理: [
    #     1: 登録簿を作る
    #     2: 世代の数と Preset の数が定義と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_registry_builds_all_families_and_presets(self) -> None:
        registry = build_qwen_image_registry()
        self.assertEqual(len(registry.list_presets()), len(QWEN_IMAGE_PRESETS))
        self.assertEqual(len(QWEN_IMAGE_FAMILIES), 5)

    # {
    #   責務: [test_basic_txt2img_is_defined_for_each_text_to_image_family: 各 txt2img 世代に Preset があることを確認する]
    #   処理: [
    #     1: qwen-image、qwen-image-2512、qwen-image-2.1 の txt2img を検索する
    #     2: いずれにも Preset が1件以上あることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_basic_txt2img_is_defined_for_each_text_to_image_family(self) -> None:
        registry = build_qwen_image_registry()
        for family in ("qwen-image", "qwen-image-2512", "qwen-image-2.1"):
            with self.subTest(family=family):
                presets = registry.list_presets(family=family, capability=CAPABILITY_TXT2IMG)
                self.assertTrue(presets)

    # {
    #   責務: [test_multi_image_edit_is_available_for_edit_2509_and_2_1: 複数画像編集が 2509 と 2.1 に限られることを確認する]
    #   処理: [
    #     1: multi_reference_edit の Preset を検索する
    #     2: 世代が qwen-image-edit-2509 と qwen-image-2.1 のみであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_multi_image_edit_is_available_for_edit_2509_and_2_1(self) -> None:
        registry = build_qwen_image_registry()
        families = {
            p.family for p in registry.list_presets(capability=CAPABILITY_MULTI_REFERENCE_EDIT)
        }
        self.assertEqual(families, {"qwen-image-edit-2509", "qwen-image-2.1"})

    # {
    #   責務: [test_rgba_output_is_only_for_qwen_image_2_1: RGBA 出力が 2.1 の Preset にだけあることを確認する]
    #   処理: [
    #     1: rgba_output の Preset を検索する
    #     2: 世代が qwen-image-2.1 のみであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rgba_output_is_only_for_qwen_image_2_1(self) -> None:
        registry = build_qwen_image_registry()
        presets = registry.list_presets(capability=CAPABILITY_RGBA_OUTPUT)
        self.assertTrue(presets)
        self.assertEqual({p.family for p in presets}, {"qwen-image-2.1"})

    # {
    #   責務: [test_unsupported_capability_is_not_listed: 世代が対応しない能力の Preset が無いことを確認する]
    #   処理: [
    #     1: qwen-image（txt2img のみ）で image_edit を検索する
    #     2: 結果が空であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unsupported_capability_is_not_listed(self) -> None:
        registry = build_qwen_image_registry()
        self.assertEqual(
            registry.list_presets(family="qwen-image", capability=CAPABILITY_IMAGE_EDIT),
            (),
        )

    # {
    #   責務: [test_qwen_image_2_1_license_is_research_and_weights_not_bundled: 2.1 の商用区分と重みの非同梱を確認する]
    #   処理: [
    #     1: qwen-image-2.1 の世代定義を取得する
    #     2: 商用区分が非商用であることを確認する
    #     3: 重みが同梱されていないことを確認する
    #     4: ライセンス名が Research License であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_qwen_image_2_1_license_is_research_and_weights_not_bundled(self) -> None:
        registry = build_qwen_image_registry()
        family = registry.get_family("qwen-image-2.1")
        self.assertEqual(family.commercial_use, COMMERCIAL_NON_COMMERCIAL_ONLY)
        self.assertFalse(family.weights_bundled)
        self.assertIn("RESEARCH", family.license_name)

    # {
    #   責務: [test_older_qwen_image_families_are_apache_and_not_bundled: 旧世代が Apache-2.0 で重みを同梱しないことを確認する]
    #   処理: [
    #     1: 2.1 以外の世代を順に取り出す
    #     2: ライセンス名が Apache-2.0 であることを確認する
    #     3: 重みが同梱されていないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_older_qwen_image_families_are_apache_and_not_bundled(self) -> None:
        for family in QWEN_IMAGE_FAMILIES:
            if family.family == "qwen-image-2.1":
                continue
            with self.subTest(family=family.family):
                self.assertEqual(family.license_name, "Apache-2.0")
                self.assertFalse(family.weights_bundled)

    # {
    #   責務: [test_missing_components_are_detected_before_run: 実行前に必要な部品の不足を検出できることを確認する]
    #   処理: [
    #     1: 部品のファイル名が未確認の Preset を検査する
    #     2: 不足は空で、全部品が未確認として分かれることを確認する
    #     3: 未登録の preset_id で WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_components_are_detected_before_run(self) -> None:
        registry = build_qwen_image_registry()
        check = registry.find_missing_components("qwen-image-txt2img", available_filenames=[])
        self.assertEqual(check.missing, ())
        self.assertEqual(len(check.unverified), 3)
        with self.assertRaises(WorkflowPresetError):
            registry.find_missing_components("no-such-preset", available_filenames=[])

    # {
    #   責務: [test_presets_have_no_bundled_workflow_yet: 後続段階までは workflow を同梱しないことを確認する]
    #   処理: [
    #     1: 全 Preset の workflow_file を確認する
    #     2: すべて None（未同梱）であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_presets_have_no_bundled_workflow_yet(self) -> None:
        for preset in QWEN_IMAGE_PRESETS:
            with self.subTest(preset=preset.preset_id):
                self.assertIsNone(preset.workflow_file)


if __name__ == "__main__":
    unittest.main()
