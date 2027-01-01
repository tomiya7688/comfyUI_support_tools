from ..context import *
from ..context import _safe_thread
from ..services import *
from ..backend.body_prompt_generator import build_body_prompt
from comfyui_support_tools.shared.contracts.body_prompt_settings import BodyPromptSettings
from ..widgets.preset_store import PresetStore

# {
# 責務: [ BodyPromptTab: 体型情報からbodyプロンプトを作るタブを管理する ]
# フィールド: [ vars: 入力項目名ごとのStringVar, preset_store: プリセット保存先, preset_name: 選択中プリセット名, preset_combo: プリセット選択欄, output: 結果表示欄 ]
# 処理: [ 1: 入力欄を配置する, 2: プリセットを保存と読込する, 3: プロンプトを生成して表示する ]
# }
class BodyPromptTab(ttk.Frame):
    """body_prompt_gui.py を統合版向けに移植したタブ。

    元ファイルは import すると単体 GUI の mainloop が走るため、
    ここでは処理だけを安全に移植しています。
    """
    FIELDS = ["height", "weight", "bust", "waist", "hips", "cup", "age"]

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力項目の変数を作る, 3: プリセット保存先を用意する, 4: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.vars = {name: tk.StringVar(value="") for name in self.FIELDS}
        self.preset_store = PresetStore("body_prompt")
        self.preset_name = tk.StringVar()
        self._build()

    # {
    # 責務: [ _build: 入力欄・プリセット欄・出力欄を配置する ]
    # 処理: [ 1: 入力フォームを作る, 2: 項目ごとの入力欄を配置する, 3: プリセット欄と出力欄を配置する ]
    # 引数: []
    # 戻り値: []
    # }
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

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: []
    # 戻り値: []
    # }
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

    # {
    # 責務: [ save_preset: 現在の入力値をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する, 4: 結果を出力欄へ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem)
            self._refresh_preset_choices()
            self._write_output(f"プリセットを保存しました: {path}")
        except Exception as error:
            self._write_output(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを入力欄へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 各入力欄へ反映する, 3: 結果を出力欄へ出す ]
    # 引数: []
    # 戻り値: []
    # }
    def load_preset(self):
        try:
            s = BodyPromptSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            for field in self.FIELDS:
                self.vars[field].set(getattr(s, field))
            self._write_output("プリセットを読み込みました")
        except Exception as error:
            self._write_output(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ _write_output: 出力欄へテキストを表示する ]
    # 処理: [ 1: 出力欄を編集可能にする, 2: 既存の内容を消す, 3: 新しいテキストを入れて末尾へ移動する ]
    # 引数: [ text: 表示する文字列 ]
    # 戻り値: []
    # }
    def _write_output(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.insert(tk.END, text)
        self.output.see("end")

    # {
    # 責務: [ process_safe: bodyプロンプトを生成し、失敗を出力欄へ表示する ]
    # 処理: [ 1: 設定からプロンプトを生成する, 2: 出力欄へ表示する, 3: 例外時はエラー内容を表示する ]
    # 引数: []
    # 戻り値: []
    # }
    def process_safe(self):
        try:
            prompt = build_body_prompt(self.settings())
            self._write_output(prompt)
        except Exception as e:
            import traceback
            self._write_output("❌ Body Prompt エラー:\n" + "".join(traceback.format_exception_only(type(e), e)).strip())
