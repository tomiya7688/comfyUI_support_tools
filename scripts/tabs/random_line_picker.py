from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.random_line_picker_text import expand_choices, parse_loops, resolve_root_dir
from comfyui_support_tools.shared.contracts.random_line_picker_settings import RandomLinePickerSettings

# {
# 責務: [ RandomLinePickerTab: ランダムに行を選んで出力するタブを管理する ]
# フィールド: [ stop_event: 停止要求のイベント, worker_thread: 実行中のスレッド, preset_store: プリセット保存先, input_file: 入力ファイル, output_file: 出力ファイル, root_dir: ワイルドカードルート ]
# 処理: [ 1: 画面部品を配置する, 2: 入力からランダムに行を選ぶ, 3: 実行を開始・停止する ]
# }
class RandomLinePickerTab(ttk.Frame):
    """random_line_picker.py を統合版に内包したタブ。

    ターミナルには出さず、このタブのログ欄だけに進捗を表示します。
    元スクリプトの初期値は維持しています。
    """
    DEFAULT_INPUT_FILE = str(WILDCARDS_DIR / "1girl_bestquality.txt")
    DEFAULT_OUTPUT_FILE = str(A1111_DIR / "outputs" / "text" / "1girl_bestquality_output4.txt")
    DEFAULT_LOOPS = "100000"
    MAX_DEPTH = 20

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.stop_event = threading.Event()
        self.worker_thread = None
        self.preset_store = PresetStore("random_line_picker")
        self.preset_name = tk.StringVar()

        self.input_file = tk.StringVar(value=self.DEFAULT_INPUT_FILE)
        self.output_file = tk.StringVar(value=self.DEFAULT_OUTPUT_FILE)
        self.loops = tk.StringVar(value=self.DEFAULT_LOOPS)
        self.root_dir = tk.StringVar(value=os.path.dirname(self.DEFAULT_INPUT_FILE))
        self.auto_root_dir = tk.BooleanVar(value=True)
        self.show_each_line = tk.BooleanVar(value=True)

        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 入力・出力・ルートの欄を置く, 2: 周回数などの設定を置く, 3: 操作ボタンとログ欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        top = ttk.LabelFrame(self, text="Random Line Picker", padding=8)
        top.pack(fill="x")

        LabeledPathRow(
            top,
            "input_file",
            self.input_file,
            mode="file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        ).pack(fill="x", pady=3)

        LabeledPathRow(
            top,
            "output_file / dir",
            self.output_file,
            mode="save",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        ).pack(fill="x", pady=3)

        row = ttk.Frame(top)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="loops", width=22).pack(side="left", padx=(0, 6))
        ttk.Entry(row, textvariable=self.loops, width=12).pack(side="left")
        ttk.Checkbutton(row, text="各行をログ表示", variable=self.show_each_line).pack(side="left", padx=(16, 0))

        root_row = ttk.Frame(top)
        root_row.pack(fill="x", pady=3)
        ttk.Label(root_row, text="root_dir", width=22).pack(side="left", padx=(0, 6))
        ttk.Entry(root_row, textvariable=self.root_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(root_row, text="参照", command=self.select_root_dir).pack(side="left", padx=(6, 0))

        ttk.Checkbutton(
            top,
            text="input_file のフォルダを root_dir に自動反映",
            variable=self.auto_root_dir,
        ).pack(anchor="w", pady=(2, 0))

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="生成開始", command=self.start).pack(side="left", padx=4)
        ttk.Button(buttons, text="停止", command=self.stop).pack(side="left", padx=4)
        ttk.Button(buttons, text="ログ消去", command=self.clear_log).pack(side="left", padx=4)
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)

        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self.logbox.log("Random Line Picker タブを起動しました")
        self.logbox.log(f"input_file 初期値: {self.DEFAULT_INPUT_FILE}")
        self.logbox.log(f"output_file 初期値: {self.DEFAULT_OUTPUT_FILE}")
        self.logbox.log(f"loops 初期値: {self.DEFAULT_LOOPS}")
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
    #   責務: [settings: 画面のTk変数をRandomLinePickerSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [RandomLinePickerSettings: 処理へ渡す設定値]
    # }
    def settings(self) -> RandomLinePickerSettings:
        return RandomLinePickerSettings(
            input_file=self.input_file.get(),
            output_file=self.output_file.get(),
            loops=self.loops.get(),
            root_dir=self.root_dir.get(),
            auto_root_dir=self.auto_root_dir.get(),
            show_each_line=self.show_each_line.get(),
        )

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
            s = RandomLinePickerSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.input_file.set(s.input_file)
            self.output_file.set(s.output_file)
            self.loops.set(s.loops)
            self.root_dir.set(s.root_dir)
            self.auto_root_dir.set(s.auto_root_dir)
            self.show_each_line.set(s.show_each_line)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ select_root_dir: ワイルドカードルートのフォルダを選択する ]
    # 処理: [ 1: フォルダ選択ダイアログを開く, 2: 選択されたらルート欄へ設定する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def select_root_dir(self):
        path = filedialog.askdirectory(initialdir=self.root_dir.get().strip() or os.getcwd())
        if path:
            self.root_dir.set(path)

    # {
    # 責務: [ clear_log: ログ欄の内容を消す ]
    # 処理: [ 1: ログ欄の全文を削除する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def clear_log(self):
        self.logbox.delete("1.0", "end")

    # {
    # 責務: [ start: ランダム選択処理を別スレッドで開始する ]
    # 処理: [ 1: 実行中でないか確認する, 2: 停止要求を解除する, 3: ワーカースレッドを起動する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self):
        if self.worker_thread and self.worker_thread.is_alive():
            self.logbox.log("すでに実行中です。停止してから再実行してください。")
            return
        self.stop_event.clear()
        self.worker_thread = threading.Thread(target=self.run_safe, daemon=True)
        self.worker_thread.start()

    # {
    # 責務: [ stop: 実行中の処理へ停止を要求する ]
    # 処理: [ 1: 停止イベントを設定する, 2: 停止要求をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop(self):
        self.stop_event.set()
        self.logbox.log("停止要求を送信しました")

    # {
    # 責務: [ run_safe: 選択処理を実行し、例外をログへ出す ]
    # 処理: [ 1: run を呼ぶ, 2: 例外時はエラー内容をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def run_safe(self):
        try:
            self.run()
        except Exception as e:
            import traceback
            self.logbox.log("❌ Random Line Picker エラー:")
            self.logbox.log("".join(traceback.format_exception_only(type(e), e)).strip())

    # {
    # 責務: [ _resolve_output_path: 出力先が日時付きファイル名を要するか判定し、実際の出力パスを返す ]
    # 処理: [ 1: 前後の空白を除き空でないか確認する, 2: フォルダまたは拡張子なしなら日時付きファイル名を作る, 3: 作成したパスを返す ]
    # 引数: [ output_path: 入力された出力先 ]
    # 戻り値: [ path: 実際の出力ファイルのパス ]
    # 副作用: [ 出力フォルダを作成する場合がある ]
    # エラー: [ ValueError: 出力先が空の場合 ]
    # }
    def _resolve_output_path(self, output_path: str) -> str:
        output_path = output_path.strip()
        if not output_path:
            raise ValueError("output_file が空です")

        # ディレクトリのみ、または拡張子なしなら日時ファイル名を作る
        if os.path.isdir(output_path) or not os.path.splitext(output_path)[1]:
            os.makedirs(output_path, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            return os.path.join(output_path, f"output_{timestamp}.txt")

        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        return output_path

    # {
    # 責務: [ process_file: ワイルドカードファイルから1行を選び、ネストを展開する ]
    # 処理: [ 1: 停止要求を確認する, 2: ネスト深さを確認する, 3: ファイルを読み込む, 4: 候補から1行を選ぶ, 5: ネストした参照を再帰的に展開する ]
    # 引数: [ rel_path: root基準の相対パス, root_dir: ワイルドカードルート, parent: 呼び出し元のパス, depth: ネストの深さ ]
    # 戻り値: [ text: 展開後の文字列 ]
    # エラー: [ RecursionError: ネストが深すぎる場合 ]
    # }
    def process_file(self, rel_path: str, root_dir: str, parent: str | None = None, depth: int = 0) -> str:
        if self.stop_event.is_set():
            return ""
        if depth > self.MAX_DEPTH:
            raise RecursionError(f"ワイルドカードのネストが深すぎます: {rel_path}")

        filepath = os.path.join(root_dir, rel_path)
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
        except FileNotFoundError:
            ref_from = parent if parent else "(top-level)"
            raise FileNotFoundError(f"No such file or directory: '{filepath}' (referenced in '{ref_from}')") from None

        if not lines:
            return ""

        chosen_line = secrets.choice(lines)
        chosen_line = expand_choices(chosen_line)

        # {
        # 責務: [ repl: ワイルドカード参照1件を展開結果の文字列へ置換する ]
        # 処理: [ 1: 参照キーを取り出す, 2: ネストした参照のファイル名を作る, 3: 再帰的に展開して返す ]
        # 引数: [ match: 正規表現の一致結果 ]
        # 戻り値: [ text: 展開後の文字列 ]
        # }
        def repl(match):
            key = match.group(1)
            nested_rel = f"{key}.txt"
            return self.process_file(nested_rel, root_dir, parent=rel_path, depth=depth + 1)

        result = re.sub(r"__(.*?)__", repl, chosen_line)
        return expand_choices(result)

    # {
    # 責務: [ run: 入力ファイルの各行から選択結果を作り、出力ファイルへ書き出す ]
    # 処理: [ 1: 入力と出力の指定を検証する, 2: 出力先を決める, 3: 周回ごとに行を選んで展開する, 4: 結果を書き出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力ファイルを作成する ]
    # }
    def run(self):
        s = self.settings()
        input_file = s.input_file.strip()
        output_file = s.output_file.strip()

        if not input_file:
            self.logbox.log("エラー: input_file が空です")
            return
        if not os.path.isfile(input_file):
            self.logbox.log(f"エラー: input_file が存在しません: {input_file}")
            return

        try:
            loops = parse_loops(s.loops)
        except ValueError:
            self.logbox.log("エラー: loops は正の整数で指定してください")
            return

        root_dir = resolve_root_dir(input_file, s.auto_root_dir, s.root_dir)
        if s.auto_root_dir:
            self.root_dir.set(root_dir)

        output_path = self._resolve_output_path(output_file)
        base_name = os.path.basename(input_file)

        self.logbox.log("処理開始")
        self.logbox.log(f"input_file: {input_file}")
        self.logbox.log(f"root_dir: {root_dir}")
        self.logbox.log(f"output_path: {output_path}")
        self.logbox.log(f"loops: {loops}")

        # 元スクリプトと同じく、開始時に出力ファイルを初期化
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("")

        generated = 0
        with open(output_path, "a", encoding="utf-8") as f_out:
            for i in range(loops):
                if self.stop_event.is_set():
                    self.logbox.log(f"停止しました: {generated}/{loops} 行生成済み")
                    break
                try:
                    result = self.process_file(base_name, root_dir)
                except FileNotFoundError as e:
                    self.logbox.log(f"FileNotFoundError: {e}")
                    break
                except Exception as e:
                    self.logbox.log(f"❌ Iteration {i+1}/{loops} でエラー: {type(e).__name__}: {e}")
                    break

                f_out.write(result + "\n")
                generated += 1
                if s.show_each_line:
                    self.logbox.log(f"Iteration {i+1}/{loops}: {result}")
                elif generated == 1 or generated % 100 == 0:
                    self.logbox.log(f"進捗: {generated}/{loops}")

        self.logbox.log(f"Output saved to: {output_path}")
        self.logbox.log(f"生成行数: {generated}")
