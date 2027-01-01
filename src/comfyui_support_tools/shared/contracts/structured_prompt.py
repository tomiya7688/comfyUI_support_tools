from __future__ import annotations

from dataclasses import dataclass

# 構造化プロンプトのタグ分類（リスト項目）。順序は出力の採用順の基準として使う
STRUCTURED_PROMPT_TAG_KEYS = ("character", "style", "composition", "quality")
# 構造化プロンプトの文字列項目（必須）
STRUCTURED_PROMPT_TEXT_KEYS = ("positive_prompt", "negative_prompt")
# 1カテゴリに含めるタグ数の上限
MAX_TAGS_PER_CATEGORY = 64
# 1タグの文字数の上限
MAX_TAG_LENGTH = 100


# {
#   責務: [StructuredPrompt: Stable Diffusion向け構造化プロンプトを不変に保持する]
#   フィールド: [positive_prompt: 組み立て済みの肯定プロンプト, negative_prompt: 避けたい要素のプロンプト, character: 人物・キャラクターのタグ, style: 画風のタグ, composition: 構図のタグ, quality: 品質のタグ]
#   処理: [各フィールドの型と文字列の形式を検証する]
# }
@dataclass(frozen=True)
class StructuredPrompt:
    positive_prompt: str
    negative_prompt: str
    character: tuple[str, ...] = ()
    style: tuple[str, ...] = ()
    composition: tuple[str, ...] = ()
    quality: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 構造化プロンプトの型を検証する]
    #   処理: [文字列項目が str、タグ項目が str の tuple であることを確認する]
    #   引数: [self: 構造化プロンプト]
    #   戻り値: []
    #   エラー: [ValueError: 型が不正な場合]
    # }
    def __post_init__(self) -> None:
        for key in STRUCTURED_PROMPT_TEXT_KEYS:
            if not isinstance(getattr(self, key), str):
                raise ValueError(f"{key}は文字列で指定してください")
        for key in STRUCTURED_PROMPT_TAG_KEYS:
            value = getattr(self, key)
            if not isinstance(value, tuple) or any(not isinstance(tag, str) for tag in value):
                raise ValueError(f"{key}は文字列のtupleで指定してください")
