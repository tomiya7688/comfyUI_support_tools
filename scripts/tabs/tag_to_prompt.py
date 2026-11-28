from __future__ import annotations

from pathlib import Path

from ..context import *
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.tag_prompt_formatter import compose_prompt, normalize_tags
from comfyui_support_tools.shared.contracts.tag_to_prompt_settings import TagToPromptSettings


class TagToPromptTab(ttk.Frame):
    """タグ列を重複のない生成プロンプトへ整形する。"""

    def __init__(self, master):
        super().__init__(master, padding=10)
        self.input_file = tk.StringVar()
        self.output_file = tk.StringVar(value=str(USER_DATA_DIR / "output" / "tag_to_prompt" / "prompt.txt"))
        self.prefix = tk.StringVar()
        self.suffix = tk.StringVar()
        self.preset_store = PresetStore("tag_to_prompt")
        self.preset_name = tk.StringVar()
        self._build()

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

    @staticmethod
    def _text(widget):
        return widget.get("1.0", "end-1c")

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

    def copy_result(self):
        value = self._text(self.result)
        if not value:
            self.logbox.log("コピーする結果がありません")
            return
        self.clipboard_clear(); self.clipboard_append(value)
        self.logbox.log("結果をクリップボードへコピーしました")

    def _refresh_preset_choices(self):
        self.preset_combo.configure(values=self.preset_store.names())

    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error:
            self.logbox.log(f"プリセット保存エラー: {error}")

    def load_preset(self):
        try:
            s = TagToPromptSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.input_file.set(s.input_file); self.output_file.set(s.output_file); self.prefix.set(s.prefix); self.suffix.set(s.suffix)
            self._set_text(self.source, s.source)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")
