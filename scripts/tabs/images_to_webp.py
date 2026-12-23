from ..context import *
from ..context import _load_pillow_image, _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.webp_conversion_options import parse_webp_quality, webp_save_kwargs
from comfyui_support_tools.shared.contracts.images_to_webp_settings import ImagesToWebpSettings

# {
# 責務: [ ImagesToWebpTab: 画像をWebPへ変換するタブを管理する ]
# フィールド: [ input_dir: 入力画像フォルダ, quality: WebP品質, lossless: ロスレス指定の有無, worker_thread: 変換スレッド, preset_store: プリセット保存先, preset_name: 選択中プリセット名 ]
# 処理: [ 1: 画面部品を配置する, 2: 画像を順にWebPへ変換する ]
# }
class ImagesToWebpTab(ttk.Frame):
    DEFAULT_INPUT_DIR = USER_PATHS["images_to_webp_input_dir"]
    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.input_dir = tk.StringVar(value=self.DEFAULT_INPUT_DIR)
        self.quality = tk.StringVar(value="90")
        self.lossless = tk.BooleanVar(value=False)
        self.worker_thread = None
        self.preset_store = PresetStore("images_to_webp")
        self.preset_name = tk.StringVar()
        LabeledPathRow(self, "変換対象フォルダ", self.input_dir, mode="dir").pack(fill="x", pady=4)
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="QUALITY").pack(side="left")
        ttk.Entry(row, textvariable=self.quality, width=8).pack(side="left", padx=(4, 12))
        ttk.Checkbutton(row, text="ロスレス保存", variable=self.lossless).pack(side="left")
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="変換開始", command=self.start).pack(side="left", padx=4)
        ttk.Button(buttons, text="ログ消去", command=self.clear_log).pack(side="left", padx=4)
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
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
    #   責務: [settings: 画面のTk変数をImagesToWebpSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [ImagesToWebpSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return ImagesToWebpSettings(input_dir=self.input_dir.get(), quality=self.quality.get(), lossless=self.lossless.get())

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
            s = ImagesToWebpSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.input_dir.set(s.input_dir)
            self.quality.set(s.quality)
            self.lossless.set(s.lossless)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ clear_log: ログ欄の内容を消す ]
    # 処理: [ 1: ログ欄の全文を削除する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def clear_log(self):
        self.logbox.delete("1.0", "end")

    # {
    # 責務: [ start: 変換処理を別スレッドで開始する ]
    # 処理: [ 1: 実行中の変換がないか確認する, 2: 開始ログを出す, 3: 変換スレッドを起動する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self):
        if self.worker_thread and self.worker_thread.is_alive():
            self.logbox.log("すでに変換中です。停止してから再実行してください。")
            return
        self.logbox.log("変換開始")
        self.worker_thread = threading.Thread(target=self.run_safe, daemon=True)
        self.worker_thread.start()

    # {
    # 責務: [ run_safe: 変換処理を実行し、例外をログへ出す ]
    # 処理: [ 1: run を呼ぶ, 2: 例外時はエラー内容をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def run_safe(self):
        try:
            self.run()
        except Exception as e:
            import traceback
            self.logbox.log("❌ 画像変換エラー:")
            self.logbox.log("".join(traceback.format_exception_only(type(e), e)).strip())

    # {
    # 責務: [ _save_webp: 画像をWebPとして保存し、元画像を削除する ]
    # 処理: [ 1: Pillowを読み込む, 2: 画像を開く, 3: WebP保存オプションを作る, 4: WebPとして保存する, 5: 元画像を削除する ]
    # 引数: [ path: 変換元画像のパス, s: 変換設定 ]
    # 戻り値: [ out_path: 保存したWebPのパス ]
    # 副作用: [ 元画像ファイルを削除する ]
    # }
    def _save_webp(self, path: Path, s: ImagesToWebpSettings) -> Path:
        pillow_image = _load_pillow_image()
        with pillow_image.open(path) as im:
            out_path = path.with_suffix(".webp")
            save_kwargs = webp_save_kwargs(s.lossless, s.quality)
            im.save(out_path, format="WEBP", **save_kwargs)
        path.unlink()
        return out_path

    # {
    # 責務: [ run: 入力フォルダの画像をWebPへ変換する ]
    # 処理: [ 1: Pillowの存在を確認する, 2: 入力フォルダを検証する, 3: 対象画像を列挙して変換する, 4: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 画像ファイルをWebPへ変換し、元画像を削除する ]
    # }
    def run(self):
        try:
            _load_pillow_image()
        except RuntimeError:
            self.logbox.log("Pillow が見つかりません。pip install pillow を実行してください。")
            return
        s = self.settings()
        root = Path(s.input_dir.strip())
        if not root.is_dir():
            self.logbox.log(f"ディレクトリがありません: {root}")
            return
        if not s.lossless:
            try:
                parse_webp_quality(s.quality)
            except ValueError:
                self.logbox.log(f"QUALITY は 1-100 の整数にしてください: {s.quality}")
                return
        self.logbox.log("ファイル探索中...")
        images = (p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in [".jpg", ".jpeg", ".png"])
        count = 0
        for img in images:
            count += 1
            try:
                self.logbox.log(f"[{count}] 変換中: {img}")
                out_path = self._save_webp(img, s)
                self.logbox.log(f"✅ 変換済み: {out_path}")
            except Exception as e:
                self.logbox.log(f"❌ {img}: {e}")
        if count == 0:
            self.logbox.log(f"画像が見つかりません: {root}")
            return
        self.logbox.log("全処理完了")
