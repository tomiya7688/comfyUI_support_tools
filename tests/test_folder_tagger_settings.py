from __future__ import annotations

import unittest
from pathlib import PurePosixPath

from comfyui_support_tools.shared.contracts.folder_tagger_settings import (
    DEFAULT_EXCLUDE_TAGS,
    FolderTaggerSettings,
)
from scripts.backend.folder_tagger_tags import (
    average_gif_scores,
    build_excluded_tags,
    filter_tags,
    is_taggable_suffix,
    is_video_path,
    parse_tag_scores,
    split_tags,
)

# 従来のsave_presetが保存していたキー（順序は問わない）
LEGACY_PRESET_KEYS = {
    "input_dir",
    "output_file",
    "tagger_kind",
    "api_url",
    "model",
    "threshold",
    "character_threshold",
    "timeout",
    "additional",
    "exclude",
    "recursive",
    "overwrite",
    "gif_average",
    "character_crop",
    "split_categories",
    "tag_videos",
    "video_frames",
}


# {
#   責務: [FolderTaggerSettingsTests: Folder Taggerの設定オブジェクトとプリセット互換を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class FolderTaggerSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_legacy_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_legacy_keys(self):
        self.assertEqual(set(FolderTaggerSettings().to_preset()), LEGACY_PRESET_KEYS)

    # {
    #   責務: [test_defaults_match_tab_defaults: 既定値が従来のタブ初期値と一致することを検証する]
    #   処理: [既定の設定を作り、Tk時代の初期値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [input_dir・output_file・api_url・modelは実行環境の設定由来のため空文字のままとする]
    # }
    def test_defaults_match_tab_defaults(self):
        settings = FolderTaggerSettings()
        self.assertEqual(settings.tagger_kind, "PixAI Tagger")
        self.assertEqual(settings.threshold, "0.35")
        self.assertEqual(settings.character_threshold, "0.85")
        self.assertEqual(settings.timeout, "300")
        self.assertEqual(settings.additional, "")
        self.assertEqual(settings.exclude, DEFAULT_EXCLUDE_TAGS)
        self.assertTrue(settings.recursive)
        self.assertTrue(settings.overwrite)
        self.assertTrue(settings.gif_average)
        self.assertFalse(settings.character_crop)
        self.assertFalse(settings.split_categories)
        self.assertFalse(settings.tag_videos)
        self.assertEqual(settings.video_frames, 8)

    # {
    #   責務: [test_from_preset_fills_missing_keys_from_current: 欠けたキーは現在値で補われることを検証する]
    #   処理: [一部のキーだけを持つプリセットを読み、未指定のキーが現在値のままか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_fills_missing_keys_from_current(self):
        current = FolderTaggerSettings(input_dir="D:/current", model="current-model")
        restored = FolderTaggerSettings.from_preset({"threshold": "0.5"}, current)
        self.assertEqual(restored.threshold, "0.5")
        self.assertEqual(restored.input_dir, "D:/current")
        self.assertEqual(restored.model, "current-model")
        self.assertEqual(restored.video_frames, 8)

    # {
    #   責務: [test_from_preset_keeps_raw_values: 読込時の値が従来のset()へ渡す値のまま保たれることを検証する]
    #   処理: [数値・真偽値を含むプリセットを読み、型を変換せずに保持するか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_keeps_raw_values(self):
        restored = FolderTaggerSettings.from_preset(
            {"video_frames": 12, "recursive": False}, FolderTaggerSettings()
        )
        self.assertEqual(restored.video_frames, 12)
        self.assertIs(restored.recursive, False)

    # {
    #   責務: [test_round_trip_is_lossless: 保存したプリセットを読み戻すと同じ設定になることを検証する]
    #   処理: [任意の値を持つ設定をto_presetし、from_presetで読み直して比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_round_trip_is_lossless(self):
        original = FolderTaggerSettings(
            input_dir="D:/images",
            output_file="D:/out.txt",
            tagger_kind="PixAI Tagger",
            api_url="http://127.0.0.1:8000/pixai/v1/interrogate",
            model="general",
            threshold="0.4",
            additional="1girl",
            recursive=False,
            tag_videos=True,
            video_frames=4,
        )
        restored = FolderTaggerSettings.from_preset(original.to_preset(), FolderTaggerSettings())
        self.assertEqual(restored, original)

    # {
    #   責務: [test_settings_is_frozen: 設定値が生成後に変更できないことを検証する]
    #   処理: [既定の設定の項目へ代入を試み、例外が出るか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_settings_is_frozen(self):
        settings = FolderTaggerSettings()
        with self.assertRaises(AttributeError):
            settings.threshold = "0.9"  # type: ignore[misc]


# {
#   責務: [FolderTaggerTagTests: タグ処理の純粋関数を従来の挙動と照合して検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class FolderTaggerTagTests(unittest.TestCase):
    # {
    #   責務: [test_split_tags_drops_blanks: カンマ区切りの空要素と空白が除かれることを検証する]
    #   処理: [空要素を含む文字列を分割し、結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_split_tags_drops_blanks(self):
        self.assertEqual(split_tags(" a , ,b,, c "), ["a", "b", "c"])

    # {
    #   責務: [test_excluded_tags_include_underscore_form: 除外集合にアンダースコア形が含まれることを検証する]
    #   処理: [空白を含む除外タグから集合を作り、両方の形が入るか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_excluded_tags_include_underscore_form(self):
        self.assertEqual(
            build_excluded_tags("bad hands, sfw"),
            {"bad hands", "bad_hands", "sfw"},
        )

    # {
    #   責務: [test_parse_tag_scores_from_dict: 辞書形式の応答から信頼度を取り出すことを検証する]
    #   処理: [タグと信頼度のdictを解析し、そのまま得られるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_tag_scores_from_dict(self):
        self.assertEqual(parse_tag_scores({"1girl": 0.9, "sky": 0.5}), {"1girl": 0.9, "sky": 0.5})

    # {
    #   責務: [test_parse_tag_scores_from_list_items: 一覧形式の応答を解析することを検証する]
    #   処理: [名前と信頼度を持つ要素と文字列要素を含む一覧を解析する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_tag_scores_from_list_items(self):
        result = [{"name": "cat", "confidence": 0.7}, "dog"]
        self.assertEqual(parse_tag_scores(result), {"cat": 0.7, "dog": 1.0})

    # {
    #   責務: [test_parse_tag_scores_empty_when_unrecognized: 解析できない応答では空を返すことを検証する]
    #   処理: [数値だけの応答を解析し、空dictになるか確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_tag_scores_empty_when_unrecognized(self):
        self.assertEqual(parse_tag_scores(42), {})

    # {
    #   責務: [test_average_gif_scores_divides_by_frames: フレームの平均が従来と同じ値になることを検証する]
    #   処理: [欠けたタグを含む2フレームを平均し、タグごとの値を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_average_gif_scores_divides_by_frames(self):
        averaged = average_gif_scores([{"a": 1.0, "b": 0.5}, {"a": 0.0}])
        self.assertEqual(averaged, {"a": 0.5, "b": 0.25})
        self.assertEqual(average_gif_scores([]), {})

    # {
    #   責務: [test_filter_tags_applies_threshold_and_exclusion: 閾値と除外を順序を保って適用することを検証する]
    #   処理: [閾値未満・除外対象・アンダースコア形の除外を含む信頼度を絞り込む]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_filter_tags_applies_threshold_and_exclusion(self):
        scores = {"bad hands": 0.9, "cat": 0.8, "dog": 0.2, "blue_sky": 0.6, "tree": 0.5}
        excluded = build_excluded_tags("bad hands, blue sky")
        self.assertEqual(filter_tags(scores, 0.35, excluded), ["cat", "tree"])

    # {
    #   責務: [test_is_taggable_suffix_respects_video_flag: 動画拡張子が設定に従って判定されることを検証する]
    #   処理: [画像・動画・非対象の拡張子を大文字小文字混在で判定する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_is_taggable_suffix_respects_video_flag(self):
        self.assertTrue(is_taggable_suffix(".PNG", tag_videos=False))
        self.assertFalse(is_taggable_suffix(".MP4", tag_videos=False))
        self.assertTrue(is_taggable_suffix(".MP4", tag_videos=True))
        self.assertFalse(is_taggable_suffix(".txt", tag_videos=True))

    # {
    #   責務: [test_is_video_path_uses_lowercase_suffix: 動画判定が拡張子の大文字小文字に依存しないことを検証する]
    #   処理: [大文字の動画拡張子と画像拡張子のパスを判定する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_is_video_path_uses_lowercase_suffix(self):
        self.assertTrue(is_video_path(PurePosixPath("clip.WEBM")))
        self.assertFalse(is_video_path(PurePosixPath("still.gif")))


if __name__ == "__main__":
    unittest.main()
