from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.flat_file_copy_executor import execute_plan, write_manifest
from comfyui_support_tools.shared.contracts.flat_file_copy_settings import FlatFileCopySettings
from comfyui_support_tools.shared.flat_file_copy_plan import build_plan, validate_directories

# {
# 責務: [ FlatFileCopyTab: フラットファイルのコピー・移動タブを管理する ]
# フィールド: [ operation: 操作種別（copy/move）, dry_run: プレビューのみ実行するか, preset_store: プリセット保存先, preset_name: 選択中プリセット名, input_dir: 入力フォルダ, output_dir: 出力フォルダ ]
# 処理: [ 1: 画面部品を配置する, 2: プリセットを保存・読込する, 3: 実行前に転送予定を確定してコピーまたは移動する ]
# 補足: [ 出力先が入力の同一・入れ子になる指定は拒否し、プレビューではファイルを変更しない ]
# }
class FlatFileCopyTab(ttk.Frame):
    DEFAULT_OPERATION = "copy"
    DEFAULT_INPUT_DIR = USER_PATHS["flat_copy_input_dir"]
    DEFAULT_OUTPUT_DIR = USER_PATHS["flat_copy_output_dir"]

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数と実行中フラグを作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.operation = tk.StringVar(value=self.DEFAULT_OPERATION)
        self.dry_run = tk.BooleanVar(value=False)
        self._running = threading.Lock()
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
        ttk.Checkbutton(self, text="プレビューのみ（対象件数と衝突だけ確認し、ファイルは変更しない）", variable=self.dry_run).pack(anchor="w", pady=2)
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
    # 責務: [ run_thread: コピー・移動処理を別スレッドで開始し、同時実行を防ぐ ]
    # 処理: [ 1: 実行中なら開始せずログへ出す, 2: 実行枠を取ってワーカーを起動する, 3: 終了時に実行枠を解放する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 補足: [ 実行中の二重実行を防ぐため、ロックが取れないときは何もしない ]
    # }
    def run_thread(self):
        if not self._running.acquire(blocking=False):
            self.logbox.log("実行中です。完了してから再実行してください。")
            return
        # {
        # 責務: [ worker: 実行枠を保持したままrunを呼び、終了時に解放する ]
        # 処理: [ 1: runを呼ぶ, 2: 例外が出ても実行枠を解放する ]
        # 引数: [  ]
        # 戻り値: [  ]
        # }
        def worker():
            try:
                self.run()
            finally:
                self._running.release()
        threading.Thread(target=worker, daemon=True).start()

    # {
    # 責務: [ run: 入力フォルダのファイルを実行前に確定した予定どおりコピーまたは移動する ]
    # 処理: [ 1: 設定を検証する, 2: 転送予定を作る, 3: 対象件数と衝突をログへ出す, 4: プレビューならここで終える, 5: 実行して結果と失敗一覧をログへ出し、manifestを記録する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 実行時はファイルをコピーまたは移動し、出力フォルダへmanifestを書き込む ]
    # エラー: [ 設定の誤りはログへ出して中断し、個別の転送失敗は一覧で報告する ]
    # }
    def run(self):
        s = self.settings()
        errors = validate_directories(s.input_dir, s.output_dir, s.operation)
        if errors:
            for message in errors:
                self.logbox.log(f"エラー: {message}")
            return
        input_path = Path(s.input_dir.strip()).expanduser()
        output_path = Path(s.output_dir.strip()).expanduser()
        plan = build_plan(input_path, output_path, s.operation)
        dry_run = self.dry_run.get()
        verb = "コピー" if s.operation == "copy" else "移動"
        self.logbox.log(f"{'予定' if dry_run else '実行'}（{verb}）: {input_path} -> {output_path}")
        self.logbox.log(
            f"対象 {len(plan.planned)}件 / 名前衝突で改名 {plan.renamed}件 / 対象外 {len(plan.skipped)}件"
        )
        result = execute_plan(plan, s.operation, dry_run=dry_run)
        if dry_run:
            self.logbox.log("プレビューのみ実行しました（ファイルは変更していません）")
            return
        self.logbox.log(
            f"完了: {result['copied'] + result['moved']}件を{verb}しました / 対象外 {result['skipped']}件 / 失敗 {len(result['failures'])}件"
        )
        for failure in result["failures"][:5]:
            self.logbox.log(f"失敗: {failure['source']} -> {failure['target']}: {failure['error']}")
        try:
            manifest = write_manifest(result, output_path)
            self.logbox.log(f"結果を記録しました: {manifest}")
        except OSError as error:
            self.logbox.log(f"警告: manifestを書き込めませんでした: {error}")
