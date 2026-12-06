import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..backend.outfit_video_job import OutfitVideoJob, build_default_tag_image, run_outfit_video_job
from ..context import _safe_thread
from ..widgets.labeled_path_row import LabeledPathRow
from ..widgets.log_box import LogBox

DEFAULT_FASHIONCLIP = "patrickjohncyh/fashion-clip"


# {
#   責務: [OutfitWildcardTab: 動画から服装ワイルドカードを作る画面（動画・出力・モデルの場所・抽出の既定値）を提供する]
#   フィールド: [videos_text: 動画のパスを1行1件で入力する欄, output: 出力ファイル, workdir: フレームの作業フォルダ, wd_dir: WDのフォルダ, segformer_dir: SegFormerのフォルダ, fashionclip: FashionCLIPの名前またはフォルダ, fps・maximum・threshold: 抽出と判定の数値, logbox: 進みを表示する欄]
#   副作用: [実行ボタンで別スレッドからモデルを読み、ffmpegを実行して出力ファイルを書く]
# }
class OutfitWildcardTab(ttk.Frame):
    # {
    #   責務: [__init__: 画面の変数を既定値で作り、部品を並べる]
    #   処理: [1: 親の枠を初期化する, 2: 入力の変数を既定値で作る, 3: 画面の部品を作る]
    #   引数: [master: 親のウィジェット]
    #   戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.output = tk.StringVar(value=str(Path.home() / "outfit_wildcard.txt"))
        self.workdir = tk.StringVar(value=str(Path.home() / "outfit_wildcard_frames"))
        self.wd_dir = tk.StringVar()
        self.segformer_dir = tk.StringVar()
        self.fashionclip = tk.StringVar(value=DEFAULT_FASHIONCLIP)
        self.fps = tk.StringVar(value="1.0")
        self.maximum = tk.StringVar(value="60")
        self.threshold = tk.StringVar(value="0.3")
        self._running = threading.Lock()
        self._build()

    # {
    #   責務: [_build: 入力欄・実行ボタン・ログ欄を並べる]
    #   処理: [動画の欄、パスの欄、数値の欄、実行ボタン、ログ欄の順に配置する]
    #   引数: [self: タブ]
    #   戻り値: []
    # }
    def _build(self):
        ttk.Label(self, text="動画（1行に1件）").pack(anchor="w")
        self.videos_text = tk.Text(self, height=4)
        self.videos_text.pack(fill="x", pady=4)
        LabeledPathRow(
            self,
            "出力ファイル",
            self.output,
            mode="save",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        ).pack(fill="x", pady=4)
        LabeledPathRow(self, "フレームの作業フォルダ", self.workdir, mode="dir").pack(
            fill="x", pady=4
        )
        LabeledPathRow(self, "WDのフォルダ", self.wd_dir, mode="dir").pack(fill="x", pady=4)
        LabeledPathRow(self, "SegFormerのフォルダ", self.segformer_dir, mode="dir").pack(
            fill="x", pady=4
        )
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="FashionCLIP（名前またはフォルダ）").pack(side="left")
        ttk.Entry(row, textvariable=self.fashionclip, width=40).pack(side="left", padx=6)
        numbers = ttk.Frame(self)
        numbers.pack(fill="x", pady=4)
        for label, variable in (
            ("1秒あたり", self.fps),
            ("上限枚数", self.maximum),
            ("閾値", self.threshold),
        ):
            ttk.Label(numbers, text=label).pack(side="left")
            ttk.Entry(numbers, textvariable=variable, width=8).pack(side="left", padx=(4, 16))
        ttk.Button(self, text="服装ワイルドカードを作成", command=self.run_thread).pack(
            anchor="w", pady=8
        )
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)

    # {
    #   責務: [job: 画面の値から、実行する設定を作る]
    #   処理: [1: 動画の行を空でないものだけ取り出す, 2: 数値欄を数値にする, 3: 設定にまとめる]
    #   引数: [self: タブ]
    #   戻り値: [OutfitVideoJob: 実行する設定]
    #   エラー: [ValueError: 数値欄が数値でない場合]
    # }
    def job(self):
        videos = tuple(
            line.strip() for line in self.videos_text.get("1.0", "end").splitlines() if line.strip()
        )
        return OutfitVideoJob(
            videos=videos,
            output=Path(self.output.get().strip()),
            workdir=Path(self.workdir.get().strip()),
            wd_dir=Path(self.wd_dir.get().strip()),
            segformer_dir=Path(self.segformer_dir.get().strip()),
            fashionclip_dir=self.fashionclip.get().strip(),
            fps=float(self.fps.get()),
            maximum=int(self.maximum.get()),
            threshold=float(self.threshold.get()),
        )

    # {
    #   責務: [run_thread: 実行を別スレッドで始める。実行中の再実行は受け付けない]
    #   処理: [1: 実行中のロックを取れなければ案内を出して終わる, 2: エラーをログに出す安全な起動関数で run を呼ぶ]
    #   引数: [self: タブ]
    #   戻り値: []
    # }
    def run_thread(self):
        if not self._running.acquire(blocking=False):
            self.logbox.log("実行中です。終わってから押してください")
            return
        _safe_thread(self.logbox, self._run_locked)

    # {
    #   責務: [_run_locked: 実行ロックを保ったまま run を呼び、終わったら必ず解放する]
    #   処理: [1: run を呼ぶ, 2: 成功・失敗にかかわらずロックを解放する]
    #   引数: [self: タブ]
    #   戻り値: []
    # }
    def _run_locked(self):
        try:
            self.run()
        finally:
            self._running.release()

    # {
    #   責務: [run: 画面の設定で服装ワイルドカードを作り、出力ファイルに書く]
    #   処理: [1: 画面の値から設定を作る, 2: モデルを読み込んでタグ付けの関数を作る, 3: 設定に従って処理し、結果の行数をログに出す]
    #   引数: [self: タブ]
    #   戻り値: []
    #   エラー: [入力が不正な場合はログに出して終わる]
    # }
    def run(self):
        try:
            job = self.job()
        except ValueError as error:
            self.logbox.log(f"入力エラー: {error}")
            return
        self.logbox.log("モデルを読み込みます（初回は時間がかかります）")
        tag_image = build_default_tag_image(job)
        count = run_outfit_video_job(job, tag_image=tag_image, log=self.logbox.log)
        self.logbox.log(f"完了: {count}行の服装を書き出しました")
