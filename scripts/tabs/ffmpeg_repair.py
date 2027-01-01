from ..context import *
from ..context import _safe_thread
from ..services import *
from ..backend.process_cpu_limiter import ProcessCpuLimiter
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.ffmpeg_repair_settings import FfmpegRepairSettings
from ..backend.ffmpeg_repair_commands import build_remux_command, build_genpts_command, build_reencode_command

# {
# 責務: [ FfmpegRepairTab: ffmpegによる動画修復タブを管理する ]
# フィールド: [ input_file: 入力動画, output_file: 出力動画, mode: 修復モード, cpu_cores: 使用CPU論理数, preset_store: プリセット保存先, logbox: 結果表示欄 ]
# 処理: [ 1: 画面部品を配置する, 2: ffmpegで動画を修復する, 3: 使用CPU数を制限する ]
# }
class FfmpegRepairTab(ttk.Frame):
    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master,padding=10)
        self.input_file=tk.StringVar(value=USER_PATHS["ffmpeg_input_file"]); self.output_file=tk.StringVar(value=USER_PATHS["ffmpeg_output_file"]); self.mode=tk.StringVar(value="auto"); self.cpu_cores=tk.StringVar()
        self.preset_store = PresetStore("ffmpeg_repair"); self.preset_name = tk.StringVar()
        LabeledPathRow(self,"input_file",self.input_file,mode="file").pack(fill="x",pady=4); LabeledPathRow(self,"output_file",self.output_file,mode="save").pack(fill="x",pady=4)
        r=ttk.Frame(self); r.pack(fill="x",pady=4); ttk.Label(r,text="mode",width=22).pack(side="left"); ttk.Combobox(r,textvariable=self.mode,values=["auto","remux","genpts","reencode"],state="readonly",width=12).pack(side="left")
        cpu_row=ttk.Frame(self); cpu_row.pack(fill="x",pady=4); ttk.Label(cpu_row,text="使用CPU論理数",width=22).pack(side="left"); ttk.Entry(cpu_row,textvariable=self.cpu_cores,width=12).pack(side="left"); ttk.Label(cpu_row,text="空欄なら制限なし").pack(side="left",padx=6)
        buttons = ttk.Frame(self); buttons.pack(fill="x",pady=8)
        ttk.Button(buttons,text="修復実行",command=lambda:_safe_thread(self.logbox,self.run)).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox=LogBox(self); self.logbox.pack(fill="both",expand=True); self._refresh_preset_choices()
    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())
    # {
    #   責務: [settings: 画面のTk変数をFfmpegRepairSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [FfmpegRepairSettings: 処理へ渡す設定値]
    # }
    def settings(self): return FfmpegRepairSettings(input_file=self.input_file.get(),output_file=self.output_file.get(),mode=self.mode.get(),cpu_cores=self.cpu_cores.get())
    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する, 4: 結果をログへ出す ]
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
            s = FfmpegRepairSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()); self.input_file.set(s.input_file); self.output_file.set(s.output_file); self.mode.set(s.mode); self.cpu_cores.set(s.cpu_cores); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")
    # {
    # 責務: [ _cmd: ffmpegコマンドを実行し、出力をログへ流す ]
    # 処理: [ 1: 実行コマンドをログへ出す, 2: 子プロセスを起動する, 3: CPU使用数を適用する, 4: 出力を1行ずつログへ出す, 5: 終了コードを判定する ]
    # 引数: [ cmd: 実行するコマンド列, cpu_cores: 使用CPU数 ]
    # 戻り値: [ ok: 終了コードが0ならtrue ]
    # }
    def _cmd(self,cmd,cpu_cores):
        self.logbox.log("実行: "+" ".join(cmd))
        process=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="ignore")
        ProcessCpuLimiter.apply(process.pid,cpu_cores)
        for line in process.stdout or ():
            line=line.rstrip()
            if line: self.logbox.log(line)
        return process.wait()==0
    # {
    # 責務: [ run: 入力動画を検証してffmpegで修復する ]
    # 処理: [ 1: ffmpegの存在を確認する, 2: 入出力と使用CPU数を検証する, 3: 出力先フォルダを作る, 4: 修復コマンドを実行する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力動画ファイルを作成する ]
    # }
    def run(self):
        if shutil.which("ffmpeg") is None: self.logbox.log("ffmpeg が PATH にありません"); return
        s=self.settings(); inp=s.input_file.strip(); out=s.output_file.strip(); mode=s.mode
        cpu_cores=s.cpu_cores.strip()
        try: cpu_count=ProcessCpuLimiter.core_count(cpu_cores)
        except ValueError: self.logbox.log(f"使用CPU論理数には数値を指定してください: {cpu_cores}"); return
        if not os.path.isfile(inp): self.logbox.log(f"入力ファイルが存在しません: {inp}"); return
        if os.path.dirname(out): os.makedirs(os.path.dirname(out),exist_ok=True)
        self.logbox.log("CPU制限: なし" if cpu_count is None else f"CPU制限: 論理CPU 0-{cpu_count - 1}")
        remux=lambda o:self._cmd(build_remux_command(inp,o),cpu_cores)
        genpts=lambda o:self._cmd(build_genpts_command(inp,o),cpu_cores)
        reenc=lambda o:self._cmd(build_reencode_command(inp,o),cpu_cores)
        ok=False
        if mode=="remux": ok=remux(out)
        elif mode=="genpts": ok=genpts(out)
        elif mode=="reencode": ok=reenc(out)
        else:
            import tempfile
            fd,tmp=tempfile.mkstemp(suffix=os.path.splitext(out)[1] or ".mp4"); os.close(fd)
            if remux(tmp): os.replace(tmp,out); ok=True
            else:
                try: os.remove(tmp)
                except Exception: pass
                fd,tmp=tempfile.mkstemp(suffix=os.path.splitext(out)[1] or ".mp4"); os.close(fd)
                if genpts(tmp): os.replace(tmp,out); ok=True
                else:
                    try: os.remove(tmp)
                    except Exception: pass
                    ok=reenc(out)
        self.logbox.log(("修復成功: " if ok else "修復失敗: ")+out)
