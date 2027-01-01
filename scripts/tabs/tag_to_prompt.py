from __future__ import annotations

from pathlib import Path

from ..context import *
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.tag_prompt_formatter import compose_prompt, normalize_tags
from comfyui_support_tools.shared.contracts.tag_to_prompt_settings import TagToPromptSettings


# {
# 責務: [ TagToPromptTab: タグ列をプロンプトへ整形して出力するタブを管理する ]
# フィールド: [ input_file: tagファイルのパス, output_file: 出力ファイルのパス, prefix: 先頭に追加する文字列, suffix: 末尾に追加する文字列, source: タグ入力欄, result: 結果表示欄 ]
# 処理: [ 1: 画面部品を配置する, 2: tagファイルを読み込む, 3: タグを正規化してプロンプトを組み立てる, 4: 結果を保存またはコピーする ]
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
        self.source = ScrolledText(source_frame, height=8, wrap="word")
        self.source.pack(fill="both", expand=True)
        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=6)
        ttk.Button(buttons, text="ファイルを読込", command=self.read_file).pack(side="left")
        ttk.Button(buttons, text="整形・保存", command=self.process).pack(side="left", padx=4)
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
    # 責務: [ process: タグ入力からプロンプトを組み立て、結果と出力ファイルへ出す ]
    # 処理: [ 1: タグを正規化する, 2: 追加文字列を加えてプロンプトを組み立てる, 3: 結果欄へ表示する, 4: 出力ファイルへ書き出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力ファイルを作成または上書きする ]
    # }
    def process(self):
        s = self.settings()
        tags = normalize_tags(s.source)
        result = compose_prompt(s.prefix, tags, s.suffix)
        self._set_text(self.result, result)
        path = Path(s.output_file.strip())
        if not path.name:
            self.logbox.log("出力ファイルを指定してください")
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(result + "\n", encoding="utf-8")
            self.logbox.log(f"保存完了: {len(tags)}タグ / {path}")
        except OSError as error:
            self.logbox.log(f"保存エラー: {error}")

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
