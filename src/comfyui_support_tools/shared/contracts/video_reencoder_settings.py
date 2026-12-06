from __future__ import annotations

from dataclasses import dataclass


# {
#   責務: [VideoReencoderSettings: 動画再エンコードタブの処理設定をGUI非依存で表す]
#   フィールド: [input_dir: 入力動画フォルダ, output_dir: 出力先フォルダ, recursive: サブフォルダも処理するか, scene_split: シーン検出で分割出力するか, scene_threshold: シーン検出閾値の文字列, auto_settings: 動画内容から設定を自動提案するか, codec: 動画コーデック, encode_preset: 速度プリセット, max_height: 最大高さの文字列, target_mb: 目標サイズMBの文字列, crf: CRF値の文字列, audio_kbps: 音声kbpsの文字列, cpu_cores: 使用CPU論理数の文字列]
#   処理: [画面の入力文字列をそのまま保持し、数値への変換と検証は処理側で行う]
#   補足: [このタブにはプリセット保存機能がないため、プリセット変換は持たない]
# }
@dataclass(frozen=True)
class VideoReencoderSettings:
    input_dir: str = ""
    output_dir: str = ""
    recursive: bool = True
    scene_split: bool = False
    scene_threshold: str = "0.40"
    auto_settings: bool = False
    codec: str = "h264"
    encode_preset: str = "medium"
    max_height: str = "1080"
    target_mb: str = ""
    crf: str = "23"
    audio_kbps: str = "128"
    cpu_cores: str = ""
