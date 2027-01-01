from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.brace_balance_checker import find_brace_error
from comfyui_support_tools.shared.contracts.check_braces_settings import CheckBracesSettings

# {
# 責務: [ CheckBracesTab: 括弧バランス確認タブのUIと確認処理を管理する ]
# フィールド: [ input_dir: 確認対象フォルダ, preset_store: プリセット保存先, preset_name: 選択中プリセット名, preset_combo: プリセット選択欄, logbox: 結果表示欄 ]
# 処理: [ 1: 入力欄とボタンを配置する, 2: txtファイルの括弧を順に確認する, 3: 結果をログへ出す ]
# }
class CheckBracesTab(ttk.Frame):
    DEFAULT_DIR = str(WILDCARDS_DIR / "anime_character")
    # {
    # 責務: [ __init__: タブを生成し画面部品を組み立てる ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力欄とプリセット欄を作る, 3: 実行ボタンを配置する ]
    # 引数: [ master: 親widget ]
    # 戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master,padding=10); self.input_dir=tk.StringVar(value=self.DEFAULT_DIR)
        self.preset_store = PresetStore("check_braces"); self.preset_name = tk.StringVar()
        LabeledPathRow(self,"input_dir",self.input_dir,mode="dir").pack(fill="x",pady=4)
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons,text="{} バランス確認",command=lambda:_safe_thread(self.logbox,self.run)).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox=LogBox(self); self.logbox.pack(fill="both",expand=True); self._refresh_preset_choices()
    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: []
    # 戻り値: []
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())
    # {
    #   責務: [settings: 画面のTk変数をCheckBracesSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [CheckBracesSettings: 処理へ渡す設定値]
    # }
    def settings(self): return CheckBracesSettings(input_dir=self.input_dir.get())
    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する, 4: 失敗時はログへ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset()); self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error: self.logbox.log(f"プリセット保存エラー: {error}")
    # {
    # 責務: [ load_preset: 選択中のプリセットを入力欄へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 入力フォルダへ反映する, 3: 失敗時はログへ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def load_preset(self):
        try:
            self.input_dir.set(CheckBracesSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()).input_dir); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")
    # {
    # 責務: [ check_file: 1ファイルの括弧バランスを確認する ]
    # 処理: [ 1: UTF-8でファイルを開く, 2: 括弧の誤りを探す, 3: 誤りをログへ出す ]
    # 引数: [ path: 確認するtxtファイルのパス ]
    # 戻り値: [ ok: 誤りが無ければtrue ]
    # }
    def check_file(self,path):
        with open(path,"r",encoding="utf-8") as f:
            error=find_brace_error(str(path),f)
        if error: self.logbox.log(error); return False
        return True
    # {
    # 責務: [ run: 入力フォルダ内のtxtを順に確認する ]
    # 処理: [ 1: 入力フォルダのtxtを列挙する, 2: 各ファイルを確認する, 3: 全体の結果をログへ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def run(self):
        import glob
        files=sorted(glob.glob(os.path.join(self.settings().input_dir.strip(),"*.txt")))
        if not files: self.logbox.log("txtファイルが見つかりません"); return
        err=any(not self.check_file(f) for f in files)
        self.logbox.log("One or more files have unbalanced or premature braces." if err else "All files have balanced braces.")
