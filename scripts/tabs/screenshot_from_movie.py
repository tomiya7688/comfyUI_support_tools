from ..context import *
from ..context import _safe_thread
from ..services import *
from ..backend.process_cpu_limiter import ProcessCpuLimiter
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.screenshot_from_movie_settings import ScreenshotFromMovieSettings
from ..backend.screenshot_frame_times import pick_frame_times

# {
# 責務: [ ScreenshotFromMovieTab: 動画からスクリーンショットを抽出するタブを管理する ]
# フィールド: [ input_dir: 入力動画フォルダ, output_dir: 出力フォルダ, frames: 抽出フレーム数, image_format: 画像形式, max_workers: 並列数, cpu_cores: 使用CPU論理数, preset_store: プリセット保存先 ]
# 処理: [ 1: 画面部品を配置する, 2: 動画の長さを取得する, 3: フレームを並列に抽出する ]
# }
class ScreenshotFromMovieTab(ttk.Frame):
    DEFAULT_INPUT_DIR = USER_PATHS["screenshot_input_dir"]
    DEFAULT_OUTPUT_DIR = USER_PATHS["screenshot_output_dir"]
    VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v")
    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.input_dir = tk.StringVar(value=self.DEFAULT_INPUT_DIR)
        self.output_dir = tk.StringVar(value=self.DEFAULT_OUTPUT_DIR)
        self.frames = tk.StringVar(value="100")
        self.image_format = tk.StringVar(value="jpg")
        self.max_workers = tk.StringVar(value=str(max(1, (os.cpu_count() or 4)//2)))
        self.cpu_cores = tk.StringVar(value=str(max(1, (os.cpu_count() or 4)//2)))
        self.low_priority = tk.BooleanVar(value=True)
        self.preset_store = PresetStore("screenshot_from_movie")
        self.preset_name = tk.StringVar()
        LabeledPathRow(self, "INPUT_DIR", self.input_dir, mode="dir").pack(fill="x", pady=4)
        LabeledPathRow(self, "OUTPUT_DIR", self.output_dir, mode="dir").pack(fill="x", pady=4)
        row=ttk.Frame(self); row.pack(fill="x", pady=4)
        for label,var in [("FRAMES_PER_VIDEO",self.frames),("IMAGE_FORMAT",self.image_format),("MAX_WORKERS",self.max_workers)]:
            ttk.Label(row,text=label).pack(side="left"); ttk.Entry(row,textvariable=var,width=8).pack(side="left",padx=(4,12))
        row2=ttk.Frame(self); row2.pack(fill="x", pady=4)
        ttk.Label(row2, text="使用CPU論理数").pack(side="left")
        ttk.Entry(row2, textvariable=self.cpu_cores, width=8).pack(side="left", padx=(4,12))
        ttk.Label(row2, text="空欄なら制限なし").pack(side="left")
        ttk.Checkbutton(self, text="ffmpeg低優先度", variable=self.low_priority).pack(anchor="w")
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Start", command=lambda:_safe_thread(self.logbox,self.run)).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox=LogBox(self); self.logbox.pack(fill="both", expand=True); self._refresh_preset_choices()
    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())
    # {
    #   責務: [settings: 画面のTk変数をScreenshotFromMovieSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [ScreenshotFromMovieSettings: 処理へ渡す設定値]
    # }
    def settings(self): return ScreenshotFromMovieSettings(input_dir=self.input_dir.get(),output_dir=self.output_dir.get(),frames=self.frames.get(),image_format=self.image_format.get(),max_workers=self.max_workers.get(),cpu_cores=self.cpu_cores.get(),low_priority=self.low_priority.get())
    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            values = self.settings().to_preset()
            path = self.preset_store.save(self.preset_name.get(), values); self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error: self.logbox.log(f"プリセット保存エラー: {error}")
    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            s = ScreenshotFromMovieSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()); self.input_dir.set(s.input_dir); self.output_dir.set(s.output_dir); self.frames.set(s.frames); self.image_format.set(s.image_format); self.max_workers.set(s.max_workers); self.cpu_cores.set(s.cpu_cores); self.low_priority.set(s.low_priority); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")
    # {
    # 責務: [ _duration: ffprobeで動画の長さ（秒）を取得する ]
    # 処理: [ 1: ffprobeを実行する, 2: JSON出力から長さを取り出す ]
    # 引数: [ path: 動画のパス ]
    # 戻り値: [ duration: 動画の長さ（秒） ]
    # }
    def _duration(self, path):
        import json
        p=subprocess.run(["ffprobe","-v","error","-print_format","json","-show_format",path],capture_output=True,text=True,encoding="utf-8",errors="ignore",check=True)
        return float(json.loads(p.stdout)["format"]["duration"])
    # {
    # 責務: [ _low_kwargs: 低優先度指定に応じてsubprocessの追加引数を返す ]
    # 処理: [ 1: 低優先度が不要なら空を返す, 2: Windowsなら優先度フラグを返す, 3: それ以外はnice値を指定する ]
    # 引数: [ low_priority: 低優先度で実行するか ]
    # 戻り値: [ kwargs: subprocessへ渡す追加引数 ]
    # }
    def _low_kwargs(self, low_priority):
        if not low_priority: return {}
        if os.name=="nt": return {"creationflags":0x00000040}
        return {"preexec_fn":lambda: os.nice(19)}

    # {
    # 責務: [ _extract: 指定時刻の1フレームを画像として抽出する ]
    # 処理: [ 1: 出力フォルダを作る, 2: ffmpegコマンドを組み立てる, 3: 子プロセスを起動する, 4: CPU使用数を適用する, 5: 終了を待つ ]
    # 引数: [ video: 動画のパス, ts: 抽出時刻（秒）, out: 出力画像のパス, cpu_cores: 使用CPU数, low_priority: 低優先度で実行するか ]
    # 戻り値: [  ]
    # 副作用: [ 出力フォルダと画像ファイルを作成する ]
    # }
    def _extract(self, video, ts, out, cpu_cores, low_priority):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        cmd=["ffmpeg","-y","-ss",f"{ts:.6f}","-i",video,"-frames:v","1","-q:v","2",out]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **self._low_kwargs(low_priority))
        ProcessCpuLimiter.apply(proc.pid, cpu_cores)
        proc.wait()
    # {
    # 責務: [ run: 動画の指定フレームを並列に抽出して保存する ]
    # 処理: [ 1: 設定を読み込んで検証する, 2: 各動画の長さを取得する, 3: 抽出時刻を決める, 4: 並列に抽出を実行する, 5: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力フォルダに画像ファイルを作成する ]
    # }
    def run(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        s=self.settings()
        inp=s.input_dir.strip(); outroot=s.output_dir.strip()
        frames=int(s.frames); fmt=s.image_format.strip().lower()
        workers=max(1,int(s.max_workers))
        cpu_cores = s.cpu_cores.strip()
        try:
            cpu_count = ProcessCpuLimiter.core_count(cpu_cores)
        except ValueError:
            self.logbox.log(f"使用CPU論理数には数値を指定してください: {cpu_cores}"); return
        if fmt=="jpeg": fmt="jpg"
        if fmt not in ("jpg","png"): self.logbox.log("IMAGE_FORMAT は jpg/png/jpeg"); return
        if not os.path.isdir(inp): self.logbox.log(f"入力フォルダがありません: {inp}"); return
        self.logbox.log("CPU制限: なし" if cpu_count is None else f"CPU制限: 論理CPU 0-{cpu_count - 1}")
        os.makedirs(outroot, exist_ok=True)
        videos=[f for f in os.listdir(inp) if f.lower().endswith(self.VIDEO_EXTS)]
        self.logbox.log(f"動画数: {len(videos)}")
        for f in videos:
            try:
                video=os.path.join(inp,f); dur=self._duration(video)
                name=Path(video).stem[:180]; outdir=os.path.join(outroot,name); os.makedirs(outdir, exist_ok=True)
                times=pick_frame_times(dur,frames)
                self.logbox.log(f"Processing: {video}")
                with ThreadPoolExecutor(max_workers=workers) as ex:
                    futs=[ex.submit(self._extract, video, ts, os.path.join(outdir, f"frame_{i:03d}.{fmt}"), cpu_cores, s.low_priority) for i,ts in enumerate(times)]
                    for fu in as_completed(futs): fu.result()
                self.logbox.log(f"完了: {f}")
            except Exception as e:
                self.logbox.log(f"❌ {f}: {e}")
        self.logbox.log("全処理完了")
