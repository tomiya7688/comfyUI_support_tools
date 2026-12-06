"""モデル学習画面。SD1.5・SDXL の元モデルから LoRA を学習する条件を入力し、確認と開始を行う。

Nuno（衣類・Fashionpedia）とは独立した汎用の学習画面。
"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..backend.model_training_plan import DEVICE_CHOICES, TrainingInputs, validate_inputs
from ..backend.model_training_runner import app_root, run_training
from ..services import LabeledPathRow, LogBox

PROJECT_ROOT = app_root()
OUTPUT_RELATIVE = Path("user_data") / "output" / "model_training"


# {
#   責務: [SD1.5・SDXL の LoRA 学習の条件を入力し、確認と開始を行う画面]
#   フィールド: [base_model: 元モデルのパス, data_dir: 画像とキャプションのフォルダ, output_dir: 保存先, steps: ステップ数, rank: LoRAのrank, learning_rate: 学習率, resolution: 解像度, device: 使う装置, logbox: ログ表示]
#   副作用: [開始時に専用環境を用意し、計画JSONを保存して学習本体を別スレッドで起動する]
#   エラー: [不備は画面のログに理由を出し、学習は始めない]
# }
class ModelTrainingTab(ttk.Frame):
    """SD1.5・SDXL の LoRA 学習を、入力の確認と開始まで行う画面。

    責務: 条件の入力欄と、確認・開始ボタンを置く。
    処理: 確認は検証だけ行い、開始は学習を別スレッドで実行してログへ流す。
    フィールド: 元モデル・データ・保存先の入力、数値の入力、装置の選択、ログ表示。
    副作用: 開始時に user_data/training_env の用意、計画JSONの保存、学習本体の起動を行う。
    エラー: 不備や用意の失敗はログに理由を出す。
    補足: 学習本体は専用環境で動くため、この画面は条件を集めて依頼するだけを担当する。
    """

    # {
    #   責務: [__init__: 画面の変数と部品を初期化する]
    #   処理: [1: 入力の変数を既定値で作る, 2: 画面部品を配置する]
    #   引数: [master: 親widget]
    #   戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.base_model = tk.StringVar()
        self.data_dir = tk.StringVar()
        self.output_dir = tk.StringVar(value=str(PROJECT_ROOT / OUTPUT_RELATIVE))
        self.steps = tk.StringVar(value="1000")
        self.rank = tk.StringVar(value="16")
        self.learning_rate = tk.StringVar(value="0.0001")
        self.resolution = tk.StringVar(value="512")
        self.device = tk.StringVar(value="auto")
        self.method = tk.StringVar(value="lora")
        self.full_learning_rate = tk.StringVar(value="0.000001")
        self.use_8bit = tk.BooleanVar(value=True)
        self._running = False
        self._build()

    # {
    #   責務: [_build: 入力欄と開始のボタンを、上から順に読める区切りで配置する]
    #   処理: [1: 元モデルとフォルダを置く, 2: 数値と装置を置く, 3: 確認と開始のボタンとログを置く]
    #   引数: []
    #   戻り値: []
    # }
    def _build(self):
        ttk.Label(
            self,
            text="SD1.5 または SDXL の .safetensors モデルから LoRA を学習します。学習ツールは自動で用意されます。",
            wraplength=640,
        ).pack(anchor="w", pady=(0, 6))

        paths = ttk.LabelFrame(self, text="1. モデルとフォルダ", padding=8)
        paths.pack(fill="x", pady=3)
        LabeledPathRow(
            paths,
            "元モデル（.safetensors）",
            self.base_model,
            mode="file",
            filetypes=[("safetensors", "*.safetensors")],
        ).pack(fill="x", pady=2)
        LabeledPathRow(
            paths, "学習データのフォルダ（画像と同名の .txt）", self.data_dir, mode="dir"
        ).pack(fill="x", pady=2)
        LabeledPathRow(paths, "保存先のフォルダ", self.output_dir, mode="dir").pack(
            fill="x", pady=2
        )

        numbers = ttk.LabelFrame(self, text="2. 学習の条件", padding=8)
        numbers.pack(fill="x", pady=3)
        grid = ttk.Frame(numbers)
        grid.pack(anchor="w")
        for column, (label, variable) in enumerate(
            (
                ("ステップ数", self.steps),
                ("rank", self.rank),
                ("学習率", self.learning_rate),
                ("解像度（8の倍数）", self.resolution),
            )
        ):
            ttk.Label(grid, text=label).grid(row=0, column=column, padx=(0, 4), sticky="w")
            ttk.Entry(grid, textvariable=variable, width=12).grid(
                row=1, column=column, padx=(0, 12), sticky="w"
            )
        ttk.Label(numbers, text="使う装置（auto は NVIDIA GPU があれば GPU、無ければ CPU）").pack(
            anchor="w", pady=(8, 0)
        )
        ttk.Combobox(
            numbers,
            textvariable=self.device,
            values=list(DEVICE_CHOICES),
            state="readonly",
            width=10,
        ).pack(anchor="w")
        ttk.Label(numbers, text="学習の方法（全重みは LoRA より多くのメモリを使います）").pack(
            anchor="w", pady=(8, 0)
        )
        methods = ttk.Frame(numbers)
        methods.pack(anchor="w")
        ttk.Radiobutton(methods, text="LoRA", value="lora", variable=self.method).pack(side="left")
        ttk.Radiobutton(methods, text="全重み（full）", value="full", variable=self.method).pack(
            side="left", padx=(12, 0)
        )
        full_row = ttk.Frame(numbers)
        full_row.pack(anchor="w", pady=(4, 0))
        ttk.Label(full_row, text="全重みの学習率").pack(side="left")
        ttk.Entry(full_row, textvariable=self.full_learning_rate, width=12).pack(
            side="left", padx=(4, 12)
        )
        ttk.Checkbutton(
            full_row, text="8bit AdamW を使う（省メモリ・既定）", variable=self.use_8bit
        ).pack(side="left")

        actions = ttk.LabelFrame(self, text="3. 確認と開始", padding=8)
        actions.pack(fill="x", pady=3)
        row = ttk.Frame(actions)
        row.pack(anchor="w")
        ttk.Button(row, text="入力を確認", command=self.check).pack(side="left")
        ttk.Button(row, text="学習を開始", command=self.start).pack(side="left", padx=(8, 0))
        ttk.Label(
            actions,
            text="開始すると学習ツールを用意してから学習します。初回は導入に時間がかかります。",
            style="Hint.TLabel",
            wraplength=620,
        ).pack(anchor="w", pady=(4, 0))

        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True, pady=(6, 0))

    # {
    #   責務: [_inputs: 画面の入力欄を学習の条件にまとめる]
    #   処理: [1: 数値の欄を数値に変える, 2: 数値に変えられなければ理由をログに出して None を返す]
    #   引数: []
    #   戻り値: [TrainingInputs | None: 条件。数値に変えられない時は None]
    # }
    def _inputs(self) -> TrainingInputs | None:
        try:
            return TrainingInputs(
                base_model=self.base_model.get().strip(),
                data_dir=self.data_dir.get().strip(),
                output_dir=self.output_dir.get().strip(),
                steps=int(self.steps.get()),
                rank=int(self.rank.get()),
                learning_rate=float(self.learning_rate.get()),
                resolution=int(self.resolution.get()),
                device=self.device.get(),
                method=self.method.get(),
                full_learning_rate=float(self.full_learning_rate.get()),
                use_8bit_optimizer=bool(self.use_8bit.get()),
            )
        except ValueError:
            self.logbox.log(
                "・ステップ数・rank・解像度は整数、学習率と全重みの学習率は数で入力してください"
            )
            return None

    # {
    #   責務: [check: 入力の不備を調べ、結果をログに出す]
    #   処理: [1: 条件を作る, 2: 検証する, 3: 不備が無ければ開始できると出す]
    #   引数: []
    #   戻り値: []
    # }
    def check(self):
        inputs = self._inputs()
        if inputs is None:
            return
        # フォルダの走査は時間がかかるため、画面のスレッドを止めず別スレッドで行う
        threading.Thread(target=self._check_in_background, args=(inputs,), daemon=True).start()

    # {
    #   責務: [_check_in_background: 入力の検証を別スレッドで行い、結果をログに出す]
    #   処理: [1: 検証する, 2: 不備を1行ずつ出す, 3: 不備が無ければ開始できると出す]
    #   引数: [inputs: 画面の条件]
    #   戻り値: []
    # }
    def _check_in_background(self, inputs: TrainingInputs):
        errors = validate_inputs(inputs)
        if errors:
            for message in errors:
                self.logbox.log(f"・{message}")
            return
        self.logbox.log("入力に不備はありません。「学習を開始」で始められます。")

    # {
    #   責務: [start: 入力を検証し、学習を別スレッドで始める]
    #   処理: [1: 条件を作って検証する, 2: 不備が無ければ学習を別スレッドで始める, 3: 実行中は二重に始めない]
    #   引数: []
    #   戻り値: []
    #   副作用: [学習本体を別スレッドで起動する]
    # }
    def start(self):
        if self._running:
            self.logbox.log("学習が実行中です。終わるまで待ってください。")
            return
        inputs = self._inputs()
        if inputs is None:
            return
        self._running = True
        self.logbox.log("学習を始めます。")
        threading.Thread(target=self._run, args=(inputs,), daemon=True).start()

    # {
    #   責務: [_run: 学習本体を実行し、終わったら実行中の印を外す]
    #   処理: [1: run_training を呼ぶ, 2: 結果をログに出す, 3: 実行中の印を外す]
    #   引数: [inputs: 検証済みの条件]
    #   戻り値: []
    #   エラー: [例外は握りつぶさずログに出し、実行中の印は必ず外す]
    # }
    def _run(self, inputs: TrainingInputs):
        try:
            code = run_training(PROJECT_ROOT, inputs, self.logbox.log)
            self.logbox.log(
                "学習が終わりました。" if code == 0 else f"学習は終了コード {code} で止まりました。"
            )
        except Exception as error:  # noqa: BLE001 - 画面を止めないため、理由をログへ出す
            self.logbox.log(f"学習中にエラーが起きました: {error}")
        finally:
            self._running = False
