from __future__ import annotations

from pathlib import Path

from ..context import *
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.tag_prompt_writer import save_prompt_text, validate_output_paths
from comfyui_support_tools.shared.contracts.tag_to_prompt_settings import TagToPromptSettings
from comfyui_support_tools.shared.prompt_syntax_format import (
    SYNTAX_MODE,
    SIMPLE_MODE,
    compose_entries,
    normalize_entries,
    split_prompt_entries,
)


# {
# 責務: [ TagToPromptTab: タグ列をプロンプトへ整形して出力するタブを管理する ]
# フィールド: [ input_file: tagファイルのパス, output_file: 出力ファイルのパス, prefix: 先頭に追加する文字列, suffix: 末尾に追加する文字列, mode: 入力方式（syntax は構文保持・simple は単純タグ）, source: タグ入力欄, result: 結果表示欄 ]
# 処理: [ 1: 画面部品を配置する, 2: tagファイルを読み込む, 3: 入力方式に応じて要素を分けてプロンプトを組み立てる, 4: 整形のみ・コピー・原子的保存を別々に行う ]
# 補足: [ 保存は整形結果を確認したあとに別操作で行い、入力と出力が同じファイルなら拒否する ]
# }
class TagToPromptTab(ttk.Frame):
    """タグ列を重複のない生成プロンプトへ整形する。"""

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.input_file = tk.StringVar()
        self.output_file = tk.StringVar(value=str(USER_DATA_DIR / "output" / "tag_to_prompt" / "prompt.txt"))
        self.prefix = tk.StringVar()
        self.suffix = tk.StringVar()
        self.mode = tk.StringVar(value=SYNTAX_MODE)
        self.preset_store = PresetStore("tag_to_prompt")
        self.preset_name = tk.StringVar()
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: ファイル欄と追加文字列の欄を置く, 2: タグ入力欄と結果欄を置く, 3: 操作ボタンを置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        LabeledPathRow(self, "tagファイル（任意）", self.input_file, mode="file", filetypes=[("Text files", "*.txt"), ("All files", "*.*")]).pack(fill="x", pady=3)
        LabeledPathRow(self, "出力ファイル", self.output_file, mode="save", filetypes=[("Text files", "*.txt"), ("All files", "*.*")]).pack(fill="x", pady=3)
        for label, variable in (("先頭に追加", self.prefix), ("末尾に追加", self.suffix)):
            row = ttk.Frame(self); row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=16).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        source_frame = ttk.LabelFrame(self, text="タグ入力（tagファイルを指定した場合は、その内容をここへ読み込みます）", padding=6)
        source_frame.pack(fill="both", expand=True, pady=(5, 3))
        mode_row = ttk.Frame(self); mode_row.pack(fill="x", pady=(0, 3))
        ttk.Label(mode_row, text="入力方式", width=16).pack(side="left")
        ttk.Radiobutton(mode_row, text="構文保持（重み・エスケープ・wildcard・LoRAを保つ）", value=SYNTAX_MODE, variable=self.mode).pack(side="left")
        ttk.Radiobutton(mode_row, text="単純タグ（カンマと改行で分割）", value=SIMPLE_MODE, variable=self.mode).pack(side="left", padx=(10, 0))
        self.source = ScrolledText(source_frame, height=8, wrap="word")
        self.source.pack(fill="both", expand=True)
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=6)
        ttk.Button(buttons, text="ファイルを読込", command=self.read_file).pack(side="left")
        ttk.Button(buttons, text="整形のみ", command=self.preview).pack(side="left", padx=4)
        ttk.Button(buttons, text="整形して保存", command=self.save_output).pack(side="left", padx=4)
        ttk.Button(buttons, text="結果をコピー", command=self.copy_result).pack(side="left", padx=4)
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        output_frame = ttk.LabelFrame(self, text="生成プロンプト", padding=6)
        output_frame.pack(fill="both", expand=True, pady=3)
        self.result = ScrolledText(output_frame, height=7, wrap="word")
        self.result.pack(fill="both", expand=True)
        self.logbox = LogBox(self); self.logbox.pack(fill="both", expand=True, pady=(4, 0))
        self._refresh_preset_choices()

    # {
    # 責務: [ _text: テキスト部品の全文を取得する ]
    # 処理: [ 1: 末尾の改行を除いて全文を読む ]
    # 引数: [ widget: テキスト部品 ]
    # 戻り値: [ text: 全文 ]
    # }
    @staticmethod
    def _text(widget):
        return widget.get("1.0", "end-1c")

    # {
    # 責務: [ _set_text: テキスト部品の全文を置き換える ]
    # 処理: [ 1: 既存の内容を消す, 2: 新しい値を入れる ]
    # 引数: [ widget: テキスト部品, value: 設定する文字列 ]
    # 戻り値: [  ]
    # }
    @staticmethod
    def _set_text(widget, value):
        widget.delete("1.0", "end")
        widget.insert("1.0", value)

    # {
    #   責務: [settings: 画面のTk変数と入力欄の本文をTagToPromptSettingsへ変換する]
    #   処理: [現在のTk変数の値とタグ入力欄の本文を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [TagToPromptSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return TagToPromptSettings(input_file=self.input_file.get(), output_file=self.output_file.get(), prefix=self.prefix.get(), suffix=self.suffix.get(), source=self._text(self.source))

    # {
    # 責務: [ read_file: tagファイルの内容をタグ入力欄へ読み込む ]
    # 処理: [ 1: ファイルの存在を確認する, 2: UTF-8で読み込む, 3: タグ入力欄へ設定する, 4: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ タグ入力欄の内容を置き換える ]
    # }
    def read_file(self):
        path = Path(self.input_file.get().strip())
        if not path.is_file():
            self.logbox.log(f"tagファイルが存在しません: {path}")
            return
        try:
            self._set_text(self.source, path.read_text(encoding="utf-8"))
            self.logbox.log(f"読み込みました: {path}")
        except OSError as error:
            self.logbox.log(f"読込エラー: {error}")

    # {
    # 責務: [ build_result: 入力方式に従って要素を分け、重複を除いたプロンプトを組み立てる ]
    # 処理: [ 1: 入力を検証する, 2: 方式に応じて要素へ分ける, 3: 重複を除いて組み立てる, 4: 警告と件数をログへ出す ]
    # 引数: [  ]
    # 戻り値: [ tuple[str, int] | None: 組み立てたプロンプトと要素数（入力不備ならNone） ]
    # エラー: [ 空入力や要素が無い場合はログへ理由を出してNoneを返す ]
    # }
    def build_result(self):
        s = self.settings()
        if not s.source.strip():
            self.logbox.log("エラー: タグ入力が空です")
            return None
        split = split_prompt_entries(s.source, self.mode.get())
        for warning in split.warnings:
            self.logbox.log(f"警告: {warning}")
        if not split.entries:
            self.logbox.log("エラー: 整形できる要素がありません")
            return None
        tags = normalize_entries(split.entries)
        return compose_entries(s.prefix, tags, s.suffix), len(tags)

    # {
    # 責務: [ preview: 整形結果だけを表示し、保存はしない ]
    # 処理: [ 1: 整形結果を作る, 2: 結果欄へ表示する, 3: 保存していないことをログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def preview(self):
        built = self.build_result()
        if built is None:
            return
        self._set_text(self.result, built[0])
        self.logbox.log(f"整形しました: {built[1]}要素（保存はしていません）")

    # {
    # 責務: [ save_output: 整形結果を作り、出力ファイルへ原子的に保存する ]
    # 処理: [ 1: 整形結果を作る, 2: 出力パスを検証する, 3: 結果欄へ表示する, 4: 原子的に保存する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力ファイルを作成または置き換える ]
    # エラー: [ 出力パスの誤りや書き込み失敗はログへ出し、既存ファイルを壊さない ]
    # }
    def save_output(self):
        built = self.build_result()
        if built is None:
            return
        s = self.settings()
        errors = validate_output_paths(s.input_file, s.output_file)
        for message in errors:
            self.logbox.log(f"エラー: {message}")
        if errors:
            return
        self._set_text(self.result, built[0])
        path = Path(s.output_file.strip()).expanduser()
        existed = path.is_file()
        try:
            saved = save_prompt_text(path, built[0])
        except OSError as error:
            self.logbox.log(f"保存エラー: {error}")
            return
        state = "既存の出力を更新" if existed else "新規作成"
        self.logbox.log(f"保存しました: {built[1]}要素 / {saved}（{state}）")

    # {
    # 責務: [ copy_result: 結果欄の内容をクリップボードへコピーする ]
    # 処理: [ 1: 結果欄の内容を取得する, 2: 空なら警告をログへ出す, 3: クリップボードへ設定する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def copy_result(self):
        value = self._text(self.result)
        if not value:
            self.logbox.log("コピーする結果がありません")
            return
        self.clipboard_clear(); self.clipboard_append(value)
        self.logbox.log("結果をクリップボードへコピーしました")

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self):
        self.preset_combo.configure(values=self.preset_store.names())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する ]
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
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            s = TagToPromptSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.input_file.set(s.input_file); self.output_file.set(s.output_file); self.prefix.set(s.prefix); self.suffix.set(s.suffix)
            self._set_text(self.source, s.source)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")
