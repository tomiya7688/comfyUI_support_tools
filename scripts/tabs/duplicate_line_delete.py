from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.duplicate_line_file import clean_file
from comfyui_support_tools.shared.contracts.duplicate_line_delete_settings import DuplicateLineDeleteSettings

# {
# 責務: [ DuplicateLineDeleteTab: 重複行削除タブのUIと削除処理を管理する ]
# フィールド: [ target_file: 対象txtのパス, ignore_case: 大小文字を同一視するか, ignore_spaces: 空白の差を同一視するか, preset_store: プリセット保存先, preset_name: 選択中プリセット名, logbox: 結果表示欄 ]
# 処理: [ 1: 対象ファイル欄と同一視オプションを配置する, 2: プレビューまたは実行で重複行を削除する, 3: 件数をログへ出す ]
# 補足: [ 実行時は原子的に更新し、プレビューではファイルを変更しない ]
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
        self.ignore_case = tk.BooleanVar(value=False)
        self.ignore_spaces = tk.BooleanVar(value=False)
        self.preset_store = PresetStore("duplicate_line_delete")
        self.preset_name = tk.StringVar()
        LabeledPathRow(self,"対象txt",self.target_file,mode="file",filetypes=[("Text files","*.txt"),("All files","*.*")]).pack(fill="x",pady=4)
        options = ttk.Frame(self); options.pack(fill="x", pady=(0, 3))
        ttk.Checkbutton(options, text="大小文字を同一視する", variable=self.ignore_case).pack(side="left")
        ttk.Checkbutton(options, text="空白の差を同一視する", variable=self.ignore_spaces).pack(side="left", padx=(12, 0))
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons,text="プレビュー",command=lambda:_safe_thread(self.logbox,self.preview)).pack(side="left")
        ttk.Button(buttons,text="重複行を削除",command=lambda:_safe_thread(self.logbox,self.run)).pack(side="left", padx=(8, 0))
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
    def settings(self): return DuplicateLineDeleteSettings(target_file=self.target_file.get(), ignore_case=self.ignore_case.get(), ignore_spaces=self.ignore_spaces.get())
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
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 対象ファイルと同一視オプションへ反映する, 3: 失敗時はログへ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def load_preset(self):
        try:
            s = DuplicateLineDeleteSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()); self.target_file.set(s.target_file); self.ignore_case.set(s.ignore_case); self.ignore_spaces.set(s.ignore_spaces); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")
    # {
    # 責務: [ preview: 対象txtの重複行を数え、ファイルを変更せずに結果を出す ]
    # 処理: [ 1: 既定のプレビュー処理を呼ぶ ]
    # 引数: []
    # 戻り値: []
    # }
    def preview(self): self.clean(dry_run=True)
    # {
    # 責務: [ run: 対象txtから重複行を削除して原子的に更新する ]
    # 処理: [ 1: 実行モードで削除処理を呼ぶ ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 対象txtファイルを原子的に更新する ]
    # }
    def run(self): self.clean(dry_run=False)
    # {
    # 責務: [ clean: 重複行の除去を実行し、結果をログへ出す ]
    # 処理: [ 1: 対象パスの存在を確認する, 2: 入力方式と同一視オプションで除去する, 3: 実行時はファイルを原子的に更新する, 4: 件数と書式の保持結果をログへ出す ]
    # 引数: [ dry_run: 書き込まずに結果だけ出すか ]
    # 戻り値: []
    # 副作用: [ dry_runが偽のとき対象txtファイルを更新する ]
    # エラー: [ OSError: 読み書きに失敗した場合、エラーをログへ出す ]
    # }
    def clean(self, dry_run):
        s = self.settings()
        path = s.target_file.strip()
        if not os.path.isfile(path): self.logbox.log(f"ファイルが存在しません: {path}"); return
        try:
            result = clean_file(Path(path), ignore_case=s.ignore_case, ignore_spaces=s.ignore_spaces, dry_run=dry_run)
        except Exception as error: self.logbox.log(f"エラー: {path} を処理できませんでした（ファイルは変更していません）。{error}"); return
        self.logbox.log(f"元の行数: {result.total_lines}")
        self.logbox.log(f"削除された行数: {result.removed_lines}")
        self.logbox.log(f"新しい行数: {result.kept_lines}")
        self.logbox.log("改行形式: CRLF" if result.newline == "\r\n" else "改行形式: LF")
        self.logbox.log("完了しました（プレビューのみ・ファイルは変更していません）" if dry_run else "完了しました")
