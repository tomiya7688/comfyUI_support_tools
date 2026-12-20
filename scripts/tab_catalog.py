"""Legacy UI migration metadata. TOOL_DESCRIPTORS is the single source for catalog and settings IDs.

The order of TOOL_DESCRIPTORS is the legacy tab order. app.py is still hand-listed and
the parity test in tests/test_workspace_shell.py guards that order.
"""

from dataclasses import dataclass

# {
#   責務: [ToolDescriptor: 1ツールの安定ID・表示名・カテゴリ・settings IDを保持する]
#   フィールド: [
#     id: ツールの識別子（現行は旧tab class名と同じ値）
#     label: 画面に表示する名前
#     category: 表示上のカテゴリ
#     settings_id: 永続化用のsettings ID（空の場合はidを使う）
#   ]
#   処理: [
#     1: 永続化用のsettings IDを解決する
#   ]
# }
@dataclass(frozen=True)
class ToolDescriptor:
    id: str
    label: str
    category: str
    settings_id: str = ""

    # {
    #   責務: [effective_settings_id: 永続化に使うsettings IDを返す]
    #   処理: [
    #     1: settings_idが指定されていればそれを返す
    #     2: 指定が無ければidを返す（旧tabの互換名）
    #   ]
    #   引数: []
    #   戻り値: [
    #     str: 永続化用のsettings ID
    #   ]
    # }
    def effective_settings_id(self) -> str:
        # 明示指定を優先し、無ければ既存の保存キーと同じidを使う
        return self.settings_id or self.id


# {
#   責務: [TOOL_DESCRIPTORS: 旧タブの登録順・表示名・カテゴリ・settings IDを1か所で定義する]
#   処理: [
#     1: 旧タブの順序で各ToolDescriptorを並べる
#   ]
# }
TOOL_DESCRIPTORS = (
    ToolDescriptor("StartWebUITab", "Backend起動", "生成", "application.start_backend"),
    ToolDescriptor("RandomImageTab", "random txt2img", "生成", "generation.random_image"),
    ToolDescriptor("PromptGenerateTab", "Prompt生成", "生成", "generation.prompt_generate"),
    ToolDescriptor("RandomImg2ImgTab", "Random img2img", "生成", "generation.random_img2img"),
    ToolDescriptor("FolderTaggerTab", "Folder Tagger", "Prompt・Tag", "tagger.folder"),
    ToolDescriptor("AIImageClusterTab", "AI画像クラスタ", "Image・Video"),
    ToolDescriptor("RandomLinePickerTab", "Random Line Picker", "Prompt・Tag", "text.random_line_picker"),
    ToolDescriptor("BodyPromptTab", "Body Prompt", "Prompt・Tag", "prompt.body"),
    ToolDescriptor("TagDeleterTab", "Tag Deleter", "Prompt・Tag", "tagger.delete"),
    ToolDescriptor("TagSplitterTab", "Tag Splitter", "Prompt・Tag", "tagger.split"),
    ToolDescriptor("TagReplacerTab", "Tag Replacer", "Prompt・Tag", "tagger.replace"),
    ToolDescriptor("TagToPromptTab", "Tag to Prompt", "Prompt・Tag", "tagger.to_prompt"),
    ToolDescriptor("FlatFileCopyTab", "Flat Copy/Move", "Utility", "files.flat_copy"),
    ToolDescriptor("TextMergerTab", "Text Merger", "Utility", "text.merge"),
    ToolDescriptor("ScreenshotFromMovieTab", "Movie Frames", "Image・Video", "video.extract_frames"),
    ToolDescriptor("MovieToTextTab", "Movie to Text", "Image・Video", "video.to_text"),
    ToolDescriptor("ImagesToWebpTab", "画像をWEBP変換", "Image・Video", "image.convert_webp"),
    ToolDescriptor("DuplicateLineDeleteTab", "重複行削除", "Utility", "text.remove_duplicate_lines"),
    ToolDescriptor("FfmpegRepairTab", "ffmpeg修復", "Image・Video", "video.repair"),
    ToolDescriptor("CheckBracesTab", "Brace Check", "Prompt・Tag", "developer.check_braces"),
    ToolDescriptor("WildcardCheckerTab", "Wildcard Check", "Prompt・Tag", "wildcard.check"),
    ToolDescriptor("WildcardMoveTab", "Wildcard Move", "Prompt・Tag", "wildcard.move"),
    ToolDescriptor("ZipperTab", "Zipper", "Utility", "archive.zip"),
    ToolDescriptor("YouTubeDownloaderTab", "YouTube Downloader", "Image・Video", "video.youtube_download"),
    ToolDescriptor("VideoReencoderTab", "Video Reencoder", "Image・Video", "video.reencode"),
    ToolDescriptor("DependencyStatusTab", "依存状態", "Development", "developer.dependency_status"),
    ToolDescriptor("OllamaPromptTab", "Ollama Prompt", "AI", "prompt.ollama"),
    ToolDescriptor("ToukaEnhancerTab", "半透明素材強調", "Image・Video", "image.touka_enhancer"),
    ToolDescriptor("ToukaEvaluationReportTab", "Touka評価履歴", "Image・Video", "image.touka_evaluation_report"),
    ToolDescriptor("CharacterRegistryTab", "Character Registry", "Character"),
    ToolDescriptor("ToukaTrainingTab", "Touka学習", "Image・Video"),
    ToolDescriptor("OutfitWildcardTab", "服装ワイルドカード", "Image・Video"),
    ToolDescriptor("ModelTrainingTab", "モデル学習", "Image・Video"),
)


# {
#   責務: [validate_descriptors: ツール定義の空項目と ID・settings ID の重複を検出する]
#   処理: [
#     1: 各ツールの id・label・category が空でないか確かめる
#     2: idが重複していないか確かめる
#     3: 有効なsettings IDが重複していないか確かめる
#     4: 検証済みの定義を元の順序で返す
#   ]
#   引数: [
#     descriptors: 検証するToolDescriptorの列
#   ]
#   戻り値: [
#     tuple[ToolDescriptor, ...]: 検証済みのToolDescriptor
#   ]
#   エラー: [
#     ValueError: 空の項目・ID重複・settings ID重複がある場合
#   ]
# }
def validate_descriptors(descriptors) -> tuple[ToolDescriptor, ...]:
    checked = tuple(descriptors)
    seen_ids: set[str] = set()
    seen_settings_ids: set[str] = set()
    for descriptor in checked:
        if not (descriptor.id and descriptor.label and descriptor.category):
            raise ValueError(f"ツール定義の項目が空です: {descriptor!r}")
        if descriptor.id in seen_ids:
            raise ValueError(f"ツールIDが重複しています: {descriptor.id}")
        seen_ids.add(descriptor.id)
        settings_id = descriptor.effective_settings_id()
        if settings_id in seen_settings_ids:
            raise ValueError(f"settings IDが重複しています: {settings_id}")
        seen_settings_ids.add(settings_id)
    return checked


# {
#   責務: [catalog_entries: ToolDescriptorから旧カタログ形式の(id, label, category)を導出する]
#   処理: [
#     1: 定義を検証する
#     2: 元の順序で(id, label, category)へ変換する
#   ]
#   引数: [
#     descriptors: 変換するToolDescriptorの列
#   ]
#   戻り値: [
#     tuple[tuple[str, str, str], ...]: 旧カタログ形式の行
#   ]
# }
def catalog_entries(descriptors) -> tuple[tuple[str, str, str], ...]:
    return tuple((item.id, item.label, item.category) for item in validate_descriptors(descriptors))


# {
#   責務: [explicit_settings_ids: 明示settings IDを持つツールの保存キー対応表を導出する]
#   処理: [
#     1: settings_idが指定されたツールだけを抜き出す
#     2: id から settings_id への対応表にする
#   ]
#   引数: [
#     descriptors: 対応表の元になるToolDescriptorの列
#   ]
#   戻り値: [
#     dict[str, str]: 旧tab class名（id）からsettings IDへの対応表
#   ]
# }
def explicit_settings_ids(descriptors=TOOL_DESCRIPTORS) -> dict[str, str]:
    return {item.id: item.settings_id for item in validate_descriptors(descriptors) if item.settings_id}


# 既存の呼び出し元が使う旧カタログ形式。TOOL_DESCRIPTORSから導出する。
TAB_CATALOG = catalog_entries(TOOL_DESCRIPTORS)


# {
#   責務: [tab_index: ツールIDの旧タブ上の位置を返す]
#   処理: [
#     1: 定義を検証する
#     2: 元の順序でidを探す
#     3: 見つからなければ例外にする
#   ]
#   引数: [
#     tool_id: 探すツールID
#     descriptors: 探す対象のToolDescriptorの列
#   ]
#   戻り値: [
#     int: 0から始まる位置
#   ]
#   エラー: [
#     ValueError: 未知のツールIDの場合
#   ]
# }
def tab_index(tool_id: str, descriptors=TOOL_DESCRIPTORS) -> int:
    for index, item in enumerate(validate_descriptors(descriptors)):
        if item.id == tool_id:
            return index
    raise ValueError(f"Unknown legacy tool: {tool_id}")
