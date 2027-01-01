from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.flat_file_copy_settings import FlatFileCopySettings

# {
# 責務: [ FlatFileCopyTab: フラットファイルのコピー・移動タブを管理する ]
# フィールド: [ operation: 操作種別（copy/move）, preset_store: プリセット保存先, preset_name: 選択中プリセット名, input_dir: 入力フォルダ, output_dir: 出力フォルダ ]
# 処理: [ 1: 画面部品を配置する, 2: プリセットを保存・読込する, 3: ファイルをコピーまたは移動する ]
# }
class FlatFileCopyTab(ttk.Frame):
    DEFAULT_OPERATION = "move"
    DEFAULT_INPUT_DIR = USER_PATHS["flat_copy_input_dir"]
    DEFAULT_OUTPUT_DIR = USER_PATHS["flat_copy_output_dir"]

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.operation = tk.StringVar(value=self.DEFAULT_OPERATION)
        self.preset_store = PresetStore("flat_file_copy")
        self.preset_name = tk.StringVar()
        self.input_dir = tk.StringVar(value=self.DEFAULT_INPUT_DIR)
        self.output_dir = tk.StringVar(value=self.DEFAULT_OUTPUT_DIR)
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 操作種別の選択肢を置く, 2: 入出力フォルダ欄を置く, 3: 実行ボタンとプリセット欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="操作", width=22).pack(side="left")
        ttk.Radiobutton(row, text="コピー", variable=self.operation, value="copy").pack(side="left")
        ttk.Radiobutton(row, text="移動", variable=self.operation, value="move").pack(side="left", padx=(10, 0))

        LabeledPathRow(self, "input_dir", self.input_dir, mode="dir").pack(fill="x", pady=4)
        LabeledPathRow(self, "output_dir", self.output_dir, mode="dir").pack(fill="x", pady=4)
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="実行", command=self.run_thread).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16,4)); self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left"); ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4); ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self._refresh_preset_choices()

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())

    # {
    #   責務: [settings: 画面のTk変数をFlatFileCopySettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [FlatFileCopySettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return FlatFileCopySettings(operation=self.operation.get(), input_dir=self.input_dir.get(), output_dir=self.output_dir.get())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset()); self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error: self.logbox.log(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            s = FlatFileCopySettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()); self.operation.set(s.operation); self.input_dir.set(s.input_dir); self.output_dir.set(s.output_dir); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ run_thread: コピー・移動処理を別スレッドで開始する ]
    # 処理: [ 1: 処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def run_thread(self):
        threading.Thread(target=self.run, daemon=True).start()

    # {
    # 責務: [ run: 入力フォルダのファイルを出力先へコピーまたは移動する ]
    # 処理: [ 1: 操作種別を検証する, 2: 入出力フォルダを確認する, 3: ファイルを順に処理する, 4: 件数をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ ファイルをコピーまたは移動し、移動元を削除する場合がある ]
    # }
    def run(self):
        s = self.settings()
        operation = s.operation.strip()
        input_dir = s.input_dir.strip()
        output_dir = s.output_dir.strip()
        if operation not in ("copy", "move"):
            self.logbox.log("エラー: 操作は copy または move を指定してください")
            return
        if not os.path.isdir(input_dir):
            self.logbox.log(f"エラー: input_dir が存在しません: {input_dir}")
            return
        os.makedirs(output_dir, exist_ok=True)

        self.logbox.log(f"開始: {operation} / {input_dir} -> {output_dir}")
        used_names = set(os.listdir(output_dir))
        name_counters: dict[str, int] = {}
        processed = 0
        skipped = 0

        for root, _dirs, files in os.walk(input_dir):
            for file in files:
                src_path = os.path.join(root, file)
                dst_name = file
                dst_path = os.path.join(output_dir, dst_name)

                if os.path.exists(dst_path):
                    try:
                        same_file = os.path.samefile(src_path, dst_path)
                    except FileNotFoundError:
                        same_file = False

                    if same_file:
                        if operation == "move":
                            skipped += 1
                            continue
                        dst_name = None
                    else:
                        base, ext = os.path.splitext(file)
                        i = name_counters.get(file, 1)
                        while True:
                            candidate_name = f"{base}_{i}{ext}"
                            candidate_path = os.path.join(output_dir, candidate_name)
                            if candidate_name not in used_names and not os.path.exists(candidate_path):
                                dst_name = candidate_name
                                dst_path = candidate_path
                                name_counters[file] = i + 1
                                break
                            i += 1

                if dst_name is None:
                    skipped += 1
                    continue

                try:
                    used_names.add(dst_name)
                    if operation == "copy":
                        shutil.copy2(src_path, dst_path)
                    else:
                        shutil.move(src_path, dst_path)
                    processed += 1
                except Exception as e:
                    self.logbox.log(f"エラー: {src_path} -> {dst_path}: {e}")

        verb = "コピー" if operation == "copy" else "移動"
        self.logbox.log(f"完了: {processed}件を{verb}しました / スキップ {skipped}件")
