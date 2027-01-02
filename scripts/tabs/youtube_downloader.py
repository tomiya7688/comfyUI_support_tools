from ..context import *
from ..context import _safe_thread
from ..services import LogBox, LabeledPathRow
from ..backend.process_cpu_limiter import ProcessCpuLimiter
from ..widgets.preset_store import PresetStore
from ..subapp_runtime import packaged_executable
from ..backend.youtube_download_command import (
    build_download_command,
    discard_job_url_list,
    prepare_job_url_list,
)
from comfyui_support_tools.shared.contracts.youtube_downloader_settings import (
    INPUT_MODE_DIRECT,
    INPUT_MODE_FILE,
    YouTubeDownloaderSettings,
)
from comfyui_support_tools.shared.youtube_download_input import parse_direct_urls
import tempfile


# {
# 責務: [ YouTubeDownloaderTab: URLリストからの動画ダウンロードタブを管理する ]
# フィールド: [ process: 実行中の子プロセス, preset_store: プリセット保存先, input_mode: 入力方式（file/direct）, url_file: URLリストのパス, direct_text: 直接入力欄, output_dir: 出力先フォルダ, max_height: 最大縦解像度 ]
# 処理: [ 1: 画面部品を配置する, 2: 入力方式に応じてURLリストまたは直接入力からダウンロードを開始する, 3: 実行中の処理を停止する ]
# 補足: [ 直接入力は1ジョブ用の一時URLリストへ書き出して既存の実行ファイルCLIへ渡す ]
# }
class YouTubeDownloaderTab(ttk.Frame):
    """URLリストからYouTube動画をダウンロードするタブ。"""

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.process = None
        self.preset_store = PresetStore("youtube_downloader")
        self.preset_name = tk.StringVar()
        self.input_mode = tk.StringVar(value=INPUT_MODE_FILE)
        self.url_file = tk.StringVar(value=str(USER_INPUT_DIR / "youtube_downloader" / "url_list.txt"))
        self.output_dir = tk.StringVar(value=r"J:\videos\ぷりんちゃん")
        self.max_height = tk.StringVar(value="")
        self.cpu_cores = tk.StringVar()
        self.remove_downloaded = tk.BooleanVar(value=False)
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 注意文を置く, 2: 入力方式の切替を置く, 3: URLリストと直接入力の欄を置く, 4: 出力先と最大解像度の欄を置く, 5: 操作ボタンを置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        ttk.Label(self, text="URL以外の行（コメント・空行を含む）は自動的に無視します。").pack(anchor="w", pady=(0, 6))
        mode_row = ttk.Frame(self); mode_row.pack(fill="x", pady=(0, 4))
        ttk.Label(mode_row, text="入力方式", width=16).pack(side="left")
        ttk.Radiobutton(mode_row, text="URLリストファイル", value=INPUT_MODE_FILE, variable=self.input_mode, command=self._sync_mode).pack(side="left", padx=4)
        ttk.Radiobutton(mode_row, text="URLを直接入力", value=INPUT_MODE_DIRECT, variable=self.input_mode, command=self._sync_mode).pack(side="left", padx=4)
        self.input_frame = ttk.Frame(self); self.input_frame.pack(fill="x")
        self.url_row = LabeledPathRow(self.input_frame, "URLリスト", self.url_file, mode="file", filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        self.direct_frame = ttk.Frame(self.input_frame)
        ttk.Label(self.direct_frame, text="URL（1行に1件。空行と#始まりのコメント行は無視。入力内容は保存しません）").pack(anchor="w")
        self.direct_text = tk.Text(self.direct_frame, height=5, wrap="none")
        self.direct_text.pack(fill="x")
        LabeledPathRow(self, "出力先", self.output_dir, mode="dir").pack(fill="x", pady=3)
        row = ttk.Frame(self); row.pack(fill="x", pady=3)
        ttk.Label(row, text="最大縦解像度", width=16).pack(side="left")
        ttk.Entry(row, textvariable=self.max_height, width=12).pack(side="left")
        ttk.Label(row, text="（空欄 = 制限なし）").pack(side="left", padx=6)
        cpu_row = ttk.Frame(self); cpu_row.pack(fill="x", pady=3)
        ttk.Label(cpu_row, text="使用CPU論理数", width=16).pack(side="left")
        ttk.Entry(cpu_row, textvariable=self.cpu_cores, width=12).pack(side="left")
        ttk.Label(cpu_row, text="（空欄 = 制限なし）").pack(side="left", padx=6)
        self.remove_check = ttk.Checkbutton(self, text="ダウンロード後、URLリストから処理済みURLを削除（URL以外の行も削除。直接入力では使いません）", variable=self.remove_downloaded)
        self.remove_check.pack(anchor="w", pady=4)
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="ダウンロード開始", command=self.start).pack(side="left", padx=4)
        ttk.Button(buttons, text="停止", command=self.stop).pack(side="left", padx=4)
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16,4)); self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left"); ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4); ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self); self.logbox.pack(fill="both", expand=True)
        self._refresh_preset_choices()
        self._sync_mode()

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())

    # {
    # 責務: [ _sync_mode: 入力方式に合わせて入力欄と処理済みURL削除の可否を切り替える ]
    # 処理: [ 1: 直接入力かどうかを判定する, 2: URLリスト欄と直接入力欄の表示を切り替える, 3: 直接入力では処理済みURL削除を無効にする ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 補足: [ 直接入力では元ファイルが無いため、処理済みURL削除は使わない ]
    # }
    def _sync_mode(self):
        direct = self.input_mode.get() == INPUT_MODE_DIRECT
        self.url_row.pack_forget()
        self.direct_frame.pack_forget()
        if direct:
            self.direct_frame.pack(fill="x", pady=3)
            self.remove_check.configure(state="disabled")
        else:
            self.url_row.pack(fill="x", pady=3)
            self.remove_check.configure(state="normal")

    # {
    #   責務: [settings: 画面のTk変数をYouTubeDownloaderSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、入力方式と直接入力の本文を含む設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [YouTubeDownloaderSettings: 処理へ渡す設定値]
    #   補足: [直接入力の本文は保存対象ではないが、実行時は設定値として渡す]
    # }
    def settings(self):
        return YouTubeDownloaderSettings(input_mode=self.input_mode.get(), url_file=self.url_file.get(), direct_urls=self.direct_text.get("1.0", "end"), output_dir=self.output_dir.get(), max_height=self.max_height.get(), cpu_cores=self.cpu_cores.get(), remove_downloaded=self.remove_downloaded.get())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する ]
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
            s = YouTubeDownloaderSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.url_file.set(s.url_file); self.output_dir.set(s.output_dir); self.max_height.set(s.max_height); self.cpu_cores.set(s.cpu_cores); self.remove_downloaded.set(s.remove_downloaded); self.input_mode.set(s.input_mode); self._sync_mode(); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ start: 入力方式に応じてURLを検証し、ダウンロードを別プロセスで開始する ]
    # 処理: [ 1: 実行中でないか確認する, 2: 直接入力ならURLを検証して一時URLリストへ書き出す, 3: ファイル方式ならURLリストの存在を確認する, 4: コマンドを組み立てる, 5: ワーカースレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ ダウンロードした動画を出力先へ保存する, 直接入力では一時URLリストを作成して終了時に削除する ]
    # エラー: [ 不正URLや空入力は実行前にログへ理由を出して中断する ]
    # }
    def start(self):
        if self.process and self.process.poll() is None:
            self.logbox.log("実行中です。停止してから再開してください。"); return
        s = self.settings()
        out_path = Path(s.output_dir).expanduser()
        job_url_list = None
        remove_downloaded = s.remove_downloaded
        if s.input_mode == INPUT_MODE_DIRECT:
            parsed = parse_direct_urls(s.direct_urls)
            for message in parsed.errors:
                self.logbox.log(f"URLエラー: {message}")
            if parsed.errors:
                return
            if not parsed.urls:
                self.logbox.log("URLを入力してください（1行に1件）。"); return
            try:
                job_url_list = prepare_job_url_list(parsed.urls, Path(tempfile.gettempdir()))
            except OSError as error:
                self.logbox.log(f"一時URLリストを作成できません: {error}"); return
            url_path = job_url_list
            remove_downloaded = False
            self.logbox.log(f"直接入力を一時URLリストへ書き出しました: {len(parsed.urls)}件")
        else:
            url_path = Path(s.url_file).expanduser()
            if not url_path.is_file():
                self.logbox.log(f"URLリストが見つかりません: {url_path}"); return
        cpu_cores = s.cpu_cores.strip()
        try:
            cpu_count = ProcessCpuLimiter.core_count(cpu_cores)
        except ValueError:
            self.logbox.log(f"使用CPU論理数には数値を指定してください: {cpu_cores}"); return
        executable = packaged_executable("YouTubeDownloader")
        if not executable.is_file():
            self.logbox.log(f"YouTube Downloader が未導入です: {executable}"); return
        command = build_download_command(executable, url_path, out_path, s.max_height, remove_downloaded)
        self.logbox.log("CPU制限: なし" if cpu_count is None else f"CPU制限: 論理CPU 0-{cpu_count - 1}")
        # {
        # 責務: [ worker: ダウンロード子プロセスを実行し、出力をログへ流し、一時URLリストを後始末する ]
        # 処理: [ 1: 子プロセスを起動する, 2: CPU使用数を適用する, 3: 出力を1行ずつログへ出す, 4: 終了コードをログへ出す, 5: 一時URLリストを削除する ]
        # 引数: [  ]
        # 戻り値: [  ]
        # エラー: [ Exception: 起動やログ出力に失敗した場合、エラー内容をログへ出す ]
        # }
        def worker():
            try:
                self.process = subprocess.Popen(command, cwd=str(executable.parent), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
                self.logbox.log(ProcessCpuLimiter.apply(self.process.pid, cpu_cores))
                for line in self.process.stdout or []: self.logbox.log(line.rstrip())
                code = self.process.wait(); self.logbox.log(f"終了しました (code={code})")
            except Exception as exc: self.logbox.log(f"起動エラー: {exc}")
            finally:
                if job_url_list is not None:
                    discard_job_url_list(job_url_list)
        _safe_thread(self.logbox, worker)

    # {
    # 責務: [ stop: 実行中のダウンロードを停止要求する ]
    # 処理: [ 1: 実行中の子プロセスを確認する, 2: 終了を要求する, 3: 停止要求をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate(); self.logbox.log("停止要求を送信しました")
