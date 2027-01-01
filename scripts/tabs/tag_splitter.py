from __future__ import annotations

import threading
from pathlib import Path

from ..context import *
from ..backend.tag_category_splitter import TagCategorySplitter
from ..services import LogBox, LabeledPathRow
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.tag_splitter_settings import TagSplitterSettings


# {
# 責務: [ TagSplitterTab: タグを分類ごとに分割するタブを管理する ]
# フィールド: [ input_dir: 入力タグフォルダ, output_dir: 出力先フォルダ, recursive: サブフォルダ処理の有無, preset_name: 選択中プリセット名, preset_store: プリセット保存先 ]
# 処理: [ 1: 画面部品を配置する, 2: タグを分類ごとに分割して出力する ]
# }
class TagSplitterTab(ttk.Frame):
    """タグtxtを用途別のフォルダ群へ複製して分割する画面。"""

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.input_dir = tk.StringVar()
        self.output_dir = tk.StringVar(value=str(USER_DATA_DIR / "output" / "tag_splitter"))
        self.recursive = tk.BooleanVar(value=True)
        self.preset_name = tk.StringVar()
        self.preset_store = PresetStore("tag_splitter")
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 入出力フォルダ欄を置く, 2: サブフォルダ処理のチェックを置く, 3: 分割開始ボタンとプリセット欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        LabeledPathRow(self, "入力タグフォルダ", self.input_dir, mode="dir").pack(fill="x", pady=3)
        LabeledPathRow(self, "出力先", self.output_dir, mode="dir").pack(fill="x", pady=3)
        ttk.Checkbutton(self, text="サブフォルダも処理", variable=self.recursive).pack(anchor="w", pady=4)
        ttk.Label(self, text="カテゴリ: 人物 / ポーズ / 服 / 画風 / 背景 / 状況 / 表情 と、それらの複合5種類").pack(anchor="w", pady=(2, 8))
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="分割開始", command=self.start).pack(side="left", padx=4)
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self); self.logbox.pack(fill="both", expand=True)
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
    #   責務: [settings: 画面のTk変数をTagSplitterSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [TagSplitterSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return TagSplitterSettings(input_dir=self.input_dir.get(), output_dir=self.output_dir.get(), recursive=self.recursive.get())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する, 4: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error:
            self.logbox.log(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: ログへ結果を出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            s = TagSplitterSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.input_dir.set(s.input_dir); self.output_dir.set(s.output_dir); self.recursive.set(s.recursive)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ start: 分割処理を別スレッドで開始する ]
    # 処理: [ 1: 処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    # {
    # 責務: [ run: 入力タグフォルダのtxtを分類して出力先へ書き出す ]
    # 処理: [ 1: 入力フォルダを検証する, 2: 対象txtを列挙する, 3: タグを分類する, 4: 分類ごとのファイルを書き出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力先フォルダにファイルを作成する ]
    # }
    def run(self):
        s = self.settings()
        input_root = Path(s.input_dir.strip())
        output_root = Path(s.output_dir.strip())
        if not input_root.is_dir():
            self.logbox.log(f"入力タグフォルダがありません: {input_root}")
            return
        files = input_root.rglob("*.txt") if s.recursive else input_root.glob("*.txt")
        files = sorted((path for path in files if path.is_file()), key=lambda path: path.as_posix().casefold())
        if not files:
            self.logbox.log("処理対象のtxtがありません")
            return
        splitter = TagCategorySplitter()
        self.logbox.log(f"分割開始: {len(files)}ファイル")
        for source in files:
            splitter.process_file(source, input_root, output_root)
            self.logbox.log(f"✅ {source.relative_to(input_root)}")
        self.logbox.log(f"完了: {output_root} / カテゴリ {len(splitter.CATEGORIES)}種類")
