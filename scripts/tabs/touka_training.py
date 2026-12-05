"""Touka学習画面。学習データの種類・透過させる画像・透過素材の参考フォルダを指定し、学習計画を保存する。"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..backend.touka_training_plan import (
    TrainingRequest,
    build_plan,
    inspect_material_folder,
    inspect_source_folder,
    validate_request,
    write_plan,
)
from ..services import LabeledPathRow, LogBox
from ..subapp_runtime import launch_packaged_executable, packaged_executable
from ..widgets.dark_theme import DarkTheme

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PLAN_PATH = PROJECT_ROOT / "user_data" / "input" / "models" / "touka" / "training_plan.json"
TRAINER_DIR = PROJECT_ROOT / "nuno" / "_touka"


# {
#   責務: [学習データの種類と参考フォルダを選び、学習計画を保存して学習を依頼する画面]
#   フィールド: [use_clothing: 衣類画像の種類, use_synthetic: 透過合成の種類, source_dir: 衣類画像フォルダ, material_dir: 薄い布の見本フォルダ, logbox: ログ表示]
# }
class ToukaTrainingTab(ttk.Frame):
    """学習データの種類と参考フォルダを選び、学習計画を保存して学習を依頼する画面。

    責務: 3つの画面（種類の選択・フォルダ指定・確認と開始）を1つのタブにまとめる。
    処理: 確認ボタンでフォルダを検査し、開始ボタンで検証・計画保存・学習の依頼を行う。
    フィールド: 種類のチェック、2つのフォルダ入力、ログ表示。
    副作用: 計画JSONを user_data/input/models/touka/ へ保存する。
    エラー: 不備は画面のログに理由を出し、学習は開始しない。
    補足: 学習本体はToukaの専用環境で動くため、この画面は計画の作成と依頼だけを担当する。
    """

    # {
    #   責務: [__init__: 学習画面の変数と部品を初期化する]
    #   処理: [1: 変数を作る, 2: 画面部品を配置する]
    #   引数: [master: 親widget]
    #   戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.use_clothing = tk.BooleanVar(value=True)
        self.use_synthetic = tk.BooleanVar(value=True)
        self.source_dir = tk.StringVar()
        self.material_dir = tk.StringVar()
        self._build()

    # {
    #   責務: [_build: 学習画面の部品を、上から順に読める3つの区切りで配置する]
    #   処理: [1: 説明文を置く, 2: 学習に使う画像の種類を選ばせる, 3: 使うフォルダと確認を置く, 4: 学習の開始とログを置く]
    #   引数: []
    #   戻り値: []
    # }
    def _build(self):
        ttk.Label(
            self,
            text="学習データを作って学習させるための設定です。1から順に入力してください。",
            wraplength=640,
        ).pack(anchor="w", pady=(0, 6))

        kinds = ttk.LabelFrame(
            self, text="1. 学習に使う画像の種類（1つ以上選んでください）", padding=8
        )
        kinds.pack(fill="x", pady=3)
        ttk.Checkbutton(
            kinds,
            text="通常の衣類画像（そのまま学習する）",
            variable=self.use_clothing,
            command=self._update_summary,
        ).pack(anchor="w")
        ttk.Checkbutton(
            kinds,
            text="透過合成画像（衣類画像に薄い布を重ねて学習する）",
            variable=self.use_synthetic,
            command=self._update_summary,
        ).pack(anchor="w")
        self.summary = ttk.Label(kinds, text="", wraplength=620, foreground=DarkTheme.ACCENT)
        self.summary.pack(anchor="w", pady=(6, 0))
        self._update_summary()

        folders = ttk.LabelFrame(self, text="2. 使うフォルダ", padding=8)
        folders.pack(fill="x", pady=3)
        LabeledPathRow(folders, "衣類画像フォルダ（必須）", self.source_dir, mode="dir").pack(
            fill="x", pady=2
        )
        ttk.Label(
            folders,
            text="Fashionpedia形式のフォルダを選びます。中に images/train2020 と annotations/instances_attributes_train2020.json が必要です。",
            style="Hint.TLabel",
            wraplength=620,
        ).pack(anchor="w")
        LabeledPathRow(folders, "薄い布の見本フォルダ（任意）", self.material_dir, mode="dir").pack(
            fill="x", pady=(8, 2)
        )
        ttk.Label(
            folders,
            text="重ねる布の色や模様を、この中の画像から取ります。空欄なら単色の布を使います。",
            style="Hint.TLabel",
            wraplength=620,
        ).pack(anchor="w")
        ttk.Label(
            folders,
            text="強調対象の見本は、この画面では使いません（「半透明素材強調」タブで設定します）。",
            style="Hint.TLabel",
            wraplength=620,
        ).pack(anchor="w", pady=(8, 0))
        row = ttk.Frame(folders)
        row.pack(anchor="w", pady=(6, 0))
        ttk.Button(row, text="フォルダの中身を確認", command=self.inspect).pack(side="left")
        self.status = ttk.Label(row, text="まだ確認していません")
        self.status.pack(side="left", padx=(10, 0))

        start = ttk.LabelFrame(self, text="3. 学習を開始", padding=8)
        start.pack(fill="x", pady=3)
        ttk.Button(start, text="学習を開始", command=self.start).pack(anchor="w")
        ttk.Label(
            start,
            text="学習本体は専用の実行ファイルで動きます。まだ用意されていない場合は、手動で実行するコマンドを下のログに出します。",
            style="Hint.TLabel",
            wraplength=620,
        ).pack(anchor="w", pady=(4, 0))

        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True, pady=(6, 0))

    # {
    #   責務: [_update_summary: 選んだ種類で学習データがどう作られるかを一文で示す]
    #   処理: [1: 両方選ばれていれば半分ずつの説明, 2: 透過合成だけなら全画像に重ねる説明, 3: 通常だけなら重ねない説明, 4: 何も選ばれていなければ注意を出す]
    #   引数: []
    #   戻り値: []
    # }
    def _update_summary(self):
        clothing = bool(self.use_clothing.get())
        synthetic = bool(self.use_synthetic.get())
        if clothing and synthetic:
            text = "衣類画像と透過合成画像を半分ずつ使って学習します。"
        elif synthetic:
            text = "すべての画像に薄い布を重ねて学習します。"
        elif clothing:
            text = "薄い布は重ねず、衣類画像をそのまま学習します。"
        else:
            text = "種類が選ばれていません。1つ以上選んでください。"
        self.summary.configure(text=text)

    # {
    #   責務: [_request: 画面の入力を学習条件にまとめる]
    #   処理: [1: 種類の値を読む, 2: フォルダの文字列を読む]
    #   引数: []
    #   戻り値: [TrainingRequest: 画面の入力]
    # }
    def _request(self) -> TrainingRequest:
        return TrainingRequest(
            use_clothing=bool(self.use_clothing.get()),
            use_synthetic=bool(self.use_synthetic.get()),
            source_dir=self.source_dir.get().strip(),
            material_dir=self.material_dir.get().strip(),
        )

    # {
    #   責務: [inspect: フォルダの確認を別スレッドで始める]
    #   処理: [1: 確認用のスレッドを起動する]
    #   引数: []
    #   戻り値: []
    # }
    def inspect(self):
        threading.Thread(target=self._run_inspect, daemon=True).start()

    # {
    #   責務: [_run_inspect: 透過させる画像と透過素材の参考フォルダを確認し、画面へ結果を出す]
    #   処理: [1: 2つのフォルダを検査する, 2: 件数と問題をログと表示へ出す]
    #   引数: []
    #   戻り値: []
    # }
    def _run_inspect(self):
        try:
            request = self._request()
            source = inspect_source_folder(request.source_dir)
            material = inspect_material_folder(request.material_dir)
            text = f"透過させる画像 {source.image_count} 件 / 注釈 {'OK' if source.annotation_found else '無し'}"
            text += (
                f" ／ 透過素材 {material.image_count} 件"
                if request.material_dir
                else " ／ 透過素材 未指定"
            )
            self.after(0, lambda: self.status.configure(text=text))
            for item in (source, material):
                if item.error:
                    self.logbox.log(f"確認: {item.path or '未指定'} - {item.error}")
            self.logbox.log(f"確認しました: {text}")
        except Exception as error:
            self.logbox.log(f"確認エラー: {error}")

    # {
    #   責務: [start: 学習計画の検証・保存・学習の依頼を別スレッドで行う]
    #   処理: [1: 学習の依頼用スレッドを起動する]
    #   引数: []
    #   戻り値: []
    # }
    def start(self):
        threading.Thread(target=self._run_start, daemon=True).start()

    # {
    #   責務: [_run_start: 不備を確かめ、問題が無ければ計画を保存して学習を依頼する]
    #   処理: [1: 入力を検証する, 2: 不備があればログへ出して終了する, 3: 計画を保存する, 4: 学習の実行ファイルの有無を確かめて依頼する]
    #   引数: []
    #   戻り値: []
    # }
    def _run_start(self):
        try:
            request = self._request()
            source = inspect_source_folder(request.source_dir)
            material = inspect_material_folder(request.material_dir)
            errors = validate_request(request, source, material)
            if errors:
                for message in errors:
                    self.logbox.log(f"開始できません: {message}")
                return
            plan = build_plan(request)
            saved = write_plan(plan, PLAN_PATH)
            self.logbox.log(f"学習計画を保存しました: {saved}")
            executable = packaged_executable("ToukaFashionpediaTraining")
            if not executable.is_file():
                self.logbox.log(f"学習の実行ファイルが未導入です: {executable}")
                self.logbox.log(
                    f'Touka専用環境で手動実行: python train_fashionpedia_segmentation.py --plan "{saved}"（作業フォルダ: {TRAINER_DIR}）'
                )
                return
            self.logbox.log("学習を依頼しました。進捗は学習の実行ファイルのログに出ます。")
            launch_packaged_executable(executable, "--plan", str(saved))
        except Exception as error:
            self.logbox.log(f"開始エラー: {error}")
