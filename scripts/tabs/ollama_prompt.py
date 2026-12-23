from __future__ import annotations
import threading
from ..context import *
from ..backend.ollama_prompt_corrector import OllamaPromptCorrector
from ..services import LogBox
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.ollama_prompt_settings import OllamaPromptSettings

# {
# 責務: [ OllamaPromptTab: Ollamaでタグ校正を行うタブを管理する ]
# フィールド: [ api_url: OllamaのAPI URL, model: 使用モデル, source: 入力欄, result: 出力欄, preset_store: プリセット保存先 ]
# 処理: [ 1: 画面部品を配置する, 2: モデル一覧を取得する, 3: 入力文をタグへ校正する ]
# }
class OllamaPromptTab(ttk.Frame):
    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: API URLとモデルの変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self,master):
        super().__init__(master,padding=10); self.api_url=tk.StringVar(value="http://127.0.0.1:11434"); self.model=tk.StringVar(); self.preset_name=tk.StringVar(); self.preset_store=PresetStore("ollama_prompt"); self._build()
    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: API URLとモデルの欄を置く, 2: 入力欄と操作ボタンを置く, 3: 出力欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        row=ttk.Frame(self); row.pack(fill="x",pady=3); ttk.Label(row,text="Ollama API",width=16).pack(side="left"); ttk.Entry(row,textvariable=self.api_url).pack(side="left",fill="x",expand=True); ttk.Button(row,text="モデル一覧",command=self.refresh_models).pack(side="left",padx=4)
        row=ttk.Frame(self); row.pack(fill="x",pady=3); ttk.Label(row,text="モデル",width=16).pack(side="left"); self.model_combo=ttk.Combobox(row,textvariable=self.model); self.model_combo.pack(side="left",fill="x",expand=True)
        ttk.Label(self,text="入力（日本語・自由文可）").pack(anchor="w",pady=(6,0)); self.source=tk.Text(self,height=7); self.source.pack(fill="both",expand=True)
        buttons=ttk.Frame(self); buttons.pack(fill="x",pady=6); ttk.Button(buttons,text="タグへ校正",command=self.start).pack(side="left"); ttk.Label(buttons,text="preset").pack(side="left",padx=(16,4)); self.preset_combo=ttk.Combobox(buttons,textvariable=self.preset_name,width=18); self.preset_combo.pack(side="left"); ttk.Button(buttons,text="保存",command=self.save_preset).pack(side="left",padx=4); ttk.Button(buttons,text="読込",command=self.load_preset).pack(side="left",padx=4)
        ttk.Label(self,text="出力").pack(anchor="w"); self.result=tk.Text(self,height=7); self.result.pack(fill="both",expand=True); self.logbox=LogBox(self); self.logbox.pack(fill="both",expand=True); self._refresh()
    # {
    # 責務: [ _refresh: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh(self): self.preset_combo.configure(values=self.preset_store.names())
    # {
    # 責務: [ refresh_models: モデル一覧の取得を別スレッドで開始する ]
    # 処理: [ 1: 取得処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def refresh_models(self): threading.Thread(target=self._refresh_models,daemon=True).start()
    # {
    # 責務: [ _refresh_models: Ollamaからモデル一覧を取得し、欄へ反映する ]
    # 処理: [ 1: requestsの存在を確認する, 2: モデル一覧を取得する, 3: 未設定なら先頭のモデルを設定する, 4: 件数をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # エラー: [ Exception: 取得に失敗した場合、エラー内容をログへ出す ]
    # }
    def _refresh_models(self):
        try:
            if requests is None: raise RuntimeError("requests がありません")
            models=OllamaPromptCorrector().models(self.api_url.get(),requests); self.after(0,lambda:self.model_combo.configure(values=models));
            if models and not self.model.get(): self.after(0,lambda:self.model.set(models[0]))
            self.logbox.log(f"モデル一覧: {len(models)}件")
        except Exception as error:self.logbox.log(f"モデル一覧エラー: {error}")
    # {
    # 責務: [ start: 校正処理を別スレッドで開始する ]
    # 処理: [ 1: 処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self): threading.Thread(target=self.run,daemon=True).start()
    # {
    # 責務: [ run: 入力文をOllamaで校正し、結果欄へ出す ]
    # 処理: [ 1: requestsの存在を確認する, 2: 設定と入力文から校正を依頼する, 3: 結果を出力欄へ表示する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # エラー: [ Exception: 校正に失敗した場合、エラー内容をログへ出す ]
    # }
    def run(self):
        try:
            if requests is None: raise RuntimeError("requests がありません")
            s=self.settings(); result=OllamaPromptCorrector().correct(s.api_url,s.model,self.source.get("1.0","end"),requests); self.result.delete("1.0","end"); self.result.insert("end",result); self.logbox.log("校正完了")
        except Exception as error:self.logbox.log(f"校正エラー: {error}")
    # {
    #   責務: [settings: 画面のTk変数をOllamaPromptSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [OllamaPromptSettings: 処理へ渡す設定値]
    # }
    def settings(self): return OllamaPromptSettings(api_url=self.api_url.get(),model=self.model.get(),source=self.source.get("1.0","end-1c"))
    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換して保存する, 2: プリセット名を更新する, 3: 候補を更新する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        path=self.preset_store.save(self.preset_name.get(),self.settings().to_preset()); self.preset_name.set(path.stem); self._refresh(); self.logbox.log(f"プリセットを保存しました: {path}")
    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        s=OllamaPromptSettings.from_preset(self.preset_store.load(self.preset_name.get()),self.settings()); self.api_url.set(s.api_url); self.model.set(s.model); self.source.delete("1.0","end"); self.source.insert("end",s.source); self.logbox.log("プリセットを読み込みました")
