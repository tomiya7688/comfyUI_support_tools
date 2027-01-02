"""AnimeTimm Tagger backendの登録検証と、設定からの結果正規化を行う純粋ロジック。

推論・モデル読込・GUI・外部コマンドは扱わない。
ラベル正規化と閾値適用は既存の animetimm_tag_normalizer を再利用し、ここでは重複実装しない。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.animetimm_tag_normalizer import (
    ScoredTag,
    TagThresholds,
    normalize_tagger_output,
    validate_score,
)

# 対応する出力形式。カテゴリ順・閾値適用・正規化済みラベルの ScoredTag 列を指す。
OUTPUT_FORMAT_SCORED_TAGS_V1 = "scored_tags_v1"
SUPPORTED_OUTPUT_FORMATS = (OUTPUT_FORMAT_SCORED_TAGS_V1,)

# 設定キー。モデル識別子と3カテゴリの閾値を必須とする。
SETTING_MODEL_ID = "model_id"
SETTING_GENERAL_THRESHOLD = "general_threshold"
SETTING_CHARACTER_THRESHOLD = "character_threshold"
SETTING_RATING_THRESHOLD = "rating_threshold"


# {
#   責務: [TaggerBackendRegistration: Tagger backendの名前・必須設定キー・出力形式の登録情報を保持する]
#   フィールド: [
#     name: backend名（小文字英数字とアンダースコアのみ）
#     output_format: 対応済みの出力形式名
#     required_setting_keys: 必須の設定キー列（空でなく重複しないこと）
#   ]
#   処理: [
#     1: 生成直後に名前・出力形式・必須設定キーの妥当性を検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: 名前・出力形式・必須設定キーのいずれかが不正な場合]
# }
@dataclass(frozen=True)
class TaggerBackendRegistration:
    name: str
    output_format: str
    required_setting_keys: tuple[str, ...]

    # {
    #   責務: [__post_init__: 生成直後に登録情報の各項目を検証する]
    #   処理: [
    #     1: nameが小文字英数字とアンダースコアだけの空でない文字列か確認する
    #     2: output_formatが対応済みの出力形式か確認する
    #     3: required_setting_keysが空でなく重複のない文字列列か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 登録情報のいずれかが不正な場合]
    # }
    def __post_init__(self) -> None:
        if not self.name or not all(c.islower() or c.isdigit() or c == "_" for c in self.name):
            raise ValueError("backend名は小文字英数字とアンダースコアだけで指定してください")
        if self.output_format not in SUPPORTED_OUTPUT_FORMATS:
            raise ValueError("未対応のTagger出力形式です")
        keys = self.required_setting_keys
        if not keys or not all(isinstance(key, str) and key for key in keys):
            raise ValueError("必須設定キーは空でない文字列で指定してください")
        if len(set(keys)) != len(keys):
            raise ValueError("必須設定キーが重複しています")


# AnimeTimm系Taggerの登録情報。PixAI等の既存backend登録（tagger_backend.py）は変更しない。
ANIMETIMM_REGISTRATION = TaggerBackendRegistration(
    name="animetimm",
    output_format=OUTPUT_FORMAT_SCORED_TAGS_V1,
    required_setting_keys=(
        SETTING_MODEL_ID,
        SETTING_GENERAL_THRESHOLD,
        SETTING_CHARACTER_THRESHOLD,
        SETTING_RATING_THRESHOLD,
    ),
)


# {
#   責務: [validate_settings: 登録済みbackendの必須設定キーが揃い、値が妥当か検証する]
#   処理: [
#     1: 必須設定キーがすべて存在するか確認する
#     2: model_idが空でない文字列か確認する
#     3: 各閾値が0以上1以下の有限数か確認する
#   ]
#   引数: [
#     settings: 設定キーと値の対応表
#     registration: 検証に使うbackend登録情報（省略時はAnimeTimm）
#   ]
#   戻り値: [検証済みのTagThresholds]
#   エラー: [ValueError: 必須キーの欠落、model_idの不正、閾値の範囲外・非数値の場合]
# }
def validate_settings(
    settings: Mapping[str, object],
    registration: TaggerBackendRegistration = ANIMETIMM_REGISTRATION,
) -> TagThresholds:
    missing = [key for key in registration.required_setting_keys if key not in settings]
    if missing:
        raise ValueError("Tagger設定に必須キーがありません: " + ", ".join(missing))
    model_id = settings[SETTING_MODEL_ID]
    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("model_idは空でない文字列で指定してください")
    return TagThresholds(
        general=validate_score(settings[SETTING_GENERAL_THRESHOLD]),
        character=validate_score(settings[SETTING_CHARACTER_THRESHOLD]),
        rating=validate_score(settings[SETTING_RATING_THRESHOLD]),
    )


# {
#   責務: [normalize_backend_result: AnimeTimm backendの生カテゴリ出力を設定の閾値で絞り、正規化した結果へ変換する]
#   処理: [
#     1: validate_settingsで設定を検証し、閾値を得る
#     2: 既存のnormalize_tagger_outputへ出力と閾値を渡して正規化・閾値適用を行う
#   ]
#   引数: [
#     groups: カテゴリ名をキーとし、（ラベル名, 信頼度）の組の列を値とする対応表
#     settings: 必須設定キーを含む設定の対応表
#   ]
#   戻り値: [ScoredTagの不変タプル（カテゴリ順、同カテゴリ内は信頼度の降順・ラベル名の昇順）]
#   エラー: [ValueError: 設定の不備、または出力のカテゴリ・ラベル・信頼度が不正な場合]
# }
def normalize_backend_result(
    groups: Mapping[str, Sequence[tuple[str, float]]],
    settings: Mapping[str, object],
) -> tuple[ScoredTag, ...]:
    thresholds = validate_settings(settings)
    return normalize_tagger_output(groups, thresholds)
