from __future__ import annotations

import re
from dataclasses import dataclass

# タグ区切り（ComfyUIのプロンプト表記に合わせたカンマ＋半角空白）
_TAG_SEPARATOR = ", "
# タグ末尾の重み記法（例: ":1.2"）にマッチする正規表現
_WEIGHT_SUFFIX = re.compile(r":\s*[-+]?\d+(\.\d+)?$")
# 重複判定時に前後から取り除く囲み記号
_WRAP_CHARS = "()[]{}"
# 追記区切りとして末尾から取り除く文字（空白とカンマ）
_TRAILING_SEPARATORS = re.compile(r"[\s,]+$")


# {
# 責務: [ normalize_tag: 重複判定用にタグ文字列を正規化する ]
# 処理: [
#   1: 前後の空白と囲み記号を除く,
#   2: 末尾の重み記法を除く,
#   3: 再度前後の囲み記号と空白を除く,
#   4: 小文字化し、アンダースコアを空白に揃える
# ]
# 引数: [ tag: 正規化前のタグ文字列 ]
# 戻り値: [ str: 判定用に正規化したタグ。空のタグは空文字 ]
# }
def normalize_tag(tag: str) -> str:
    # 囲み記号と重み記法を取り除き、表記ゆれを吸収する
    text = _WEIGHT_SUFFIX.sub("", tag.strip().strip(_WRAP_CHARS).strip())
    text = text.strip().strip(_WRAP_CHARS).strip()
    return text.casefold().replace("_", " ")


# {
# 責務: [ LoraRecommendedPrompt: LoRAの推奨トリガー語を保持する不変データ ]
# フィールド: [
#   lora_name: 対象LoRAの識別名,
#   trigger_words: 推奨トリガー語の列（記載順）
# ]
# }
@dataclass(frozen=True)
class LoraRecommendedPrompt:
    lora_name: str
    trigger_words: tuple[str, ...]


# {
# 責務: [ PromptAppendResult: 推奨トリガー語の追記結果を保持する不変データ ]
# フィールド: [
#   prompt: 追記後のプロンプト全文,
#   added_terms: 今回新たに追加したトリガー語（追加順）
# ]
# }
@dataclass(frozen=True)
class PromptAppendResult:
    prompt: str
    added_terms: tuple[str, ...]


# {
# 責務: [ _existing_tag_keys: 既存プロンプトに含まれるタグの判定キー集合を作る ]
# 処理: [
#   1: カンマで分割する,
#   2: 各タグを正規化する,
#   3: 空でないキーを集合にまとめる
# ]
# 引数: [ prompt: 既存のプロンプト文字列 ]
# 戻り値: [ set[str]: 正規化済みタグの集合 ]
# }
def _existing_tag_keys(prompt: str) -> set[str]:
    keys: set[str] = set()
    for raw_tag in prompt.split(","):
        key = normalize_tag(raw_tag)
        if key:
            keys.add(key)
    return keys


# {
# 責務: [ append_recommended_prompt: 既存プロンプトに無い推奨トリガー語だけを決定的に追記する ]
# 処理: [
#   1: 引数の型を検証する,
#   2: 既存タグの判定キーを集める,
#   3: 推奨トリガー語を前後空白除去して順に判定し、空と重複を除く,
#   4: 追加語が無ければ元のプロンプトをそのまま返す,
#   5: 既存末尾の空白とカンマを整え、追加語をカンマ区切りで連結する
# ]
# 引数: [
#   existing_prompt: 既存のプロンプト文字列,
#   recommendation: 対象LoRAの推奨トリガー語
# ]
# 戻り値: [ PromptAppendResult: 追記後のプロンプトと今回追加した語 ]
# エラー: [
#   TypeError: 引数または推奨トリガー語の型が文字列でない場合,
#   ValueError: トリガー語にカンマが含まれ、タグ区切りを壊す場合
# ]
# 補足: [ 同じ入力には常に同じ結果を返す。外部状態は読まない ]
# }
def append_recommended_prompt(
    existing_prompt: str,
    recommendation: LoraRecommendedPrompt,
) -> PromptAppendResult:
    if not isinstance(existing_prompt, str):
        raise TypeError("existing_promptは文字列で指定してください")
    if not isinstance(recommendation, LoraRecommendedPrompt):
        raise TypeError("recommendationはLoraRecommendedPromptで指定してください")

    # 既存タグと推奨語の両方について重複判定を行う
    seen = _existing_tag_keys(existing_prompt)
    added: list[str] = []
    for word in recommendation.trigger_words:
        if not isinstance(word, str):
            raise TypeError("trigger_wordsの要素は文字列で指定してください")
        term = word.strip()
        if "," in term:
            raise ValueError(f"トリガー語にカンマは含められません: {term}")
        key = normalize_tag(term)
        # 空の語と既出の語（既存プロンプトまたは同じ推奨内）は追加しない
        if not key or key in seen:
            continue
        seen.add(key)
        added.append(term)

    # 追加語が無い場合は入力をそのまま返す
    if not added:
        return PromptAppendResult(prompt=existing_prompt, added_terms=())

    # 既存末尾の空白とカンマを除いてから区切りを付け直す
    base = _TRAILING_SEPARATORS.sub("", existing_prompt)
    appended = _TAG_SEPARATOR.join(added)
    if base:
        new_prompt = base + _TAG_SEPARATOR + appended
    else:
        new_prompt = appended
    return PromptAppendResult(prompt=new_prompt, added_terms=tuple(added))
