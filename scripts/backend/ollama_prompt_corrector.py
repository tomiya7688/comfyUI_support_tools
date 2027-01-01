from __future__ import annotations

# {
# 責務: [ OllamaPromptCorrector: Ollama APIで自由文を画像生成向けのタグへ整形する ]
# フィールド: [ INSTRUCTION: Ollamaへ渡す整形指示文 ]
# 処理: [ 1: 利用可能なモデル名を取得する, 2: 指示文と入力文から要求を作る, 3: 生成結果を取り出して返す ]
# }
class OllamaPromptCorrector:
    """Ollama APIで自由文を画像生成向けタグへ整形する。"""
    INSTRUCTION = "Convert the user's request into a concise comma-separated image generation prompt. Keep useful English tags, translate Japanese concepts into common English image tags, and output only the prompt without explanation."
    # {
    # 責務: [ models: Ollamaで利用可能なモデル名の一覧を取得する ]
    # 処理: [ 1: /api/tagsへGET要求を送る, 2: 失敗時は例外にする, 3: モデル名を空でない文字列として集める ]
    # 引数: [ api_url: OllamaのベースURL, requests_module: requests互換モジュール ]
    # 戻り値: [ names: モデル名の一覧 ]
    # エラー: [ HTTPError: 応答が失敗した場合 ]
    # 副作用: [ 通信: Ollamaへ要求を送る ]
    # }
    def models(self, api_url: str, requests_module) -> list[str]:
        response=requests_module.get(api_url.rstrip("/")+"/api/tags",timeout=10); response.raise_for_status()
        return [str(item.get("name","")).strip() for item in response.json().get("models",[]) if str(item.get("name","")).strip()]
    # {
    # 責務: [ payload: Ollama生成APIへ送る要求本文を作る ]
    # 処理: [ 1: 指示文と入力文を連結する, 2: 非ストリーム・低温度の設定を加える, 3: 要求本文を返す ]
    # 引数: [ model: Ollamaモデル名, source: 校正前の入力文 ]
    # 戻り値: [ body: 要求本文の辞書 ]
    # }
    def payload(self, model: str, source: str) -> dict:
        return {"model":model,"prompt":f"{self.INSTRUCTION}\n\nUser request:\n{source.strip()}","stream":False,"options":{"temperature":0.2}}
    # {
    # 責務: [ correct: 入力文をOllamaで画像生成向けのタグへ校正する ]
    # 処理: [ 1: 入力文とモデル名が空でないか確認する, 2: /api/generateへPOSTする, 3: 応答の文字列を整える, 4: 空なら例外にする, 5: 校正結果を返す ]
    # 引数: [ api_url: OllamaのベースURL, model: Ollamaモデル名, source: 校正前の入力文, requests_module: requests互換モジュール ]
    # 戻り値: [ prompt: 校正後のプロンプト ]
    # エラー: [ ValueError: 入力文またはモデル名が空の場合, RuntimeError: 応答が空の場合 ]
    # 副作用: [ 通信: Ollamaへ生成要求を送る ]
    # }
    def correct(self, api_url: str, model: str, source: str, requests_module) -> str:
        if not source.strip(): raise ValueError("校正するプロンプトを入力してください")
        if not model.strip(): raise ValueError("Ollamaモデルを指定してください")
        response=requests_module.post(api_url.rstrip("/")+"/api/generate",json=self.payload(model,source),timeout=180); response.raise_for_status()
        result=str(response.json().get("response","")).strip()
        if not result: raise RuntimeError("Ollamaからプロンプトを取得できませんでした")
        return result
