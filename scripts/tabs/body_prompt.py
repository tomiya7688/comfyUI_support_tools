from ..context import *
from ..context import _safe_thread
from ..services import *
from ..backend.body_prompt_generator import build_body_prompt
from comfyui_support_tools.shared.contracts.body_prompt_settings import BodyPromptSettings
from ..widgets.preset_store import PresetStore

class BodyPromptTab(ttk.Frame):
    """body_prompt_gui.py を統合版向けに移植したタブ。

    元ファイルは import すると単体 GUI の mainloop が走るため、
    ここでは処理だけを安全に移植しています。
    """
    FIELDS = ["height", "weight", "bust", "waist", "hips", "cup", "age"]

    def __init__(self, master):
        super().__init__(master, padding=10)
        self.vars = {name: tk.StringVar(value="") for name in self.FIELDS}
        self.preset_store = PresetStore("body_prompt")
        self.preset_name = tk.StringVar()
        self._build()

    def _build(self):
        form = ttk.LabelFrame(self, text="入力", padding=8)
        form.pack(fill="x")

        labels = {
            "height": "height / 身長(cm)",
            "weight": "weight / 体重(kg)",
            "bust": "bust / バスト(cm)",
            "waist": "waist / ウエスト(cm)",
            "hips": "hips / ヒップ(cm)",
            "cup": "cup / カップ",
            "age": "age / 年齢",
        }

        for i, field in enumerate(self.FIELDS):
            ttk.Label(form, text=labels[field], width=22).grid(row=i, column=0, sticky="w", padx=4, pady=3)
            ttk.Entry(form, textvariable=self.vars[field], width=24).grid(row=i, column=1, sticky="w", padx=4, pady=3)

        buttons = ttk.Frame(form)
        buttons.grid(row=len(self.FIELDS), column=0, columnspan=2, sticky="we", padx=4, pady=(8, 2))
        ttk.Button(buttons, text="生成", command=self.process_safe).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)

        out_frame = ttk.LabelFrame(self, text="出力 / エラー", padding=8)
        out_frame.pack(fill="both", expand=True, pady=(8, 0))
        self.output = ScrolledText(out_frame, height=14, width=90, wrap="word")
        self.output.pack(fill="both", expand=True)
        self._refresh_preset_choices()

    def _refresh_preset_choices(self):
        self.preset_combo.configure(values=self.preset_store.names())

    # {
    #   責務: [settings: 画面のTk変数をBodyPromptSettingsへ変換する]
    #   処理: [現在の各入力欄のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [BodyPromptSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return BodyPromptSettings(**{field: self.vars[field].get() for field in self.FIELDS})

    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem)
            self._refresh_preset_choices()
            self._write_output(f"プリセットを保存しました: {path}")
        except Exception as error:
            self._write_output(f"プリセット保存エラー: {error}")

    def load_preset(self):
        try:
            s = BodyPromptSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            for field in self.FIELDS:
                self.vars[field].set(getattr(s, field))
            self._write_output("プリセットを読み込みました")
        except Exception as error:
            self._write_output(f"プリセット読込エラー: {error}")

    def _write_output(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.insert(tk.END, text)
        self.output.see("end")

    def process_safe(self):
        try:
            prompt = build_body_prompt(self.settings())
            self._write_output(prompt)
        except Exception as e:
            import traceback
            self._write_output("❌ Body Prompt エラー:\n" + "".join(traceback.format_exception_only(type(e), e)).strip())
