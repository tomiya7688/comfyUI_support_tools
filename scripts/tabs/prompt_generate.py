from __future__ import annotations

from ..context import *
from ..context import _safe_thread, _unique_choices
from ..backend.model_choice_classification import (
    classify_base_model_choice,
    describe_model_classification,
)
from ..backend.prompt_lora_compatibility import (
    assess_prompt_loras,
    format_prompt_lora_findings,
)
from ..services import *
from ..backend.prompt_generate_settings import preset_values_from_settings, settings_from_preset
from ..widgets.preset_store import PresetStore
from src.comfyui_support_tools.shared.contracts.feature_settings import FeatureSettings


# {
#   責務: [_readable_or_none: Tk変数の値を読み、読めない時はNoneを返す]
#   処理: [variable.get()を試し、Tkの変換エラーならNoneにする]
#   引数: [variable: 読むTk変数]
#   戻り値: [object | None: 読めた値。読めない時はNone]
# }
def _readable_or_none(variable):
    try:
        return variable.get()
    except tk.TclError:
        return None


# {
# 責務: [ PromptGenerateTab: wildcardからプロンプトを生成するタブを管理する ]
# フィールド: [ wildcard_root: wildcardルート, output_dir: 出力先, api_url: バックエンドURL, prompt: プロンプト入力欄, negative: 除外プロンプト入力欄, comfy_flow: ワークフロー, model_choices: モデル候補, preset_store: プリセット保存先 ]
# 処理: [ 1: 画面部品を配置する, 2: wildcardからプロンプトを生成する, 3: モデル候補とLoRA適合性を表示する, 4: プリセットを保存・読込する ]
# }
class PromptGenerateTab(ttk.Frame):
    """手入力プロンプトを現在の生成バックエンドへ送る。"""

    # {
    #   責務: [settings_id: Prompt生成機能の安定した設定識別子を定義する]
    #   処理: [tab class名の変更に依存しないgeneration設定の保存先を指定する]
    # }
    settings_id = "generation.prompt_generate"

    # {
    #   責務: [__init__: Prompt Generateタブの状態を初期化し, 選択backendの機能宣言を取得する]
    #   処理: [generation catalogからcapabilityを取得し, 入力変数とUIを構築する]
    #   引数: [self: PromptGenerateTab instance, master: 親Tk widget]
    #   戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.backend_capabilities = create_configured_generation_backend_catalog().capabilities
        self.generator = EmbeddedRandomImage()
        self.generator._log = self._log_from_worker
        self.wildcard_root = tk.StringVar(value=str(WILDCARDS_DIR))
        self.output_dir = tk.StringVar(value=self.generator.output_dir)
        self.api_url = tk.StringVar(value=self.generator.api_url)
        self.width = tk.IntVar(value=self.generator.width)
        self.height = tk.IntVar(value=self.generator.height)
        self.steps = tk.IntVar(value=self.generator.steps)
        self.sampler = tk.StringVar(value=self.generator.sampler_index)
        self.checkpoint = tk.StringVar(value=self.generator.sd_model_checkpoint)
        self.vae_name = tk.StringVar(value=getattr(self.generator, "vae_name", ""))
        self.comfy_flow = tk.StringVar(value=self.generator.comfy_flow)
        self.preset_store = PresetStore("prompt_generate")
        self.preset_name = tk.StringVar()
        self.model_choices = {"checkpoints": [], "unets": [], "loras": [], "vaes": []}
        self._build()
        self._load_backend_choices()

    # {
    #   責務: [_build: Prompt Generateの共通UIを構築し, workflow対応時だけフロー欄を表示する]
    #   引数: [self: PromptGenerateTab instance]
    #   戻り値: []
    # }
    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: wildcardルートと出力先の欄を置く, 2: API URLの欄を置く, 3: プロンプト入力枠を置く, 4: モデルと生成の操作欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        LabeledPathRow(self, "wildcard root", self.wildcard_root, mode="dir").pack(fill="x", pady=3)
        LabeledPathRow(self, "出力先", self.output_dir, mode="dir").pack(fill="x", pady=3)
        api_row = ttk.Frame(self)
        api_row.pack(fill="x", pady=3)
        ttk.Label(api_row, text="API URL", width=16).pack(side="left")
        ttk.Entry(api_row, textvariable=self.api_url).pack(side="left", fill="x", expand=True)

        prompt_frame = ttk.LabelFrame(self, text="Prompt（__wildcard__ / <lora:...> / {a|b} 対応）", padding=6)
        prompt_frame.pack(fill="both", expand=True, pady=(6, 3))
        self.prompt = ScrolledText(prompt_frame, height=7, wrap="word")
        self.prompt.pack(fill="both", expand=True)
        negative_frame = ttk.LabelFrame(self, text="Negative prompt", padding=6)
        negative_frame.pack(fill="both", expand=True, pady=3)
        self.negative = ScrolledText(negative_frame, height=4, wrap="word")
        self.negative.pack(fill="both", expand=True)
        lora_frame = ttk.LabelFrame(self, text="LoRA互換性（family-level）", padding=5)
        lora_frame.pack(fill="x", pady=(2, 4))
        self.lora_compatibility_text = tk.StringVar(value="LoRA指定はありません。")
        ttk.Label(lora_frame, textvariable=self.lora_compatibility_text, wraplength=900).pack(anchor="w")
        self.prompt.bind("<KeyRelease>", self._update_lora_compatibility)

        settings = ttk.Frame(self)
        settings.pack(fill="x", pady=4)
        for index, (label, variable) in enumerate((("幅", self.width), ("高さ", self.height), ("steps", self.steps))):
            ttk.Label(settings, text=label).grid(row=0, column=index * 2, sticky="w", padx=(0, 4))
            ttk.Entry(settings, textvariable=variable, width=8).grid(row=0, column=index * 2 + 1, sticky="w", padx=(0, 10))
        ttk.Label(settings, text="sampler").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.sampler_combo = ttk.Combobox(settings, textvariable=self.sampler, width=22)
        self.sampler_combo.grid(row=1, column=1, sticky="w", pady=(4, 0))
        ttk.Label(settings, text="checkpoint / UNet").grid(row=1, column=2, sticky="w", pady=(4, 0))
        self.checkpoint_combo = ttk.Combobox(settings, textvariable=self.checkpoint, width=42)
        self.checkpoint_combo.grid(row=1, column=3, columnspan=3, sticky="we", pady=(4, 0))
        ttk.Label(settings, text="VAE（任意）").grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.vae_combo = ttk.Combobox(settings, textvariable=self.vae_name, width=42)
        self.vae_combo.grid(row=2, column=1, columnspan=5, sticky="we", pady=(4, 0))
        self.model_classification_text = tk.StringVar(value="モデルを選ぶと系統判定と根拠を表示します。")
        ttk.Label(settings, textvariable=self.model_classification_text, wraplength=900).grid(
            row=4, column=0, columnspan=6, sticky="w", pady=(2, 0)
        )
        self.checkpoint.trace_add("write", self._update_model_classification)
        if self.backend_capabilities.supports("workflow"):
            ttk.Label(settings, text="Comfyフロー").grid(row=3, column=0, sticky="w", pady=(4, 0))
            self.flow_combo = ttk.Combobox(settings, textvariable=self.comfy_flow, width=42)
            self.flow_combo.grid(row=3, column=1, columnspan=5, sticky="we", pady=(4, 0))
            self.flow_combo.bind("<<ComboboxSelected>>", lambda _event: self._apply_flow_checkpoint_choices())

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="1枚生成", command=self.start).pack(side="left")
        ttk.Button(buttons, text="モデル候補更新", command=self.refresh_backend_choices).pack(side="left", padx=4)
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self._refresh_preset_choices()

    # {
    # 責務: [ _log_from_worker: ワーカースレッドからのメッセージを画面のログへ渡す ]
    # 処理: [ 1: 表示処理を画面スレッドへ予約する ]
    # 引数: [ message: 表示するメッセージ ]
    # 戻り値: [  ]
    # }
    def _log_from_worker(self, message):
        self.after(0, lambda: self.logbox.log(str(message)))

    # {
    # 責務: [ _prompt_text: プロンプト入力欄の全文を取得する ]
    # 処理: [ 1: 入力欄の全文を読む ]
    # 引数: [  ]
    # 戻り値: [ text: プロンプト全文 ]
    # }
    def _prompt_text(self):
        return self.prompt.get("1.0", "end-1c")

    # {
    # 責務: [ _negative_text: 除外プロンプト入力欄の全文を取得する ]
    # 処理: [ 1: 入力欄の全文を読む ]
    # 引数: [  ]
    # 戻り値: [ text: 除外プロンプト全文 ]
    # }
    def _negative_text(self):
        return self.negative.get("1.0", "end-1c")

    # {
    # 責務: [ _set_text: テキスト部品の全文を置き換える ]
    # 処理: [ 1: 既存の内容を消す, 2: 新しい値を入れる ]
    # 引数: [ widget: テキスト部品, value: 設定する文字列 ]
    # 戻り値: [  ]
    # }
    def _set_text(self, widget, value):
        widget.delete("1.0", "end")
        widget.insert("1.0", value)

    # {
    #   責務: [_workflow_value: backend capabilityに応じてworkflow設定値を返す]
    #   引数: [self: PromptGenerateTab instance]
    #   戻り値: [str: 対応backendのworkflow名, 非対応backendでは空文字列]
    # }
    # {
    # 責務: [ _workflow_value: 対応中のバックエンドに応じてワークフローの値を返す ]
    # 処理: [ 1: ワークフロー機能の対応を確認する, 2: 非対応なら空を返す, 3: 対応時は入力値を整える ]
    # 引数: [  ]
    # 戻り値: [ workflow: ワークフローの値 ]
    # }
    def _workflow_value(self):
        if not self.backend_capabilities.supports("workflow"):
            return ""
        return self.comfy_flow.get().strip()

    # {
    #   責務: [_setting_variables: 設定keyとTk variableの対応をpreset順に返す]
    #   処理: [Tk variableで管理する設定keyを並べ, 本文widgetの値はsettingsで別途読む]
    #   引数: [self: PromptGenerateTab instance]
    #   戻り値: [dict: 設定keyからTk variableへの対応]
    # }
    def _setting_variables(self):
        return {
            "wildcard_root": self.wildcard_root, "output_dir": self.output_dir, "api_url": self.api_url,
            "width": self.width, "height": self.height, "steps": self.steps,
            "sampler": self.sampler, "checkpoint": self.checkpoint, "vae_name": self.vae_name,
            "comfy_flow": self.comfy_flow,
        }

    # {
    #   責務: [settings: 現在のGUI値からGUI非依存のPrompt Generate設定snapshotを作る]
    #   処理: [Tk variableと本文widgetを読み取り, workflowはcapability適合値のみ含めてFeatureSettingsにまとめる]
    #   引数: [self: PromptGenerateTab instance]
    #   戻り値: [FeatureSettings: 現在のPrompt Generate設定snapshot]
    # }
    def settings(self):
        values = {key: variable.get() for key, variable in self._setting_variables().items()}
        values["comfy_flow"] = self._workflow_value()
        values["prompt"] = self._prompt_text()
        values["negative"] = self._negative_text()
        return FeatureSettings(self.settings_id, values)

    # {
    #   責務: [_model_catalog_snapshot: 現在のモデル候補を実行開始時点の独立したmappingとして返す]
    #   処理: [checkpoint, unet, lora, vaeの候補listを複製し, 実行中のGUI更新から切り離す]
    #   引数: [self: PromptGenerateTab instance]
    #   戻り値: [dict: 生成backendへ渡すmodel_catalog]
    # }
    def _model_catalog_snapshot(self):
        return {
            key: list(self.model_choices.get(key, []))
            for key in ("checkpoints", "unets", "loras", "vaes")
        }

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
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する, 4: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), preset_values_from_settings(self.settings()))
            self.preset_name.set(path.stem)
            self._refresh_preset_choices()
            self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error:
            self.logbox.log(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 現在値と合わせて設定を組み立てる, 3: 画面へ反映する, 4: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            values = self.preset_store.load(self.preset_name.get())
            current = {key: _readable_or_none(var) for key, var in self._setting_variables().items()}
            current["comfy_flow"] = self.comfy_flow.get()
            current["prompt"] = self._prompt_text()
            current["negative"] = self._negative_text()
            loaded = settings_from_preset(values, current)
            for key, variable in self._setting_variables().items():
                if loaded.values[key] is not None:
                    variable.set(loaded.values[key])
            self._set_text(self.prompt, loaded.values["prompt"])
            self._set_text(self.negative, loaded.values["negative"])
            self._apply_flow_checkpoint_choices()
            self._update_lora_compatibility()
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ _load_backend_choices: ローカルのフォルダからモデル候補を読み込む ]
    # 処理: [ 1: APIへ問い合わせず候補を読み込む, 2: 候補を画面へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _load_backend_choices(self):
        choices, _ = load_backend_choices(query_api=False)
        self._apply_backend_choices(choices)

    # {
    # 責務: [ _apply_backend_choices: バックエンドから得たモデル候補を画面へ反映する ]
    # 処理: [ 1: 候補を種類ごとに整える, 2: サンプラーとチェックポイントの候補を更新する ]
    # 引数: [ choices: バックエンドの候補一覧 ]
    # 戻り値: [  ]
    # }
    def _apply_backend_choices(self, choices):
        self.model_choices = {
            "checkpoints": list(choices.get("checkpoints", [])),
            "unets": list(choices.get("unets", [])),
            "loras": list(choices.get("loras", [])),
            "vaes": list(choices.get("vaes", [])),
        }
        self.sampler_combo.configure(values=choices["samplers"])
        self.checkpoint_combo.configure(values=base_model_choices(choices))
        self.vae_combo.configure(values=choices.get("vaes", []))
        self._update_model_classification()
        self._update_lora_compatibility()
        if hasattr(self, "flow_combo"):
            self.flow_combo.configure(values=choices.get("flows", []))
            self._apply_flow_checkpoint_choices()

    # {
    # 責務: [ _apply_flow_checkpoint_choices: ワークフローに応じたチェックポイント候補を追加する ]
    # 処理: [ 1: ワークフロー欄の存在を確認する, 2: ワークフローからの候補を取得する, 3: 候補を重複なしで追加する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _apply_flow_checkpoint_choices(self):
        if not hasattr(self, "flow_combo"):
            return
        choices = flow_checkpoint_choices(self.comfy_flow.get())
        if choices:
            self.checkpoint_combo.configure(values=_unique_choices(choices + list(self.checkpoint_combo.cget("values"))))

    # {
    # 責務: [ _update_model_classification: 選択中モデルの系統判定を表示へ反映する ]
    # 処理: [ 1: 選択中モデルを取得する, 2: 未選択なら案内を出し、LoRA適合性を更新する, 3: 系統を判定して表示する ]
    # 引数: [ _args: 変数変更時の引数 ]
    # 戻り値: [  ]
    # }
    def _update_model_classification(self, *_args):
        selected = self.checkpoint.get().strip()
        if not selected:
            self.model_classification_text.set("モデルを選ぶと系統判定と根拠を表示します。")
            self._update_lora_compatibility()
            return
        classification = classify_base_model_choice(selected, self.model_choices)
        self.model_classification_text.set(describe_model_classification(classification))
        self._update_lora_compatibility()

    # {
    # 責務: [ _update_lora_compatibility: プロンプト内のLoRAとモデルの適合性を表示する ]
    # 処理: [ 1: プロンプトとモデルを取得する, 2: LoRAの適合性を判定する, 3: 結果を表示する ]
    # 引数: [ _event: イベント（省略可） ]
    # 戻り値: [  ]
    # }
    def _update_lora_compatibility(self, _event=None):
        findings = assess_prompt_loras(
            self._prompt_text(), self.checkpoint.get(), self.model_choices
        )
        self.lora_compatibility_text.set(format_prompt_lora_findings(findings))

    # {
    # 責務: [ refresh_backend_choices: モデル候補の更新を別スレッドで開始する ]
    # 処理: [ 1: 候補取得をスレッドで実行する, 2: 完了時に画面へ反映する, 3: 開始をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def refresh_backend_choices(self):
        # {
        # 責務: [ worker: バックエンドから候補を取得し、画面反映を予約する ]
        # 処理: [ 1: 候補をAPIから取得する, 2: 画面反映を次の処理へ予約する ]
        # 引数: [  ]
        # 戻り値: [  ]
        # }
        def worker():
            choices, warnings = load_backend_choices(self.api_url.get(), query_api=True)
            self.after(0, lambda: self._finish_backend_refresh(choices, warnings))
        threading.Thread(target=worker, daemon=True).start()
        self.logbox.log("モデル候補を更新中...")

    # {
    # 責務: [ _finish_backend_refresh: 候補取得の完了時に画面へ反映する ]
    # 処理: [ 1: モデル候補を画面へ反映する, 2: 件数と警告をログへ出す ]
    # 引数: [ choices: 取得した候補, warnings: 取得時の警告一覧 ]
    # 戻り値: [  ]
    # }
    def _finish_backend_refresh(self, choices, warnings):
        self._apply_backend_choices(choices)
        self.logbox.log(
            f"候補更新: checkpoint {len(choices['checkpoints'])} / "
            f"UNet {len(choices.get('unets', []))} / LoRA {len(choices.get('loras', []))} / "
            f"sampler {len(choices['samplers'])}"
        )
        for warning in warnings:
            self.logbox.log(f"API候補: {warning}")

    # {
    #   責務: [start: 生成開始時点のGUI設定とモデル候補をsnapshotとして固定し, 生成threadへ渡す]
    #   処理: [settings snapshotとmodel_catalog複製を作成し, 失敗時はlogへ表示して生成を開始しない]
    #   引数: [self: PromptGenerateTab instance]
    #   戻り値: []
    #   副作用: [GUI値の読取り失敗時にlogboxへ記録する]
    # }
    def start(self):
        try:
            settings = self.settings()
            model_catalog = self._model_catalog_snapshot()
        except Exception as error:
            self.logbox.log(f"❌ 設定の読み取りに失敗しました: {type(error).__name__}: {error}")
            return
        _safe_thread(self.logbox, self.run, settings, model_catalog)

    # {
    #   責務: [run: 開始時のsettings snapshotを使い, 入力Promptを展開してbackend capabilityに適合する設定で画像を1枚生成する]
    #   処理: [snapshotから入力を検証し, generatorへ共通設定とworkflow設定を渡して生成する]
    #   引数: [self: PromptGenerateTab instance, settings: 開始時に作成したFeatureSettings snapshot, model_catalog: 開始時に複製したモデル候補mapping]
    #   戻り値: []
    #   エラー: [ValueError: wildcard rootまたはPromptが不正な場合]
    # }
    def run(self, settings, model_catalog):
        v = settings.values
        root = Path(v["wildcard_root"].strip())
        if not root.is_dir():
            raise ValueError(f"wildcard rootディレクトリが存在しません: {root}")
        source_prompt = v["prompt"].strip()
        if not source_prompt:
            raise ValueError("Promptを入力してください")
        self.generator.root_dir = str(root)
        self.generator.wildcard_root_dir = str(root)
        self.generator.output_dir = v["output_dir"].strip()
        self.generator.api_url = v["api_url"].strip().rstrip("/")
        self.generator.width = v["width"]
        self.generator.height = v["height"]
        self.generator.steps = v["steps"]
        self.generator.sampler_index = v["sampler"]
        self.generator.sd_model_checkpoint = v["checkpoint"]
        self.generator.vae_name = v["vae_name"]
        self.generator.model_catalog = model_catalog
        self.generator.comfy_flow = v["comfy_flow"]
        cache = {}
        prompt = self.generator._expand_text(source_prompt, self.generator.root_dir, wildcard_cache=cache)
        negative = self.generator._expand_text(v["negative"], self.generator.root_dir, wildcard_cache=cache)
        self.logbox.log(f"展開済み prompt: {prompt}")
        self.generator._generate(prompt=prompt, negative=negative, wildcard_cache=cache)
