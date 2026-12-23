from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.duplicate_line_remover import remove_duplicate_lines
from comfyui_support_tools.shared.contracts.duplicate_line_delete_settings import DuplicateLineDeleteSettings

# {
# 責務: [ DuplicateLineDeleteTab: 重複行削除タブのUIと削除処理を管理する ]
# フィールド: [ target_file: 対象txtのパス, preset_store: プリセット保存先, preset_name: 選択中プリセット名, logbox: 結果表示欄 ]
# 処理: [ 1: 対象ファイル欄を配置する, 2: 重複行を削除する, 3: 件数をログへ出す ]
# }
class DuplicateLineDeleteTab(ttk.Frame):
    DEFAULT_FILE = str(WILDCARDS_DIR / "anime_character_name.txt")
    # {
    # 責務: [ __init__: タブを生成し画面部品を組み立てる ]
    # 処理: [ 1: 親Frameを初期化する, 2: 対象ファイル欄とプリセット欄を作る, 3: 実行ボタンを配置する ]
    # 引数: [ master: 親widget ]
    # 戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.target_file=tk.StringVar(value=self.DEFAULT_FILE)
        self.preset_store = PresetStore("duplicate_line_delete")
        self.preset_name = tk.StringVar()
        LabeledPathRow(self,"対象txt",self.target_file,mode="file",filetypes=[("Text files","*.txt"),("All files","*.*")]).pack(fill="x",pady=4)
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons,text="重複行を削除",command=lambda:_safe_thread(self.logbox,self.run)).pack(side="left")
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
    #   責務: [settings: 画面のTk変数をDuplicateLineDeleteSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [DuplicateLineDeleteSettings: 処理へ渡す設定値]
    # }
    def settings(self): return DuplicateLineDeleteSettings(target_file=self.target_file.get())
    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 失敗時はログへ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset()); self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error: self.logbox.log(f"プリセット保存エラー: {error}")
    # {
    # 責務: [ load_preset: 選択中のプリセットを対象ファイル欄へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 対象ファイル欄へ反映する, 3: 失敗時はログへ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def load_preset(self):
        try:
            self.target_file.set(DuplicateLineDeleteSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()).target_file); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")
    # {
    # 責務: [ run: 対象txtから重複行を削除して上書き保存する ]
    # 処理: [ 1: 対象パスの存在を確認する, 2: 行を読み込む, 3: 重複行を取り除く, 4: ファイルへ書き戻す, 5: 件数をログへ出す ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 対象txtファイルを上書きする ]
    # }
    def run(self):
        path=self.settings().target_file.strip()
        if not os.path.isfile(path): self.logbox.log(f"ファイルが存在しません: {path}"); return
        lines=Path(path).read_text(encoding="utf-8").splitlines(True)
        unique=remove_duplicate_lines(lines)
        Path(path).write_text("".join(unique),encoding="utf-8")
        self.logbox.log(f"元の行数: {len(lines)}")
        self.logbox.log(f"削除された行数: {len(lines)-len(unique)}")
        self.logbox.log(f"新しい行数: {len(unique)}")
        self.logbox.log("完了しました")
