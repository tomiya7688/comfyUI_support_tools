from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.image_to_image_request import ImageToImageRequest
from ..backend.model_choice_classification import (
    classify_base_model_choice,
    describe_model_classification,
)
from ..backend.prompt_lora_compatibility import validate_prompt_loras
from src.comfyui_support_tools.shared.contracts.feature_settings import FeatureSettings

FEATURE_ID = "generation.random_img2img"
PRESET_KEYS = (
    "input_dir", "output_dir", "tagger_kind", "api_interrogate", "api_img2img",
    "threshold", "character_threshold", "additional", "manual_prompt", "exclude",
    "negative", "steps", "cfg", "width", "height", "denoise", "sampler",
    "checkpoint", "vae_name", "loops",
)

# {
#   責務: [settings_from_preset: 保存済みpresetの平坦なkeyから次のFeatureSettingsを作る]
#   処理: [各設定keyを保存値で置き換え, 欠けたkeyは現在値を残し, use_taggerは欠けた場合にTrueとする]
#   引数: [preset_values: presetから読み込んだ平坦なmapping, current: 現在のFeatureSettings値mapping]
#   戻り値: [FeatureSettings: 読込後の設定値]
# }
def settings_from_preset(preset_values, current):
    values = {key: preset_values[key] if key in preset_values else current[key] for key in PRESET_KEYS}
    values["use_tagger"] = preset_values.get("use_tagger", True)
    return FeatureSettings(FEATURE_ID, values)

# {
# 責務: [ RandomImg2ImgTab: ランダム選択したプロンプトからimg2imgを実行するタブを管理する ]
# フィールド: [ stop_event: 停止要求のイベント, model_choices: モデル候補, tagger_presets: タガー既定値, preset_store: プリセット保存先, model_classification_text: モデル系統の表示文 ]
# 処理: [ 1: 画面部品を配置する, 2: モデル候補を更新する, 3: プロンプトを組み立ててimg2imgを実行する, 4: 実行を停止する ]
# }
class RandomImg2ImgTab(ttk.Frame):
    DEFAULT_INPUT_DIR = USER_PATHS["random_img2img_input_dir"]

    # {
    #   責務: [__init__: Random Img2Imgタブの初期状態とUIを構築する]
    #   処理: [1: backend設定profileから既定値を受け取る, 2: 入力状態とUIを初期化する]
    #   引数: [self: RandomImg2ImgTab instance, master: 親Tk widget]
    #   戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.stop_event=threading.Event()
        self._active_backend=None
        self.profile = image_to_image_profile()
        self.tagger_presets = dict(self.profile.tagger_presets)
        self.model_choices = {"checkpoints": [], "unets": [], "loras": [], "vaes": []}
        self.preset_store=PresetStore("random_img2img"); self.preset_name=tk.StringVar()
        self.input_dir=tk.StringVar(value=self.DEFAULT_INPUT_DIR); self.output_dir=tk.StringVar(value=str(self.profile.output_dir))
        default_tagger=self.profile.default_tagger_name
        self.tagger_kind=tk.StringVar(value=default_tagger)
        self.use_tagger=tk.BooleanVar(value=True)
        self.api_interrogate=tk.StringVar(value=self.profile.default_tagger_url)
        self.api_img2img=tk.StringVar(value=self.profile.api_url)
        self.threshold=tk.StringVar(value="0.35"); self.character_threshold=tk.StringVar(value="0.85"); self.additional=tk.StringVar(value="best quality"); self.manual_prompt=tk.StringVar()
        self.exclude=tk.StringVar(value="worst quality, low quality, normal quality, lowres, blurry, jpeg artifacts, bad anatomy, bad hands, extra fingers, missing fingers, poorly drawn hands, bad feet, missing arms, missing legs, extra limbs, fused fingers, deformed hands, text, error, signature, watermark, username, artist name, long neck, extra eyes, disfigured, mutation, mutated, ugly, extra arms, bad proportions, missing body parts, malformed limbs, poorly drawn face, poorly drawn eyes, cross-eye, wrong fingers, animal ears, virtual youtuber, animal face, beast face, monster girl, wrong proportions, deformed, furry, halo, kemomimi, realistic, futanari, censored, sfw")
        self.negative=tk.StringVar(value="(worst quality, low quality:1.4), (normal quality:1.1), lowres, blurry, jpeg artifacts, bad anatomy, bad hands, extra fingers, missing fingers, poorly drawn hands, bad feet, missing arms, missing legs, extra limbs, fused fingers, deformed hands, text, error, signature, watermark, username, artist name, long neck, extra limbs, extra eyes, disfigured, mutation, mutated, ugly, extra arms, bad proportions, missing body parts, malformed limbs, poorly drawn face, poorly drawn eyes, cross-eye, wrong fingers,animal ears,animal face,beast face,monster girl,wrong proportions,deformed,furry,text,halo, kemomimi,realistic,futanari")
        self.steps=tk.StringVar(value="25"); self.cfg=tk.StringVar(value="6.5"); self.width=tk.StringVar(value="960"); self.height=tk.StringVar(value="1280"); self.denoise=tk.StringVar(value="0.75"); self.sampler=tk.StringVar(value="Euler a"); self.checkpoint=tk.StringVar(value=self.profile.default_checkpoint); self.vae_name=tk.StringVar(); self.loops=tk.StringVar(value="100000")
        LabeledPathRow(self,"INPUT_DIR",self.input_dir,mode="dir").pack(fill="x",pady=2); LabeledPathRow(self,"OUTPUT_DIR",self.output_dir,mode="dir").pack(fill="x",pady=2)
        tagger_row=ttk.Frame(self); tagger_row.pack(fill="x",pady=2); ttk.Checkbutton(tagger_row,text="Taggerで入力画像からタグを取得",variable=self.use_tagger).pack(side="left"); ttk.Label(tagger_row,text="TAGGER",width=12).pack(side="left"); tagger_combo=ttk.Combobox(tagger_row,textvariable=self.tagger_kind,values=list(self.tagger_presets),state="readonly",width=24); tagger_combo.pack(side="left"); tagger_combo.bind("<<ComboboxSelected>>",self._apply_tagger_preset); ttk.Button(tagger_row,text="PixAI API起動",command=self.start_pixai_api).pack(side="left",padx=(12,4)); ttk.Button(tagger_row,text="PixAI API停止",command=self.stop_pixai_api).pack(side="left",padx=4)
        for label,var in [("API_INTERROGATE",self.api_interrogate),("API_IMG2IMG",self.api_img2img),("手動プロンプト（Taggerなし時）",self.manual_prompt),("ADDITIONAL_TAGS",self.additional)]:
            r=ttk.Frame(self); r.pack(fill="x",pady=2); ttk.Label(r,text=label,width=22).pack(side="left"); ttk.Entry(r,textvariable=var).pack(side="left",fill="x",expand=True)
        grid=ttk.Frame(self); grid.pack(fill="x",pady=4)
        for i,(label,var) in enumerate([("THRESHOLD",self.threshold),("CHAR_THRESHOLD",self.character_threshold),("STEPS",self.steps),("CFG",self.cfg),("WIDTH",self.width),("HEIGHT",self.height),("DENOISE",self.denoise),("SAMPLER",self.sampler),("CHECKPOINT",self.checkpoint),("VAE",self.vae_name),("LOOPS",self.loops)]):
            r,c=divmod(i,3); ttk.Label(grid,text=label).grid(row=r,column=c*2,sticky="w")
            widget = ttk.Combobox(grid,textvariable=var,width=20) if label in {"SAMPLER","CHECKPOINT","VAE"} else ttk.Entry(grid,textvariable=var,width=20)
            widget.grid(row=r,column=c*2+1,sticky="we",padx=3)
            if label == "SAMPLER": self.sampler_combo = widget
            if label == "CHECKPOINT": self.checkpoint_combo = widget
            if label == "VAE": self.vae_combo = widget
        self.model_classification_text = tk.StringVar(value="モデルを選ぶと系統判定と根拠を表示します。")
        ttk.Label(grid, textvariable=self.model_classification_text, wraplength=900).grid(
            row=4, column=0, columnspan=6, sticky="w", padx=3, pady=(2, 4)
        )
        self.checkpoint.trace_add("write", self._update_model_classification)
        btn=ttk.Frame(self); btn.pack(fill="x"); ttk.Button(btn,text="開始",command=self.start).pack(side="left",padx=4); ttk.Button(btn,text="停止",command=self.stop).pack(side="left",padx=4); ttk.Button(btn,text="モデル候補更新",command=self.refresh_backend_choices).pack(side="left",padx=12); ttk.Label(btn,text="preset").pack(side="left",padx=(16,4)); self.preset_combo=ttk.Combobox(btn,textvariable=self.preset_name,width=18); self.preset_combo.pack(side="left"); ttk.Button(btn,text="保存",command=self.save_preset).pack(side="left",padx=4); ttk.Button(btn,text="読込",command=self.load_preset).pack(side="left",padx=4)
        self.logbox=LogBox(self); self.logbox.pack(fill="both",expand=True)
        self.logbox.log("※ 生成中にAPIエラーが出てもGUIは継続します。")
        if self.profile.usage_note:
            self.logbox.log(self.profile.usage_note)
        self._load_local_backend_choices()
        self._refresh_preset_choices()

    # {
    #   責務: [_setting_variables: 設定keyとTk variableの対応をpreset順に返す]
    #   処理: [PRESET_KEYSと同じ順にTk variableを並べ, 最後にuse_tagger variableを加える]
    #   引数: [self: RandomImg2ImgTab instance]
    #   戻り値: [dict: 設定keyからTk variableへの対応]
    # }
    def _setting_variables(self):
        return {
            "input_dir": self.input_dir, "output_dir": self.output_dir,
            "tagger_kind": self.tagger_kind, "api_interrogate": self.api_interrogate,
            "api_img2img": self.api_img2img, "threshold": self.threshold,
            "character_threshold": self.character_threshold, "additional": self.additional,
            "manual_prompt": self.manual_prompt, "exclude": self.exclude,
            "negative": self.negative, "steps": self.steps, "cfg": self.cfg,
            "width": self.width, "height": self.height, "denoise": self.denoise,
            "sampler": self.sampler, "checkpoint": self.checkpoint,
            "vae_name": self.vae_name, "loops": self.loops,
            "use_tagger": self.use_tagger,
        }

    # {
    #   責務: [settings: 現在のTk variable値からGUI非依存のFeatureSettingsを作る]
    #   処理: [設定variableを読み取り, feature ID付きの平坦な値mappingへまとめる]
    #   引数: [self: RandomImg2ImgTab instance]
    #   戻り値: [FeatureSettings: 現在のGUI設定snapshot]
    # }
    def settings(self):
        return FeatureSettings(FEATURE_ID, {key: variable.get() for key, variable in self._setting_variables().items()})

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            path=self.preset_store.save(self.preset_name.get(),self.settings().to_dict()["values"]); self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error: self.logbox.log(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            values=self.preset_store.load(self.preset_name.get())
            loaded=settings_from_preset(values, self.settings().values)
            for key,variable in self._setting_variables().items():
                variable.set(loaded.values[key])
            self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    #   責務: [_apply_tagger_preset: 選択されたTaggerのAPI URLを入力欄に反映する]
    #   引数: [self: RandomImg2ImgTab instance, _event: TkイベントまたはNone]
    #   戻り値: []
    # }
    # {
    # 責務: [ _apply_tagger_preset: 選択中のタガー種別に応じた既定値を反映する ]
    # 処理: [ 1: 選択中のタガー種別を取得する, 2: 対応する既定値を設定する ]
    # 引数: [ _event: イベント（省略可） ]
    # 戻り値: [  ]
    # }
    def _apply_tagger_preset(self, _event=None):
        self.api_interrogate.set(self.tagger_presets[self.tagger_kind.get()])

    # {
    # 責務: [ start_pixai_api: PixAIタグ付けAPIの起動を依頼する ]
    # 処理: [ 1: API起動処理をログ付きで呼び出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start_pixai_api(self):
        _safe_thread(self.logbox, PIXAI_TAGGER_SERVER.start, self.logbox.log)

    # {
    # 責務: [ stop_pixai_api: PixAIタグ付けAPIの停止を依頼する ]
    # 処理: [ 1: API停止処理をログ付きで呼び出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop_pixai_api(self):
        _safe_thread(self.logbox, PIXAI_TAGGER_SERVER.stop, self.logbox.log)

    # {
    # 責務: [ _apply_backend_choices: バックエンドから得たモデル候補を画面へ反映する ]
    # 処理: [ 1: 候補を種類ごとに整える, 2: チェックポイント欄の候補を更新する ]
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
        self.checkpoint_combo.configure(values=base_model_choices(choices))
        self._update_model_classification()
        self.sampler_combo.configure(values=choices["samplers"])
        self.vae_combo.configure(values=choices.get("vaes", []))

    # {
    # 責務: [ _update_model_classification: 選択中モデルの系統判定を表示へ反映する ]
    # 処理: [ 1: 選択中モデルを取得する, 2: 未選択なら案内を出す, 3: 系統を判定して表示する ]
    # 引数: [ _args: 変数変更時の引数 ]
    # 戻り値: [  ]
    # }
    def _update_model_classification(self, *_args):
        selected = self.checkpoint.get().strip()
        if not selected:
            self.model_classification_text.set("モデルを選ぶと系統判定と根拠を表示します。")
            return
        classification = classify_base_model_choice(selected, self.model_choices)
        self.model_classification_text.set(describe_model_classification(classification))

    # {
    # 責務: [ _load_local_backend_choices: ローカルのフォルダから候補を読み込む ]
    # 処理: [ 1: APIへ問い合わせず候補を読み込む, 2: 候補を画面へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _load_local_backend_choices(self):
        choices, _ = load_backend_choices(query_api=False)
        self._apply_backend_choices(choices)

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
            choices, warnings = load_backend_choices(self.api_img2img.get(), query_api=True)
            self.after(0, lambda: self._finish_backend_refresh(choices, warnings))
        threading.Thread(target=worker, daemon=True).start()
        self.logbox.log("🔄 モデル候補をフォルダとAPIから更新中...")

    # {
    # 責務: [ _finish_backend_refresh: 候補取得の完了時に画面へ反映する ]
    # 処理: [ 1: モデル候補を画面へ反映する, 2: 件数と警告をログへ出す ]
    # 引数: [ choices: 取得した候補, warnings: 取得時の警告一覧 ]
    # 戻り値: [  ]
    # }
    def _finish_backend_refresh(self, choices, warnings):
        self._apply_backend_choices(choices)
        self.logbox.log(
            f"✅ 候補更新: checkpoint {len(choices['checkpoints'])} / "
            f"UNet {len(choices.get('unets', []))} / LoRA {len(choices.get('loras', []))} / "
            f"sampler {len(choices['samplers'])}"
        )
        for warning in warnings:
            self.logbox.log(f"⚠️ API候補: {warning}")

    # {
    # 責務: [ _split: カンマ区切りの文字列を空要素を除いた一覧にする ]
    # 処理: [ 1: カンマで分割する, 2: 前後の空白を除く, 3: 空要素を除く ]
    # 引数: [ s: カンマ区切りの文字列 ]
    # 戻り値: [ items: 一覧 ]
    # }
    @staticmethod
    def _split(s): return [x.strip() for x in s.split(",") if x.strip()]
    # {
    # 責務: [ _compose_prompt: 追加語・手動入力・タグを結合してプロンプトを作る ]
    # 処理: [ 1: 追加語を先頭に置く, 2: 手動入力があれば加える, 3: タグを末尾に加える, 4: カンマで結合する ]
    # 引数: [ additional: 先頭に加える語の一覧, manual_prompt: 手動入力の文字列, tags: 末尾に加えるタグの一覧 ]
    # 戻り値: [ prompt: 結合したプロンプト ]
    # }
    @staticmethod
    def _compose_prompt(additional, manual_prompt, tags):
        return ", ".join([*additional, *( [manual_prompt.strip()] if manual_prompt.strip() else []), *tags])
    # {
    # 責務: [ start: img2img処理を停止イベントを解除して開始する ]
    # 処理: [ 1: 停止イベントを解除する, 2: 処理をログ付きで別スレッドへ渡す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self): self.stop_event.clear(); _safe_thread(self.logbox,self.run,self.settings())
    # {
    # 責務: [ stop: img2img処理へ停止を要求する ]
    # 処理: [ 1: 停止イベントを設定する, 2: 対応していればバックエンドへ中断を要求する, 3: 停止要求をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop(self):
        self.stop_event.set()
        backend=self._active_backend
        if backend is not None and backend.capabilities.supports("interrupt"):
            _safe_thread(self.logbox,backend.interrupt)
        self.logbox.log("停止要求を送信しました")
    # {
    #   責務: [run: 画像を選び, Tagger結果と設定からImg2Img要求を実行する]
    #   処理: [開始時に取得したsettings snapshotを使い, 入力画像ごとに共通adapterを生成し, backend非依存requestを渡す]
    #   引数: [self: RandomImg2ImgTab instance, settings: 開始時に作成したFeatureSettings snapshot]
    #   戻り値: []
    # }
    def run(self, settings):
        import base64, secrets, requests
        v = settings.values
        root=Path(v["input_dir"].strip()); out=Path(v["output_dir"].strip()); out.mkdir(parents=True,exist_ok=True)
        images=[p for p in root.rglob("*") if p.suffix.lower() in [".png",".jpg",".jpeg",".webp"]]
        if not images: self.logbox.log(f"画像が見つかりません: {root}"); return
        add=self._split(v["additional"]); exc=set(self._split(v["exclude"]))
        self.logbox.log(f"Found {len(images)} image(s)")
        try:
            backend = create_configured_image_generation_backend(
                v["api_img2img"],
                10000,
            )
            backend.capabilities.require("img2img")
        except Exception as error:
            self.logbox.log(f"❌ 画像生成バックエンドを利用できません: {error}")
            return
        for i in range(int(v["loops"])):
            if self.stop_event.is_set(): break
            try:
                img=secrets.choice(images); self.logbox.log(f"[{i+1}] {img.name}")
                b64=base64.b64encode(img.read_bytes()).decode("utf-8")
                tags=[]
                if v["use_tagger"]:
                    tagger_url=v["api_interrogate"].rstrip("/"); tagger_payload={"image":b64,"threshold":float(v["threshold"])}
                    if "/pixai/v1/" in tagger_url: tagger_payload.update({"model":PIXAI_TAGGER_MODEL,"character_threshold":float(v["character_threshold"])})
                    res=requests.post(tagger_url,json=tagger_payload,timeout=300); res.raise_for_status()
                    tags=[t for t in extract_tagger_tags(res.json()) if t not in exc and t.replace(" ","_") not in exc]
                prompt=self._compose_prompt(add, v["manual_prompt"], tags)
                if not prompt: raise ValueError("Taggerをオフにする場合は手動プロンプトまたは追加タグを入力してください")
                self.logbox.log(f"Prompt: {prompt}")
                validate_prompt_loras(prompt, v["checkpoint"], self.model_choices, self.logbox.log)
                backend = create_configured_image_generation_backend(
                    v["api_img2img"],
                    10000,
                )
                backend.capabilities.require("img2img")
                self._active_backend=backend
                try:
                    image_bytes = backend.generate_from_image(
                        ImageToImageRequest(
                        image_path=img,
                        prompt=prompt,
                        negative=v["negative"],
                        checkpoint=v["checkpoint"],
                        steps=int(v["steps"]),
                        cfg=float(v["cfg"]),
                        sampler=v["sampler"],
                        denoise=float(v["denoise"]),
                        width=int(v["width"]),
                        height=int(v["height"]),
                        vae_name=v["vae_name"],
                        ),
                        stop_event=self.stop_event,
                    )
                finally:
                    if self._active_backend is backend:
                        self._active_backend=None
                if image_bytes:
                    op=out/f"image_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.png"; op.write_bytes(image_bytes); self.logbox.log(f"✅ {op}")
                for _ in range(150):
                    if self.stop_event.is_set(): break
                    time.sleep(0.2)
            except Exception as e: self.logbox.log(f"❌ Error: {e}")
        self.logbox.log("終了")
