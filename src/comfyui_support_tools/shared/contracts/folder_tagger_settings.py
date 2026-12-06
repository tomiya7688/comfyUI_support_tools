from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

# タグ除外の既定値（従来のFolder Taggerタブの既定値と同じ）
DEFAULT_EXCLUDE_TAGS = (
    "worst quality, low quality, normal quality, lowres, blurry, jpeg artifacts, "
    "bad anatomy, bad hands, extra fingers, missing fingers, text, error, signature, "
    "watermark, username, artist name, animal ears, furry, censored, sfw"
)


# {
#   責務: [FolderTaggerSettings: Folder Taggerタブの処理設定をGUI非依存で表す]
#   フィールド: [input_dir: 画像フォルダ, output_file: 出力TXT, tagger_kind: Taggerの種類名, api_url: Tagger APIのURL, model: Taggerのモデル名, threshold: タグ閾値の入力文字列, character_threshold: character閾値の入力文字列, timeout: タイムアウト秒の入力文字列, additional: 先頭に付与するタグ, exclude: 除外タグ, recursive: サブフォルダを処理するか, overwrite: 出力TXTを上書きするか, gif_average: GIFフレームを平均するか, character_crop: キャラクター部分を切り出すか, split_categories: カテゴリ別にも出力するか, tag_videos: 動画もタグ付けするか, video_frames: 動画から抽出するフレーム数]
#   処理: [処理開始時点の入力値を保持し、プリセットのキーとの相互変換を行う]
#   補足: [input_dir・output_file・api_url・modelの既定値は実行環境の設定で決まるため空文字とし、タブ側の初期値で補う]
# }
@dataclass(frozen=True)
class FolderTaggerSettings:
    input_dir: str = ""
    output_file: str = ""
    tagger_kind: str = "PixAI Tagger"
    api_url: str = ""
    model: str = ""
    threshold: str = "0.35"
    character_threshold: str = "0.85"
    timeout: str = "300"
    additional: str = ""
    exclude: str = DEFAULT_EXCLUDE_TAGS
    recursive: bool = True
    overwrite: bool = True
    gif_average: bool = True
    character_crop: bool = False
    split_categories: bool = False
    tag_videos: bool = False
    video_frames: int = 8

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: 従来の読込と同じく値をそのまま渡す]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [FolderTaggerSettings: 復元した設定値]
    #   補足: [従来のload_presetは型変換をせず、Tk変数のset()に任せていたため、値はそのまま保持する]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: FolderTaggerSettings
    ) -> FolderTaggerSettings:
        return cls(
            input_dir=values.get("input_dir", current.input_dir),
            output_file=values.get("output_file", current.output_file),
            tagger_kind=values.get("tagger_kind", current.tagger_kind),
            api_url=values.get("api_url", current.api_url),
            model=values.get("model", current.model),
            threshold=values.get("threshold", current.threshold),
            character_threshold=values.get("character_threshold", current.character_threshold),
            timeout=values.get("timeout", current.timeout),
            additional=values.get("additional", current.additional),
            exclude=values.get("exclude", current.exclude),
            recursive=values.get("recursive", current.recursive),
            overwrite=values.get("overwrite", current.overwrite),
            gif_average=values.get("gif_average", current.gif_average),
            character_crop=values.get("character_crop", current.character_crop),
            split_categories=values.get("split_categories", current.split_categories),
            tag_videos=values.get("tag_videos", current.tag_videos),
            video_frames=values.get("video_frames", current.video_frames),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [従来のsave_presetと同じキー名で辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_dir": self.input_dir,
            "output_file": self.output_file,
            "tagger_kind": self.tagger_kind,
            "api_url": self.api_url,
            "model": self.model,
            "threshold": self.threshold,
            "character_threshold": self.character_threshold,
            "timeout": self.timeout,
            "additional": self.additional,
            "exclude": self.exclude,
            "recursive": self.recursive,
            "overwrite": self.overwrite,
            "gif_average": self.gif_average,
            "character_crop": self.character_crop,
            "split_categories": self.split_categories,
            "tag_videos": self.tag_videos,
            "video_frames": self.video_frames,
        }
