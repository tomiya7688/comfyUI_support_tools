from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [OllamaPromptSettings: Ollama校正タブの設定値をGUI非依存で表す]
#   フィールド: [api_url: OllamaのAPI URL, model: 使用するモデル名, source: 校正前の入力文]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う（sourceは従来どおり空文字で補う）]
# }
@dataclass(frozen=True)
class OllamaPromptSettings:
    api_url: str = "http://127.0.0.1:11434"
    model: str = ""
    source: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: api_urlとmodelは欠けた場合に現在値を使う, 3: sourceは欠けた場合に空文字を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [OllamaPromptSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: OllamaPromptSettings
    ) -> OllamaPromptSettings:
        return cls(
            api_url=values.get("api_url", current.api_url),
            model=values.get("model", current.model),
            source=values.get("source", ""),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"api_url": self.api_url, "model": self.model, "source": self.source}
