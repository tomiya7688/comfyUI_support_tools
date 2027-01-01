from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.taggui_controller import TagGUIController
from ..backend.tag_category_splitter import TagCategorySplitter
from ..backend.folder_tagger_tags import (
    average_gif_scores,
    build_excluded_tags,
    filter_tags,
    is_taggable_suffix,
    is_video_path,
    parse_tag_scores,
    split_tags,
)
from comfyui_support_tools.shared.contracts.folder_tagger_settings import (
    DEFAULT_EXCLUDE_TAGS,
    FolderTaggerSettings,
)


# {
# 責務: [ FolderTaggerTab: フォルダ内の画像にタガーでタグを付けるタブを管理する ]
# フィールド: [ stop_event: 停止要求のイベント, worker_thread: 実行中のスレッド, taggui_controller: TagGUIの制御, preset_store: プリセット保存先, input_dir: 画像フォルダ, api_url: タガーAPIのURL, model: 使用モデル ]
# 処理: [ 1: 画面部品を配置する, 2: 画像からタグを推論して出力する, 3: 停止要求を受け付ける ]
# }
class FolderTaggerTab(ttk.Frame):
    TAGGER_PRESETS = {
        "PixAI Tagger": (PIXAI_TAGGER_API_URL, PIXAI_TAGGER_MODEL),
    }
    DEFAULT_OUTPUT = str(WILDCARDS_DIR / "many_prompt_by_artist" / "folder_tags.txt")
    DEFAULT_EXCLUDE = DEFAULT_EXCLUDE_TAGS

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 停止イベントと入力値を用意する, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.stop_event = threading.Event()
        self.worker_thread = None
        self.taggui_controller = TagGUIController()
        self.preset_store = PresetStore("folder_tagger")
        self.preset_name = tk.StringVar()
        self.input_dir = tk.StringVar()
        self.output_file = tk.StringVar(value=self.DEFAULT_OUTPUT)
        default_tagger = "PixAI Tagger"
        default_api_url, default_model = self.TAGGER_PRESETS[default_tagger]
        self.tagger_kind = tk.StringVar(value=default_tagger)
        self.api_url = tk.StringVar(value=default_api_url)
        self.model = tk.StringVar(value=default_model)
        self.threshold = tk.StringVar(value="0.35")
        self.character_threshold = tk.StringVar(value="0.85")
        self.timeout = tk.StringVar(value="300")
        self.additional = tk.StringVar(value="")
        self.exclude = tk.StringVar(value=self.DEFAULT_EXCLUDE)
        self.recursive = tk.BooleanVar(value=True)
        self.overwrite = tk.BooleanVar(value=True)
        self.gif_average = tk.BooleanVar(value=True)
        self.character_crop = tk.BooleanVar(value=False)
        self.split_categories = tk.BooleanVar(value=False)
        self.tag_videos = tk.BooleanVar(value=False)
        self.video_frames = tk.IntVar(value=8)
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 入出力欄を置く, 2: タガー設定欄を置く, 3: 操作ボタンとログ欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        paths = ttk.LabelFrame(self, text="入出力", padding=8)
        paths.pack(fill="x")
        LabeledPathRow(paths, "画像フォルダ", self.input_dir, mode="dir").pack(fill="x", pady=3)
        LabeledPathRow(
            paths,
            "出力TXT",
            self.output_file,
            mode="save",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        ).pack(fill="x", pady=3)

        api_frame = ttk.LabelFrame(self, text="Tagger", padding=8)
        api_frame.pack(fill="x", pady=6)
        kind_row = ttk.Frame(api_frame)
        kind_row.pack(fill="x", pady=2)
        ttk.Label(kind_row, text="Tagger", width=16).pack(side="left")
        tagger_combo = ttk.Combobox(
            kind_row,
            textvariable=self.tagger_kind,
            values=list(self.TAGGER_PRESETS),
            state="readonly",
            width=24,
        )
        tagger_combo.pack(side="left")
        tagger_combo.bind("<<ComboboxSelected>>", self._apply_tagger_preset)
        ttk.Button(kind_row, text="PixAI API起動", command=self.start_pixai_api).pack(
            side="left", padx=(12, 4)
        )
        ttk.Button(kind_row, text="PixAI API停止", command=self.stop_pixai_api).pack(
            side="left", padx=4
        )
        ttk.Button(kind_row, text="TagGUIを起動（手動タグ付け）", command=self.start_taggui).pack(
            side="left", padx=(12, 4)
        )
        ttk.Button(kind_row, text="TagGUIを停止", command=self.stop_taggui).pack(
            side="left", padx=4
        )

        api_row = ttk.Frame(api_frame)
        api_row.pack(fill="x", pady=2)
        ttk.Label(api_row, text="API URL", width=16).pack(side="left")
        ttk.Entry(api_row, textvariable=self.api_url).pack(side="left", fill="x", expand=True)

        model_row = ttk.Frame(api_frame)
        model_row.pack(fill="x", pady=2)
        ttk.Label(model_row, text="モデル", width=16).pack(side="left")
        self.model_combo = ttk.Combobox(model_row, textvariable=self.model, width=42)
        self.model_combo.pack(side="left", fill="x", expand=True)
        ttk.Button(model_row, text="モデル一覧取得", command=self.refresh_models).pack(
            side="left", padx=(6, 0)
        )

        number_row = ttk.Frame(api_frame)
        number_row.pack(fill="x", pady=2)
        ttk.Label(number_row, text="閾値", width=16).pack(side="left")
        ttk.Entry(number_row, textvariable=self.threshold, width=10).pack(side="left")
        ttk.Label(number_row, text="character閾値").pack(side="left", padx=(16, 4))
        ttk.Entry(number_row, textvariable=self.character_threshold, width=10).pack(side="left")
        ttk.Label(number_row, text="timeout(秒)").pack(side="left", padx=(16, 4))
        ttk.Entry(number_row, textvariable=self.timeout, width=10).pack(side="left")

        tags = ttk.LabelFrame(self, text="タグ調整", padding=8)
        tags.pack(fill="x", pady=6)
        for label, variable in (("先頭に追加", self.additional), ("除外タグ", self.exclude)):
            row = ttk.Frame(tags)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=16).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)

        options = ttk.Frame(self)
        options.pack(fill="x", pady=4)
        ttk.Checkbutton(options, text="サブフォルダも処理", variable=self.recursive).pack(
            side="left", padx=4
        )
        ttk.Checkbutton(options, text="出力TXTを上書き", variable=self.overwrite).pack(
            side="left", padx=4
        )
        ttk.Checkbutton(
            options, text="GIF: 全フレームの信頼度を平均", variable=self.gif_average
        ).pack(side="left", padx=4)
        ttk.Checkbutton(
            options, text="人物・キャラクター候補だけをタグ付け", variable=self.character_crop
        ).pack(side="left", padx=4)
        ttk.Checkbutton(
            options, text="タグを12カテゴリにも出力", variable=self.split_categories
        ).pack(side="left", padx=4)
        ttk.Checkbutton(options, text="動画もタグ付け", variable=self.tag_videos).pack(
            side="left", padx=4
        )
        ttk.Label(options, text="動画フレーム数").pack(side="left", padx=(8, 3))
        ttk.Entry(options, textvariable=self.video_frames, width=4).pack(side="left")

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="開始", command=self.start).pack(side="left", padx=4)
        ttk.Button(buttons, text="停止", command=self.stop).pack(side="left", padx=4)
        ttk.Button(buttons, text="ログ消去", command=lambda: self.logbox.delete("1.0", "end")).pack(
            side="left", padx=4
        )
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)

        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self.logbox.log(
            "PixAI Taggerは1画像につき1行を出力TXTへ保存します。GIFは全フレームのタグ信頼度を平均します。"
        )
        self._refresh_preset_choices()

    # {
    #   責務: [settings: 画面のTk変数をFolderTaggerSettingsへ変換する]
    #   処理: [各入力欄の現在値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [FolderTaggerSettings: 処理へ渡す設定値]
    #   エラー: [IntVarのvideo_framesが数値でない場合はTclErrorを送出する]
    # }
    def settings(self):
        return FolderTaggerSettings(
            input_dir=self.input_dir.get(),
            output_file=self.output_file.get(),
            tagger_kind=self.tagger_kind.get(),
            api_url=self.api_url.get(),
            model=self.model.get(),
            threshold=self.threshold.get(),
            character_threshold=self.character_threshold.get(),
            timeout=self.timeout.get(),
            additional=self.additional.get(),
            exclude=self.exclude.get(),
            recursive=self.recursive.get(),
            overwrite=self.overwrite.get(),
            gif_average=self.gif_average.get(),
            character_crop=self.character_crop.get(),
            split_categories=self.split_categories.get(),
            tag_videos=self.tag_videos.get(),
            video_frames=self.video_frames.get(),
        )

    # {
    #   責務: [_tolerant_settings: 数値欄が不正でも読める範囲で現在の設定を作る]
    #   処理: [各Tk変数を読み、読めない項目は設定契約の既定値で埋める]
    #   引数: [self: タブ]
    #   戻り値: [FolderTaggerSettings: 読めた項目は現在値、読めない項目は既定値]
    #   補足: [プリセット読込専用。実行時はsettings()を使い、不正入力を検出する]
    # }
    def _tolerant_settings(self):
        defaults = FolderTaggerSettings()
        values = {}
        for name in FolderTaggerSettings.__dataclass_fields__:
            try:
                values[name] = getattr(self, name).get()
            except tk.TclError:
                values[name] = getattr(defaults, name)
        return FolderTaggerSettings(**values)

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
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem)
            self._refresh_preset_choices()
            self.logbox.log(f"プリセットを保存しました: {path}")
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
            values = self.preset_store.load(self.preset_name.get())
            settings = FolderTaggerSettings.from_preset(values, self._tolerant_settings())
            for key, variable in (
                ("input_dir", self.input_dir),
                ("output_file", self.output_file),
                ("tagger_kind", self.tagger_kind),
                ("api_url", self.api_url),
                ("model", self.model),
                ("threshold", self.threshold),
                ("character_threshold", self.character_threshold),
                ("timeout", self.timeout),
                ("additional", self.additional),
                ("exclude", self.exclude),
                ("recursive", self.recursive),
                ("overwrite", self.overwrite),
                ("gif_average", self.gif_average),
                ("character_crop", self.character_crop),
                ("split_categories", self.split_categories),
                ("tag_videos", self.tag_videos),
                ("video_frames", self.video_frames),
            ):
                if key in values:
                    variable.set(getattr(settings, key))
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ _apply_tagger_preset: 選択中のタガー種別に応じたAPI URLとモデルを反映する ]
    # 処理: [ 1: タガー種別から既定値を取り出す, 2: API URLとモデルを設定する ]
    # 引数: [ _event: イベント（省略可） ]
    # 戻り値: [  ]
    # }
    def _apply_tagger_preset(self, _event=None):
        api_url, model = self.TAGGER_PRESETS[self.tagger_kind.get()]
        self.api_url.set(api_url)
        self.model.set(model)

    # {
    # 責務: [ start_pixai_api: PixAIタグ付けAPIの起動を依頼する ]
    # 処理: [ 1: API起動処理をログ付きで呼び出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start_pixai_api(self):
        _safe_thread(self.logbox, PIXAI_TAGGER_SERVER.start, self.logbox.log)

    # {
    # 責務: [ start_taggui: TagGUIを画像フォルダを指定して起動する ]
    # 処理: [ 1: 画像フォルダの指定を確認する, 2: TagGUIの起動を別スレッドで依頼する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start_taggui(self):
        image_directory = self.input_dir.get().strip()
        if not image_directory:
            self.logbox.log("TagGUIを起動する画像フォルダを指定してください")
            return
        _safe_thread(self.logbox, self.taggui_controller.start, image_directory, self.logbox.log)

    # {
    # 責務: [ stop_taggui: TagGUIの停止を依頼する ]
    # 処理: [ 1: TagGUIの停止処理をログ付きで呼び出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop_taggui(self):
        _safe_thread(self.logbox, self.taggui_controller.stop, self.logbox.log)

    # {
    # 責務: [ stop_pixai_api: PixAIタグ付けAPIの停止を依頼する ]
    # 処理: [ 1: API停止処理をログ付きで呼び出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop_pixai_api(self):
        _safe_thread(self.logbox, PIXAI_TAGGER_SERVER.stop, self.logbox.log)

    # {
    # 責務: [ refresh_models: タガーのモデル一覧の取得を別スレッドで依頼する ]
    # 処理: [ 1: モデル一覧の取得処理をログ付きで呼び出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def refresh_models(self):
        _safe_thread(self.logbox, self._refresh_models)

    # {
    # 責務: [ _refresh_models: タガーAPIからモデル一覧を取得し、欄へ反映する ]
    # 処理: [ 1: requestsの存在を確認する, 2: API URLの形式を検証する, 3: モデル一覧のURLを作る, 4: モデル一覧を取得する, 5: 候補を画面へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # エラー: [ RuntimeError: requestsが無い場合, ValueError: API URLの形式が不正な場合 ]
    # }
    def _refresh_models(self):
        if requests is None:
            raise RuntimeError("requests がインストールされていません")
        api_url = self.api_url.get().strip().rstrip("/")
        if not api_url.endswith("/interrogate"):
            raise ValueError("API URLは /interrogate で終わるURLを指定してください")
        models_url = api_url.rsplit("/", 1)[0] + "/interrogators"
        response = requests.get(models_url, timeout=30)
        response.raise_for_status()
        result = response.json()
        if isinstance(result, dict):
            models = result.get("models", [])
        elif isinstance(result, list):
            models = result
        else:
            models = []
        if not models:
            raise RuntimeError(f"モデル一覧が空です: {result}")

        # {
        # 責務: [ update_combo: 取得したモデル一覧を選択欄へ反映する ]
        # 処理: [ 1: モデル候補を選択欄へ設定する, 2: 現在のモデルが候補に無ければ先頭を設定する ]
        # 引数: [  ]
        # 戻り値: [  ]
        # }
        def update_combo():
            self.model_combo.configure(values=models)
            if self.model.get() not in models:
                self.model.set(models[0])

        self.after(0, update_combo)
        self.logbox.log(f"✅ モデル一覧: {len(models)}件")

    # {
    # 責務: [ start: タグ付け処理を実行中でなければ開始する ]
    # 処理: [ 1: 実行中でないか確認する, 2: 停止イベントを解除する, 3: ワーカースレッドを起動する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self):
        if self.worker_thread and self.worker_thread.is_alive():
            self.logbox.log("⚠️ Folder Taggerは実行中です")
            return
        self.stop_event.clear()
        self.worker_thread = threading.Thread(target=self.run_safe, daemon=True)
        self.worker_thread.start()

    # {
    # 責務: [ stop: タグ付け処理へ停止を要求する ]
    # 処理: [ 1: 停止イベントを設定する, 2: 停止要求をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop(self):
        self.stop_event.set()
        self.logbox.log("停止要求を送信しました")

    # {
    # 責務: [ run_safe: タグ付け処理を実行し、例外をログへ出す ]
    # 処理: [ 1: run を呼ぶ, 2: 例外時はエラー種別と内容をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def run_safe(self):
        try:
            self.run()
        except Exception as e:
            self.logbox.log(f"❌ Folder Taggerエラー: {type(e).__name__}: {e}")

    # {
    #   責務: [_tag_scores: API応答からタグ信頼度を得る]
    #   処理: [1: backendの解析を試す, 2: 得られなければcontextのextract_tagger_tagsで補う]
    #   引数: [result: API応答のJSON値]
    #   戻り値: [dict[str, float]: タグ名と信頼度の対応]
    # }
    @staticmethod
    def _tag_scores(result):
        scores = parse_tag_scores(result)
        if scores:
            return scores
        return {tag: 1.0 for tag in extract_tagger_tags(result)}

    # {
    # 責務: [ _interrogate_bytes: 画像のバイト列をタガーAPIへ送り、タグの確信度を得る ]
    # 処理: [ 1: 画像をBase64へ変換する, 2: API形式に応じてペイロードを作る, 3: APIへ送信する, 4: 応答からタグの確信度を取り出す ]
    # 引数: [ data: 画像のバイト列, api_url: 推論APIのURL, model: 使用モデル, threshold: タグの閾値, character_threshold: キャラクタータグの閾値, timeout: 通信のタイムアウト秒 ]
    # 戻り値: [ scores: タグと確信度の辞書 ]
    # }
    def _interrogate_bytes(self, data, api_url, model, threshold, character_threshold, timeout):
        encoded = base64.b64encode(data).decode("utf-8")
        if "/tagger/v1/" in api_url:
            payload = {
                "image": encoded,
                "model": model,
                "threshold": threshold,
            }
        else:
            payload = {"image": encoded, "threshold": threshold}
            if "/pixai/v1/" in api_url:
                payload.update(
                    {
                        "model": model or PIXAI_TAGGER_MODEL,
                        "character_threshold": character_threshold,
                    }
                )
        response = requests.post(api_url, json=payload, timeout=timeout)
        response.raise_for_status()
        return self._tag_scores(response.json())

    # {
    # 責務: [ _interrogate: 画像ファイルをタガーAPIへ送り、タグの確信度を得る ]
    # 処理: [ 1: 画像ファイルを読み込む, 2: バイト列の推論へ委ねる ]
    # 引数: [ image_path: 画像ファイルのパス, api_url: 推論APIのURL, model: 使用モデル, threshold: タグの閾値, character_threshold: キャラクタータグの閾値, timeout: 通信のタイムアウト秒 ]
    # 戻り値: [ scores: タグと確信度の辞書 ]
    # }
    def _interrogate(self, image_path, api_url, model, threshold, character_threshold, timeout):
        return self._interrogate_bytes(
            image_path.read_bytes(), api_url, model, threshold, character_threshold, timeout
        )

    # {
    # 責務: [ _crop_character_image: キャラクター領域が透過で分かれている画像を切り抜く ]
    # 処理: [ 1: 透過の有無を確認する, 2: 透過部分の範囲を求める, 3: 範囲で切り抜いて返す ]
    # 引数: [ image: 対象の画像 ]
    # 戻り値: [ image: 切り抜き後の画像, mode: 切り抜きの種類 ]
    # }
    @staticmethod
    def _crop_character_image(image):
        import cv2
        import numpy as np
        from PIL import Image

        rgba = image.convert("RGBA")
        alpha = rgba.getchannel("A")
        alpha_min, _ = alpha.getextrema()
        if alpha_min < 255:
            bounds = alpha.getbbox()
            if bounds and (bounds[2] - bounds[0]) * (bounds[3] - bounds[1]) >= 16:
                return rgba.crop(bounds).convert("RGB"), "alpha"
        rgb = np.asarray(rgba.convert("RGB"))
        height, width = rgb.shape[:2]
        if min(width, height) < 8:
            return Image.fromarray(rgb), "original"
        margin = max(2, min(width, height) * 8 // 100)
        segmentation = np.zeros((height, width), np.uint8)
        background = np.zeros((1, 65), np.float64)
        foreground = np.zeros((1, 65), np.float64)
        try:
            cv2.grabCut(
                rgb,
                segmentation,
                (margin, margin, width - margin * 2, height - margin * 2),
                background,
                foreground,
                2,
                cv2.GC_INIT_WITH_RECT,
            )
            mask = np.where((segmentation == 1) | (segmentation == 3), 255, 0).astype("uint8")
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                x, y, crop_width, crop_height = cv2.boundingRect(max(contours, key=cv2.contourArea))
                if crop_width * crop_height < width * height * 0.95:
                    padding = max(2, min(width, height) // 40)
                    return Image.fromarray(rgb).crop(
                        (
                            max(0, x - padding),
                            max(0, y - padding),
                            min(width, x + crop_width + padding),
                            min(height, y + crop_height + padding),
                        )
                    ), "grabcut"
        except cv2.error:
            pass
        return Image.fromarray(rgb), "original"

    # {
    # 責務: [ _interrogate_pil_image: PIL画像をPNGにしてタガーAPIへ送り、タグの確信度を得る ]
    # 処理: [ 1: 必要なら切り抜く, 2: PNGへ変換する, 3: バイト列の推論へ委ねる ]
    # 引数: [ image: PIL画像, api_url: 推論APIのURL, model: 使用モデル, threshold: タグの閾値, character_threshold: キャラクタータグの閾値, timeout: 通信のタイムアウト秒, character_crop: キャラクター切り抜きを行うか ]
    # 戻り値: [ scores: タグと確信度の辞書 ]
    # }
    def _interrogate_pil_image(
        self, image, api_url, model, threshold, character_threshold, timeout, character_crop
    ):
        if character_crop:
            image, _ = self._crop_character_image(image)
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="PNG")
        return self._interrogate_bytes(
            buffer.getvalue(), api_url, model, threshold, character_threshold, timeout
        )

    # {
    # 責務: [ _interrogate_gif: GIFの各フレームを推論し、平均の確信度を得る ]
    # 処理: [ 1: GIFのフレームを順に読む, 2: 停止要求があれば中断する, 3: 各フレームを推論する, 4: フレームごとの結果を平均する ]
    # 引数: [ image_path: GIFファイルのパス, api_url: 推論APIのURL, model: 使用モデル, threshold: タグの閾値, character_threshold: キャラクタータグの閾値, timeout: 通信のタイムアウト秒, character_crop: キャラクター切り抜きを行うか ]
    # 戻り値: [ scores: 平均のタグと確信度, frame_count: 推論したフレーム数 ]
    # }
    def _interrogate_gif(
        self,
        image_path,
        api_url,
        model,
        threshold,
        character_threshold,
        timeout,
        character_crop=False,
    ):
        from PIL import Image, ImageSequence

        frame_scores = []
        with Image.open(image_path) as image:
            for frame in ImageSequence.Iterator(image):
                if self.stop_event.is_set():
                    break
                frame_scores.append(
                    self._interrogate_pil_image(
                        frame,
                        api_url,
                        model,
                        threshold,
                        character_threshold,
                        timeout,
                        character_crop,
                    )
                )
        if not frame_scores:
            raise RuntimeError("GIFから処理可能なフレームを取得できませんでした")
        return average_gif_scores(frame_scores), len(frame_scores)

    # {
    #   責務: [_interrogate_video: 動画から代表frameを抽出してtagger APIで評価する]
    #   処理: [1: 動画frame数からサンプル位置を決める, 2: 各frameをJPEG化してAPIへ送る, 3: frameスコアの平均と件数を返す, 4: finallyでcaptureを解放する]
    #   引数: [self: 停止状態とtagger処理を持つfolder tagger, video_path: 入力動画, api_url: tagger API URL, model: 使用モデル, threshold: tag閾値, character_threshold: character閾値, timeout: API timeout秒, frame_count: サンプルframe数]
    #   戻り値: [平均スコアと処理frame数]
    # }
    def _interrogate_video(
        self, video_path, api_url, model, threshold, character_threshold, timeout, frame_count
    ):
        import cv2

        capture = cv2.VideoCapture(str(video_path))
        try:
            total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if total < 1:
                raise RuntimeError("動画を読めません")
            indices = sorted(
                {
                    round((total - 1) * index / max(1, frame_count - 1))
                    for index in range(max(1, frame_count))
                }
            )
            scores = []
            for index in indices:
                if self.stop_event.is_set():
                    break
                capture.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, frame = capture.read()
                if not ok:
                    continue
                ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
                if ok:
                    scores.append(
                        self._interrogate_bytes(
                            encoded.tobytes(),
                            api_url,
                            model,
                            threshold,
                            character_threshold,
                            timeout,
                        )
                    )
        finally:
            capture.release()
        if not scores:
            raise RuntimeError("動画から処理可能なフレームを取得できませんでした")
        return average_gif_scores(scores), len(scores)

    # {
    # 責務: [ run: 入力フォルダの画像に順にタグを付けて出力する ]
    # 処理: [ 1: 依存関係を確認する, 2: 処理開始時点の設定を固定する, 3: 画像フォルダを検証する, 4: 画像ごとに推論して結果を書き出す, 5: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 出力TXTを作成または上書きする ]
    # エラー: [ RuntimeError: requestsが無い場合, FileNotFoundError: 画像フォルダが無い場合 ]
    # }
    def run(self):
        if requests is None:
            raise RuntimeError("requests がインストールされていません")
        # 処理開始時点の入力値を固定し、実行中の画面変更の影響を受けないようにする
        s = self.settings()
        root = Path(s.input_dir.strip())
        if not root.is_dir():
            raise FileNotFoundError(f"画像フォルダがありません: {root}")
        output_text = s.output_file.strip()
        if not output_text:
            raise ValueError("出力TXTを指定してください")
        output = Path(output_text)
        if output.exists() and not s.overwrite:
            raise FileExistsError(f"出力TXTが既にあります: {output}")

        api_url = s.api_url.strip().rstrip("/")
        if not api_url:
            raise ValueError("API URLを指定してください")
        model = s.model.strip()
        if "/tagger/v1/" in api_url and not model:
            raise ValueError("専用Tagger APIではモデル指定が必要です")
        threshold = float(s.threshold)
        if not 0 <= threshold <= 1:
            raise ValueError("閾値は0から1で指定してください")
        character_threshold = float(s.character_threshold)
        if not 0 <= character_threshold <= 1:
            raise ValueError("character閾値は0から1で指定してください")
        timeout = int(s.timeout)
        if timeout <= 0:
            raise ValueError("timeoutは1秒以上にしてください")

        iterator = root.rglob("*") if s.recursive else root.iterdir()
        images = sorted(
            path
            for path in iterator
            if path.is_file() and is_taggable_suffix(path.suffix, s.tag_videos)
        )
        if not images:
            raise FileNotFoundError(f"画像が見つかりません: {root}")

        additional = split_tags(s.additional)
        excluded = build_excluded_tags(s.exclude)
        output.parent.mkdir(parents=True, exist_ok=True)
        completed = 0
        errors = 0
        splitter = TagCategorySplitter() if s.split_categories else None
        category_lines = {category: [] for category in splitter.CATEGORIES} if splitter else None
        self.logbox.log(f"▶️ Folder Tagger開始: {len(images)}画像")

        with output.open("w", encoding="utf-8", newline="\n") as destination:
            for index, image_path in enumerate(images, start=1):
                if self.stop_event.is_set():
                    break
                self.logbox.log(f"[{index}/{len(images)}] {image_path}")
                try:
                    if is_video_path(image_path):
                        scores, frame_count = self._interrogate_video(
                            image_path,
                            api_url,
                            model,
                            threshold,
                            character_threshold,
                            timeout,
                            s.video_frames,
                        )
                        self.logbox.log(f"  動画 {frame_count}フレームを平均")
                    elif image_path.suffix.lower() == ".gif" and s.gif_average:
                        scores, frame_count = self._interrogate_gif(
                            image_path,
                            api_url,
                            model,
                            threshold,
                            character_threshold,
                            timeout,
                            s.character_crop,
                        )
                        self.logbox.log(f"  GIF {frame_count}フレームを平均")
                    elif s.character_crop:
                        from PIL import Image

                        with Image.open(image_path) as image:
                            cropped, crop_source = self._crop_character_image(image)
                            scores = self._interrogate_pil_image(
                                cropped,
                                api_url,
                                model,
                                threshold,
                                character_threshold,
                                timeout,
                                False,
                            )
                        self.logbox.log(f"  キャラクター候補を切り出し: {crop_source}")
                    else:
                        scores = self._interrogate(
                            image_path, api_url, model, threshold, character_threshold, timeout
                        )
                    tags = filter_tags(scores, threshold, excluded)
                    line = ", ".join(additional + tags)
                    destination.write(line + "\n")
                    destination.flush()
                    if splitter:
                        for category, categorized_tags in splitter.classify(
                            splitter.split_tags(line)
                        ).items():
                            category_lines[category].append(", ".join(categorized_tags))
                    completed += 1
                    self.logbox.log(f"  ✅ {len(additional) + len(tags)}タグ")
                except Exception as e:
                    errors += 1
                    destination.write(f"ERROR: {type(e).__name__}: {e}\n")
                    destination.flush()
                    if splitter:
                        for category in splitter.CATEGORIES:
                            category_lines[category].append("")
                    self.logbox.log(f"  ❌ {type(e).__name__}: {e}")

        if splitter:
            split_output = output.parent / f"{output.stem}_split"
            splitter.write_category_lines(category_lines, split_output)
            self.logbox.log(f"分類出力: {split_output}")
        if self.stop_event.is_set():
            self.logbox.log(f"⏹️ 停止: 成功{completed}／エラー{errors}／全{len(images)}")
        else:
            self.logbox.log(f"✅ 完了: 成功{completed}／エラー{errors}／出力 {output}")
