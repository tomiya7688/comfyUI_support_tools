from ..context import *
from ..context import _safe_thread
from ..services import *
from ..backend.tag_text_merger import TagTextMerger
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.text_merger_settings import TextMergerSettings

# {
# 責務: [ TextMergerTab: 複数txtのマージタブを管理する ]
# フィールド: [ folder: 対象フォルダ, output: 出力ファイル, deduplicate: 重複タグ除外の有無, allow_empty_output: TXTが無い場合も空出力を作るか, preset_store: プリセット保存先, preset_name: 選択中プリセット名 ]
# 処理: [ 1: 画面部品を配置する, 2: txtを結合して出力する ]
# 補足: [ 入力フォルダ不在や失敗時は既存の出力を変更しない ]
# }
class TextMergerTab(ttk.Frame):
    DEFAULT_FOLDER = USER_PATHS["text_merger_folder"]
    DEFAULT_OUTPUT = str(WILDCARDS_DIR / "many_prompt_by_artist" / "aie-92915941.txt")

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.folder = tk.StringVar(value=self.DEFAULT_FOLDER)
        self.output = tk.StringVar(value=self.DEFAULT_OUTPUT)
        self.deduplicate = tk.BooleanVar(value=True)
        self.allow_empty_output = tk.BooleanVar(value=False)
        self.preset_store = PresetStore("text_merger")
        self.preset_name = tk.StringVar()
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: フォルダと出力ファイルの欄を置く, 2: 重複除外のチェックを置く, 3: 実行ボタンとプリセット欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        LabeledPathRow(self, "フォルダ", self.folder, mode="dir").pack(fill="x", pady=4)
        LabeledPathRow(self, "出力ファイル", self.output, mode="save", filetypes=[("Text files", "*.txt"), ("All files", "*.*")]).pack(fill="x", pady=4)
        ttk.Checkbutton(self, text="重複タグを追加しない（既存の出力ファイルも照合）", variable=self.deduplicate).pack(anchor="w", pady=2)
        ttk.Checkbutton(self, text="TXTが無い場合も空の出力ファイルを作成する（既定: 既存の出力を保持）", variable=self.allow_empty_output).pack(anchor="w", pady=2)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="マージ実行", command=self.run_thread).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self._refresh_preset_choices()

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self):
        self.preset_combo.configure(values=self.preset_store.names())

    # {
    #   責務: [settings: 画面のTk変数をTextMergerSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [TextMergerSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return TextMergerSettings(folder=self.folder.get(), output=self.output.get(), deduplicate=self.deduplicate.get(), allow_empty_output=self.allow_empty_output.get())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する, 4: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem)
            self._refresh_preset_choices()
            self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error:
            self.logbox.log(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            s = TextMergerSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.folder.set(s.folder)
            self.output.set(s.output)
            self.deduplicate.set(s.deduplicate)
            self.allow_empty_output.set(s.allow_empty_output)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ run_thread: マージ処理を別スレッドで開始する ]
    # 処理: [ 1: 処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def run_thread(self):
        threading.Thread(target=self.merge, daemon=True).start()

    # {
    # 責務: [ merge: フォルダ内のtxtを結合して出力ファイルへ書き出す ]
    # 処理: [ 1: 入力を検証する, 2: 入力フォルダの存在を確認し、無ければ出力を変更せずエラーを出す, 3: フォルダ内のtxtを結合する, 4: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 追加分があるときだけ出力ファイルを原子的に更新する ]
    # エラー: [ 入力不在・書き込み失敗はログへ出し、既存の出力を保持する ]
    # 補足: [ 空の出力ファイルはallow_empty_outputが有効なときだけ作る ]
    # }
    def merge(self):
        s = self.settings()
        folder_path = s.folder.strip()
        output_file = s.output.strip()
        if not folder_path or not output_file:
            self.logbox.log("エラー: フォルダと出力ファイルを指定してください")
            return

        if not os.path.isdir(folder_path):
            self.logbox.log(f"エラー: 入力フォルダが存在しません: {folder_path}（出力は変更していません）")
            return

        try:
            result = TagTextMerger().merge(folder_path, output_file, s.deduplicate, s.allow_empty_output)
        except Exception as e:
            self.logbox.log(f"エラー: {output_file} を更新できませんでした（既存の出力は保持しています）。{e}")
            return
        summary = f"{output_file} / ファイル {result['files']} / 追加タグ {result['added']} / 重複スキップ {result['skipped']}"
        if result["written"]:
            self.logbox.log(f"結合完了: {summary}")
        else:
            self.logbox.log(f"更新なし: {summary}（追加するタグがありません。空の出力を作る場合は「TXTが無い場合も空の出力ファイルを作成する」を有効にしてください）")
