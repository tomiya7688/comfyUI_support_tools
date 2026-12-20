"""ToolDescriptor を単一の正本として、カタログ・settings ID・重複検出が働くことを確かめる。"""

import unittest

from scripts.tab_catalog import (
    TAB_CATALOG,
    TOOL_DESCRIPTORS,
    ToolDescriptor,
    catalog_entries,
    explicit_settings_ids,
    tab_index,
    validate_descriptors,
)

# 既存の保存キーを変えないため、移行前の対応表をそのまま固定する
PERSISTED_SETTINGS_IDS = {
    "StartWebUITab": "application.start_backend",
    "RandomImageTab": "generation.random_image",
    "PromptGenerateTab": "generation.prompt_generate",
    "RandomImg2ImgTab": "generation.random_img2img",
    "FolderTaggerTab": "tagger.folder",
    "RandomLinePickerTab": "text.random_line_picker",
    "BodyPromptTab": "prompt.body",
    "TagDeleterTab": "tagger.delete",
    "TagSplitterTab": "tagger.split",
    "TagReplacerTab": "tagger.replace",
    "TagToPromptTab": "tagger.to_prompt",
    "FlatFileCopyTab": "files.flat_copy",
    "TextMergerTab": "text.merge",
    "ScreenshotFromMovieTab": "video.extract_frames",
    "MovieToTextTab": "video.to_text",
    "ImagesToWebpTab": "image.convert_webp",
    "DuplicateLineDeleteTab": "text.remove_duplicate_lines",
    "FfmpegRepairTab": "video.repair",
    "CheckBracesTab": "developer.check_braces",
    "WildcardCheckerTab": "wildcard.check",
    "WildcardMoveTab": "wildcard.move",
    "ZipperTab": "archive.zip",
    "YouTubeDownloaderTab": "video.youtube_download",
    "VideoReencoderTab": "video.reencode",
    "DependencyStatusTab": "developer.dependency_status",
    "OllamaPromptTab": "prompt.ollama",
    "ToukaEnhancerTab": "image.touka_enhancer",
    "ToukaEvaluationReportTab": "image.touka_evaluation_report",
}


# {
#   責務: [ToolDescriptorSingleSourceTests: ToolDescriptorから導出される値が既存と一致することを確かめる]
#   フィールド: []
# }
class ToolDescriptorSingleSourceTests(unittest.TestCase):
    # {
    #   責務: [test_explicit_settings_ids_keep_persisted_keys: 保存キーが移行前と同じ対応表になることを確かめる]
    #   処理: [
    #     1: TOOL_DESCRIPTORSから明示settings IDの対応表を導出する
    #     2: 移行前の対応表と完全一致することを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_explicit_settings_ids_keep_persisted_keys(self):
        self.assertEqual(explicit_settings_ids(), PERSISTED_SETTINGS_IDS)

    # {
    #   責務: [test_tab_catalog_is_derived_in_legacy_order: カタログが導出元と同じ順序・内容になることを確かめる]
    #   処理: [
    #     1: TAB_CATALOGが定義から導出した行と一致することを確かめる
    #     2: 先頭と末尾の旧タブの位置を確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tab_catalog_is_derived_in_legacy_order(self):
        self.assertEqual(TAB_CATALOG, catalog_entries(TOOL_DESCRIPTORS))
        self.assertEqual(TAB_CATALOG[0][0], "StartWebUITab")
        self.assertEqual(TAB_CATALOG[-1][0], "ModelTrainingTab")
        self.assertEqual(tab_index("ModelTrainingTab"), len(TAB_CATALOG) - 1)


# {
#   責務: [ToolDescriptorRenameTests: ツール名を変えても保存キーが変わらないことを確かめる]
#   フィールド: []
# }
class ToolDescriptorRenameTests(unittest.TestCase):
    # {
    #   責務: [test_renamed_tool_keeps_explicit_settings_id: 明示settings IDがあればid・表示名の変更に影響されないことを確かめる]
    #   処理: [
    #     1: 同じsettings IDを持つ別名のツールを作る
    #     2: 保存キーが元のツールと同じことを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_renamed_tool_keeps_explicit_settings_id(self):
        original = ToolDescriptor(
            "FolderTaggerTab", "Folder Tagger", "Prompt・Tag", "tagger.folder"
        )
        renamed = ToolDescriptor(
            "FolderTagTool", "フォルダ タグ付け", "Prompt・Tag", "tagger.folder"
        )
        self.assertEqual(original.effective_settings_id(), renamed.effective_settings_id())

    # {
    #   責務: [test_unset_settings_id_falls_back_to_id: settings ID未指定のツールは旧タブ互換のidを保存キーにすることを確かめる]
    #   処理: [
    #     1: settings ID未指定のツールを作る
    #     2: 保存キーがidと同じになることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unset_settings_id_falls_back_to_id(self):
        descriptor = ToolDescriptor("ZipperLegacy", "Zipper", "Utility")
        self.assertEqual(descriptor.effective_settings_id(), "ZipperLegacy")


# {
#   責務: [FakeToolExtensionTests: 定義を1件足すだけで新しいツールが登録できることを確かめる]
#   フィールド: []
# }
class FakeToolExtensionTests(unittest.TestCase):
    # {
    #   責務: [test_fake_tool_appears_in_catalog_and_settings: 追加した1件が一覧・索引・settings対応表に現れることを確かめる]
    #   処理: [
    #     1: 既存定義の末尾に偽のツール定義を追加する
    #     2: 一覧の末尾に同じid・表示名・カテゴリが現れることを確かめる
    #     3: 索引とsettings対応表に同じ値が現れることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fake_tool_appears_in_catalog_and_settings(self):
        fake = ToolDescriptor("FakeTab", "Fake Tool", "Utility", "fake.tool")
        descriptors = TOOL_DESCRIPTORS + (fake,)
        self.assertEqual(catalog_entries(descriptors)[-1], ("FakeTab", "Fake Tool", "Utility"))
        self.assertEqual(tab_index("FakeTab", descriptors), len(TOOL_DESCRIPTORS))
        self.assertEqual(explicit_settings_ids(descriptors)["FakeTab"], "fake.tool")
        with self.assertRaises(ValueError):
            tab_index("FakeTab")


# {
#   責務: [DuplicateDetectionTests: 不正な定義を導出前に拒否することを確かめる]
#   フィールド: []
# }
class DuplicateDetectionTests(unittest.TestCase):
    # {
    #   責務: [test_duplicate_tool_id_is_rejected: 同じidの定義があれば拒否することを確かめる]
    #   処理: [
    #     1: 同じidを2件含む定義列を検証する
    #     2: ValueErrorになることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_tool_id_is_rejected(self):
        first = ToolDescriptor("SameTab", "A", "Utility")
        second = ToolDescriptor("SameTab", "B", "Utility")
        with self.assertRaises(ValueError):
            validate_descriptors((first, second))

    # {
    #   責務: [test_duplicate_settings_id_is_rejected: 異なるidでも同じsettings IDなら拒否することを確かめる]
    #   処理: [
    #     1: 別idで同じsettings IDを指定した定義を検証する
    #     2: ValueErrorになることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_settings_id_is_rejected(self):
        first = ToolDescriptor("TabA", "A", "Utility", "shared.key")
        second = ToolDescriptor("TabB", "B", "Utility", "shared.key")
        with self.assertRaises(ValueError):
            validate_descriptors((first, second))

    # {
    #   責務: [test_empty_field_is_rejected: 表示名が空の定義を拒否することを確かめる]
    #   処理: [
    #     1: labelが空の定義を検証する
    #     2: ValueErrorになることを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_field_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_descriptors((ToolDescriptor("TabC", "", "Utility"),))

    # {
    #   責務: [test_current_definitions_are_valid: 現在の定義に重複や空項目が無いことを確かめる]
    #   処理: [
    #     1: TOOL_DESCRIPTORSを検証する
    #     2: 件数が変わらないことを確かめる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_current_definitions_are_valid(self):
        self.assertEqual(len(validate_descriptors(TOOL_DESCRIPTORS)), len(TOOL_DESCRIPTORS))


if __name__ == "__main__":
    unittest.main()
