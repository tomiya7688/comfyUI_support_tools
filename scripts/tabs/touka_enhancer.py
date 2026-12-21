from ..context import *
from ..context import _safe_thread
from ..services import LogBox, LabeledPathRow
from ..backend.process_cpu_limiter import ProcessCpuLimiter
from ..backend.touka_dataset_preset_builder import ToukaDatasetPresetBuilder
from ..backend.touka_evaluator import ToukaEvaluator
from ..backend.touka_auto_object import (
    VIDEO_SUFFIXES,
    choose_object_preset,
    grabcut_rect,
    padded_box,
    roi_text,
)
from ..backend.touka_preview_range import (
    confirmed_preview_range,
    frame_score,
    initial_preview_range,
    parse_roi,
    representative_window,
    roi_from_drag,
    roi_pixel_box,
    video_frame_step,
)
from ..backend.touka_ranking import parse_ranking_rows, ranking_file_name, ranking_row_values
from ..backend.touka_reference_suggestion import (
    build_analysis_command,
    format_suggestion_details,
    parse_reference_suggestion,
)
from ..backend.touka_run_plan import (
    OBJECT_PRESET_LABELS,
    TRANSPARENT_TARGET_PRESET_LABELS,
    build_enhancer_command,
    parse_preview_range,
    resolve_history_dir,
    validate_run_request,
)
from ..widgets.preset_store import PresetStore
from ..widgets.responsive_button_row import ResponsiveButtonRow
from ..subapp_runtime import launch_packaged_executable, packaged_executable
from comfyui_support_tools.shared.contracts.touka_enhancer_settings import PRESET_KEYS, ToukaEnhancerSettings
import json

TOUKA_SETTINGS_FILE = USER_INPUT_DIR / "config" / "touka" / "settings.json"


# {
#   責務: [find_input_video: 入力がファイルならそれを、フォルダなら最初に見つかった動画を返す]
#   処理: [1: 入力がファイルならそのまま返す, 2: フォルダなら配下を走査して動画拡張子の最初のものを返す, 3: 無ければNoneを返す]
#   引数: [source: 入力のパス（ファイルまたはフォルダ）]
#   戻り値: [Path | None: 動画のパス。見つからない場合はNone]
#   補足: [フォルダ走査はファイル探索のためI/Oを行う。画面やOpenCVには触れない]
# }
def find_input_video(source: Path) -> Path | None:
    if source.is_file():
        return source
    return next(
        (path for path in source.rglob("*") if path.suffix.lower() in VIDEO_SUFFIXES),
        None,
    )

# {
# 責務: [ ToukaEnhancerTab: 強調処理の設定・実行・候補ランキングの確認を管理するタブ ]
# フィールド: [ process: 実行中の子プロセス, ranking_data: ランキングの行データ, preset_store: プリセット保存先, mode: 画像・動画の別, profile: 強調プロファイル, ranking: ランキング表, logbox: 結果表示欄 ]
# 処理: [ 1: 画面部品を配置する, 2: 強調処理を子プロセスで実行する, 3: 候補ランキングを読み込み表示する, 4: 選択候補を開く・描画する ]
# }
class ToukaEnhancerTab(ttk.Frame):
    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: 前回の設定を復元する, 4: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.process = None
        self.ranking_data = {}
        self.preset_store = PresetStore("touka")
        self.preset_name = tk.StringVar()
        self.mode = tk.StringVar(value="image")
        self.profile = tk.StringVar(value="balanced")
        self.object_preset = tk.StringVar(value="汎用")
        self.surface_preset = tk.StringVar(value="自動推定")
        self.cpu_cores = tk.StringVar()
        self.preview_seconds = tk.StringVar(value="5")
        self.preview_start_seconds = tk.StringVar(value="0")
        self.roi = tk.StringVar()
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.reference_path = tk.StringVar()
        self.surface_reference_path = tk.StringVar()
        self.evaluation_path = tk.StringVar()
        self.dataset_preset_name = tk.StringVar()
        self.denoise_references = tk.BooleanVar(value=False)
        self._restore_settings()
        self._build()

    # {
    # 責務: [ _restore_settings: 前回保存された設定を読み込んで画面へ反映する ]
    # 処理: [ 1: 設定ファイルを読み込む, 2: 辞書でなければ何もしない, 3: 画面へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 設定ファイルを読み込む ]
    # エラー: [ OSError: 読み込めない場合は何もしない, ValueError: JSONとして不正な場合は何もしない ]
    # }
    def _restore_settings(self):
        try:
            values = json.loads(TOUKA_SETTINGS_FILE.read_text(encoding="utf-8"))
            if not isinstance(values, dict):
                return
        except (OSError, ValueError):
            return
        self._apply_settings(ToukaEnhancerSettings.from_preset(values, self.settings()))

    # {
    #   責務: [settings: 画面のTk変数を保存・処理用の設定値へ変換する]
    #   処理: [1: 各入力欄のTk変数の現在値を読む, 2: ToukaEnhancerSettingsへまとめる]
    #   引数: [self: タブ]
    #   戻り値: [ToukaEnhancerSettings: 現在の画面の設定値]
    #   副作用: [なし: Tk変数は読むだけで変更しない]
    # }
    def settings(self):
        return ToukaEnhancerSettings(**{key: getattr(self, key).get() for key in PRESET_KEYS})

    # {
    #   責務: [_apply_settings: 設定値を各入力欄のTk変数へ反映する]
    #   処理: [保存キーごとに対応するTk変数へ値をsetする]
    #   引数: [self: タブ, settings: 反映する設定値]
    #   戻り値: []
    #   副作用: [各Tk変数の表示値を書き換える]
    # }
    def _apply_settings(self, settings):
        for key in PRESET_KEYS:
            getattr(self, key).set(getattr(settings, key))

    # {
    #   責務: [save_settings: 現在の設定を設定ファイルへ保存する]
    #   処理: [1: 設定をプリセット形式のdictへ変換する, 2: 設定ファイルへJSONで書き出す]
    #   引数: [self: タブ]
    #   戻り値: []
    #   副作用: [設定ファイルを書き込み、ログへ結果を出力する]
    #   エラー: [OSErrorはログへ出力して握りつぶす]
    # }
    def save_settings(self):
        values = self.settings().to_preset()
        try:
            TOUKA_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOUKA_SETTINGS_FILE.write_text(
                json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            self.logbox.log(f"設定を保存しました: {TOUKA_SETTINGS_FILE}")
        except OSError as exc:
            self.logbox.log(f"設定保存エラー: {exc}")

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
            self._apply_settings(ToukaEnhancerSettings.from_preset(values, self.settings()))
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 説明文を置く, 2: モードとプロファイルの欄を置く, 3: 参照フォルダと出力先の欄を置く, 4: 実行・ランキングの操作ボタンを置く, 5: ランキング表とログ欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        ttk.Label(
            self,
            text="元データに残る色差・明暗差・輪郭を強調します。完全に隠れた情報は復元できません。",
        ).pack(anchor="w", pady=(0, 8))
        mode_row = ttk.Frame(self)
        mode_row.pack(fill="x", pady=3)
        ttk.Label(mode_row, text="モード", width=16).pack(side="left")
        ttk.Combobox(
            mode_row, textvariable=self.mode, values=("image", "video"), state="readonly", width=12
        ).pack(side="left")
        ttk.Label(mode_row, text="候補").pack(side="left", padx=(20, 4))
        ttk.Combobox(
            mode_row,
            textvariable=self.profile,
            values=(
                "color",
                "color_strong",
                "shape",
                "shape_strong",
                "balanced",
                "balanced_strong",
                "conservative",
                "observed_color",
                "observed_conservative",
                "all",
            ),
            state="readonly",
            width=20,
        ).pack(side="left")
        range_row = ttk.Frame(self)
        range_row.pack(fill="x", pady=3)
        ttk.Label(range_row, text="開始秒", width=16).pack(side="left")
        ttk.Entry(range_row, textvariable=self.preview_start_seconds, width=6).pack(side="left")
        ttk.Label(range_row, text="プレビュー秒").pack(side="left", padx=(8, 4))
        ttk.Entry(range_row, textvariable=self.preview_seconds, width=6).pack(side="left")
        ttk.Label(range_row, text="（長さ0=全尺）").pack(side="left")
        target_row = ttk.Frame(self)
        target_row.pack(fill="x", pady=3)
        ttk.Label(target_row, text="強調対象", width=16).pack(side="left")
        ttk.Combobox(
            target_row,
            textvariable=self.object_preset,
            values=tuple(OBJECT_PRESET_LABELS),
            state="readonly",
            width=16,
        ).pack(side="left")
        ttk.Label(target_row, text="透過対象").pack(side="left", padx=(20, 4))
        ttk.Combobox(
            target_row,
            textvariable=self.surface_preset,
            values=tuple(TRANSPARENT_TARGET_PRESET_LABELS),
            state="readonly",
            width=16,
        ).pack(side="left")
        self._path_row("入力フォルダ/動画", self.input_path, False)
        self._path_row("出力フォルダ/動画", self.output_path, True)
        self._path_row("評価履歴フォルダ", self.evaluation_path, False)
        reference_row = ttk.Frame(self)
        reference_row.pack(fill="x", pady=3)
        ttk.Label(reference_row, text="強調対象参考画像", width=16).pack(side="left")
        ttk.Entry(reference_row, textvariable=self.reference_path).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(
            reference_row,
            text="フォルダ",
            command=lambda: self._choose_directory(self.reference_path, False),
        ).pack(side="left", padx=4)
        ttk.Button(
            reference_row, text="強調対象を提案", command=self.suggest_reference_preset
        ).pack(side="left", padx=4)
        ttk.Checkbutton(
            self,
            text="参考画像のノイズを抑えてから形状・表面色を推定",
            variable=self.denoise_references,
        ).pack(anchor="w", pady=2)
        dataset_preset_row = ttk.Frame(self)
        dataset_preset_row.pack(fill="x", pady=3)
        ttk.Label(dataset_preset_row, text="データセットプリセット名", width=16).pack(side="left")
        ttk.Entry(dataset_preset_row, textvariable=self.dataset_preset_name, width=32).pack(
            side="left"
        )
        ttk.Button(
            dataset_preset_row, text="参考画像から作成", command=self.create_dataset_preset
        ).pack(side="left", padx=4)
        surface_row = ttk.Frame(self)
        surface_row.pack(fill="x", pady=3)
        ttk.Label(surface_row, text="透過対象参考画像", width=16).pack(side="left")
        ttk.Entry(surface_row, textvariable=self.surface_reference_path).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(
            surface_row,
            text="フォルダ",
            command=lambda: self._choose_directory(self.surface_reference_path, False),
        ).pack(side="left", padx=4)
        cpu_row = ttk.Frame(self)
        cpu_row.pack(fill="x", pady=3)
        ttk.Label(cpu_row, text="使用CPU論理数", width=16).pack(side="left")
        ttk.Entry(cpu_row, textvariable=self.cpu_cores, width=8).pack(side="left")
        ttk.Label(cpu_row, text="空欄なら制限なし").pack(side="left", padx=6)
        action_row = ResponsiveButtonRow(self)
        action_row.pack(fill="x", pady=(8, 3))
        for text, command in (
            ("処理開始", self.start),
            ("停止", self.stop),
            ("環境診断", self.diagnose_environment),
            ("Fashionpediaプリセットを作成", self.create_fashionpedia_presets),
            ("設定を保存", self.save_settings),
        ):
            action_row.add(ttk.Button(action_row, text=text, command=command))
        action_row.add(ttk.Label(action_row, text="preset"))
        self.preset_combo = ttk.Combobox(action_row, textvariable=self.preset_name, width=16)
        action_row.add(self.preset_combo)
        action_row.add(ttk.Button(action_row, text="保存", command=self.save_preset))
        action_row.add(ttk.Button(action_row, text="読込", command=self.load_preset))
        selection_row = ResponsiveButtonRow(self)
        selection_row.pack(fill="x", pady=3)
        for text, command in (
            ("画像を開いて範囲/Auto object選択", self.open_editor),
            ("動画対象を選択", self.select_video_roi),
            ("動画: Auto object", self.auto_select_video_object),
            ("プレビュー範囲を選択", self.select_preview_range),
            ("代表区間を自動選択", self.auto_select_preview_range),
        ):
            selection_row.add(ttk.Button(selection_row, text=text, command=command))
        result_row = ResponsiveButtonRow(self)
        result_row.pack(fill="x", pady=(3, 8))
        for text, command in (
            ("ランキングJSONを開く", self.open_scores),
            ("候補比較画像を開く", self.open_comparison),
            ("ランキング読込", self.load_ranking),
            ("選択候補を開く", self.open_selected_candidate),
            ("選択候補のマスクを開く", self.open_selected_mask),
            ("選択候補の診断", self.show_selected_diagnostics),
            ("選択候補を全尺レンダリング", self.render_selected_candidate),
        ):
            result_row.add(ttk.Button(result_row, text=text, command=command))
        self.ranking = ttk.Treeview(
            self,
            columns=("rank", "profile", "score", "stability", "tracking", "file", "mask"),
            show="headings",
            height=6,
        )
        for key, title, width in (
            ("rank", "順位", 50),
            ("profile", "候補", 100),
            ("score", "score", 80),
            ("stability", "時間安定", 80),
            ("tracking", "追跡", 60),
            ("file", "出力", 400),
            ("mask", "マスク", 320),
        ):
            self.ranking.heading(key, text=title)
            self.ranking.column(key, width=width, anchor="w")
        self.ranking.pack(fill="x", pady=(0, 6))
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self._refresh_preset_choices()

    # {
    # 責務: [ open_editor: 画像編集画面を別プロセスで起動する ]
    # 処理: [ 1: 実行ファイルの存在を確認する, 2: 編集画面を起動する, 3: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 編集画面のプロセスを起動する ]
    # }
    def open_editor(self):
        executable = packaged_executable("ToukaEditor")
        if not executable.is_file():
            self.logbox.log(f"Touka Editor が未導入です: {executable}")
            return
        try:
            launch_packaged_executable(executable)
            self.logbox.log("画像編集画面を起動しました。Auto objectはその画面上部にあります。")
        except Exception as exc:
            self.logbox.log(f"起動エラー: {exc}")

    # {
    # 責務: [ diagnose_environment: 関連実行ファイルの導入状況をログへ出す ]
    # 処理: [ 1: 各実行ファイルの存在を確認する, 2: 導入済みか未導入かをログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def diagnose_environment(self):
        executables = (
            ("Touka", packaged_executable("Touka")),
            ("Touka Editor", packaged_executable("ToukaEditor")),
            ("Touka Fashionpedia Presets", packaged_executable("ToukaFashionpediaPresets")),
        )
        for label, executable in executables:
            if executable.is_file():
                self.logbox.log(f"{label}: OK / {executable}")
            else:
                self.logbox.log(f"{label}: 未導入 / {executable}")

    # {
    # 責務: [ create_fashionpedia_presets: Fashionpediaのプリセット作成を別スレッドで開始する ]
    # 処理: [ 1: 実行ファイルの存在を確認する, 2: 作成処理をスレッドで実行する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ プリセット作成用のプロセスを起動する ]
    # }
    def create_fashionpedia_presets(self):
        executable = packaged_executable("ToukaFashionpediaPresets")
        if not executable.is_file():
            self.logbox.log(f"Touka Fashionpedia Presets が未導入です: {executable}")
            return
        self.logbox.log("FashionpediaからToukaプリセットを作成します")
        _safe_thread(self.logbox, self._run_fashionpedia_preset_builder, executable)

    # {
    # 責務: [ _run_fashionpedia_preset_builder: Fashionpediaプリセット作成のプロセスを実行し、結果を画面へ渡す ]
    # 処理: [ 1: プロセスを実行して出力を受け取る, 2: 結果を画面反映へ渡す ]
    # 引数: [ executable: 実行ファイルのパス ]
    # 戻り値: [  ]
    # 副作用: [ プリセット作成用のプロセスを実行する ]
    # }
    def _run_fashionpedia_preset_builder(self, executable):
        result = subprocess.run(
            [str(executable)],
            cwd=str(executable.parent),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        message = result.stdout.strip() or result.stderr.strip()
        if result.returncode != 0:
            self.after(0, lambda: self.logbox.log(f"Fashionpediaプリセット作成エラー: {message}"))
            return
        self.after(0, lambda: self._finish_fashionpedia_preset_builder(message))

    # {
    # 責務: [ _finish_fashionpedia_preset_builder: プリセット作成の完了をプリセット候補と表示へ反映する ]
    # 処理: [ 1: プリセット候補を更新する, 2: 完了メッセージをログへ出す ]
    # 引数: [ message: 完了メッセージ ]
    # 戻り値: [  ]
    # }
    def _finish_fashionpedia_preset_builder(self, message):
        self._refresh_preset_choices()
        self.logbox.log(f"Fashionpediaプリセットを作成しました\n{message}")

    # {
    # 責務: [ create_dataset_preset: 参考フォルダからデータセット用プリセットを作って保存する ]
    # 処理: [ 1: 参考フォルダの値を取得する, 2: データセット用の値を作る, 3: プリセットとして保存する, 4: 候補を更新する, 5: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ プリセットファイルを作成する ]
    # }
    def create_dataset_preset(self):
        try:
            builder = ToukaDatasetPresetBuilder()
            values = builder.values(self.reference_path.get().strip(), self.object_preset.get())
            path = self.preset_store.save(self.dataset_preset_name.get(), values)
            self.dataset_preset_name.set(path.stem)
            self._refresh_preset_choices()
            self.logbox.log(
                f"データセットプリセットを作成しました: {path} / 参考画像 {builder.image_count(self.reference_path.get().strip())} 件"
            )
        except Exception as error:
            self.logbox.log(f"データセットプリセット作成エラー: {error}")

    # {
    # 責務: [ suggest_reference_preset: 参考画像から推奨プリセットを求めて表示する ]
    # 処理: [ 1: 参考フォルダを確認する, 2: 実行ファイルの存在を確認する, 3: 推奨の読み取りを実行する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def suggest_reference_preset(self):
        reference_dir = Path(self.reference_path.get().strip())
        if not reference_dir.is_dir():
            self.logbox.log(f"強調対象参考画像フォルダが見つかりません: {reference_dir}")
            return
        executable = packaged_executable("Touka")
        if not executable.is_file():
            self.logbox.log(f"Touka が未導入です: {executable}")
            return
        command = build_analysis_command(
            str(executable), str(reference_dir), self.denoise_references.get()
        )
        _safe_thread(self.logbox, self._read_reference_suggestion, command)

    # {
    # 責務: [ _read_reference_suggestion: 参考画像の推奨プリセットを実行して結果を得る ]
    # 処理: [ 1: コマンドを実行して出力を受け取る, 2: 結果を解釈して返す ]
    # 引数: [ command: 実行するコマンド列 ]
    # 戻り値: [ suggestion: 推奨の結果 ]
    # }
    def _read_reference_suggestion(self, command):
        result = subprocess.run(
            command,
            cwd=str(Path(command[0]).parent),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            self.after(
                0,
                lambda: self.logbox.log(
                    f"強調対象の提案エラー: {result.stderr.strip() or result.stdout.strip()}"
                ),
            )
            return
        try:
            suggestion = parse_reference_suggestion(result.stdout)
        except ValueError as error:
            message = f"強調対象の提案解析エラー: {error}"
            self.after(0, lambda message=message: self.logbox.log(message))
            return
        self.after(0, lambda: self._apply_reference_suggestion(suggestion))

    # {
    #   責務: [_apply_reference_suggestion: 参考画像解析の提案を対象物プリセットの選択欄とログへ反映する]
    #   処理: [1: 提案の表示名を対象物プリセット欄へ設定する, 2: 解析件数・一致率・確信度・内訳をログへ出す]
    #   引数: [self: タブ, suggestion: parse_reference_suggestionが返したReferenceSuggestion]
    #   戻り値: []
    #   副作用: [対象物プリセットのTk変数を書き換え、ログへ1行出力する]
    # }
    def _apply_reference_suggestion(self, suggestion):
        self.object_preset.set(suggestion.label)
        details = format_suggestion_details(suggestion.distribution)
        self.logbox.log(
            f"強調対象参考画像から提案: {suggestion.label}（解析画像 {suggestion.image_count} 件、共通候補 {suggestion.common_count} 件、形状一致 {suggestion.shape_consistency:.0%}、除外候補 {suggestion.outlier_count} 件、確信度 {suggestion.confidence:.0%}、内訳 {details}）"
        )

    # {
    #   責務: [select_video_roi: 動画フレーム上でユーザーが選択した範囲を正規化して保存する]
    #   処理: [1: 動画からpreview frameを読む, 2: canvas上の矩形選択UIを表示する, 3: 選択範囲を相対座標で保存する]
    #   引数: [self: 入力動画とROI状態を持つenhancer UI]
    #   戻り値: []
    # }
    def select_video_roi(self):
        try:
            import cv2
            from PIL import Image, ImageTk

            source = Path(self.input_path.get())
            video = find_input_video(source)
            if video is None:
                raise ValueError("入力動画が見つかりません")
            capture = cv2.VideoCapture(str(video))
            try:
                ok, frame = capture.read()
            finally:
                capture.release()
            if not ok:
                raise ValueError(f"動画を読めません: {video}")
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            original_h, original_w = rgb.shape[:2]
            image = Image.fromarray(rgb)
            image.thumbnail((900, 600))
            preview_w, preview_h = image.size
            dialog = tk.Toplevel(self)
            dialog.title("対象範囲をドラッグして選択")
            canvas = tk.Canvas(dialog, width=preview_w, height=preview_h)
            canvas.pack()
            photo = ImageTk.PhotoImage(image)
            canvas.create_image(0, 0, anchor="nw", image=photo)
            canvas.image = photo
            state = {"start": None, "item": None}

            # {
            # 責務: [ press: プレビュー上でのドラッグ開始位置を記録する ]
            # 処理: [ 1: 押した座標を開始位置として保存する ]
            # 引数: [ event: マウスイベント ]
            # 戻り値: [  ]
            # }
            def press(event):
                state["start"] = (event.x, event.y)

            # {
            # 責務: [ drag: ドラッグ中の矩形を描画し直す ]
            # 処理: [ 1: 開始位置があるか確認する, 2: 前の矩形を消す, 3: 現在位置までの矩形を描く ]
            # 引数: [ event: マウスイベント ]
            # 戻り値: [  ]
            # }
            def drag(event):
                if state["start"]:
                    if state["item"]:
                        canvas.delete(state["item"])
                    state["item"] = canvas.create_rectangle(
                        *state["start"], event.x, event.y, outline="#00ffff", width=2
                    )

            # {
            # 責務: [ release: ドラッグ終了時に領域（ROI）を確定する ]
            # 処理: [ 1: 開始位置を取り出して解除する, 2: 領域を計算する, 3: 領域が有効なら保持する ]
            # 引数: [ event: マウスイベント ]
            # 戻り値: [  ]
            # }
            def release(event):
                if not state["start"]:
                    return
                x0, y0 = state["start"]
                x1, y1 = event.x, event.y
                state["start"] = None
                roi = roi_from_drag(x0, y0, x1, y1, preview_w, preview_h)
                if roi is None:
                    return
                self.roi.set(roi)
                self.logbox.log(f"動画対象範囲を設定: {self.roi.get()}")
                dialog.destroy()

            canvas.bind("<ButtonPress-1>", press)
            canvas.bind("<B1-Motion>", drag)
            canvas.bind("<ButtonRelease-1>", release)
        except Exception as exc:
            self.logbox.log(f"動画対象選択エラー: {exc}")

    # {
    #   責務: [auto_select_video_object: 動画preview frameから物体候補の範囲を推定してROIとして保存する]
    #   処理: [1: 動画frameを読む, 2: GrabCutで前景候補を分割する, 3: 最大輪郭をpadding付きで相対ROIへ変換する]
    #   引数: [self: 入力動画とROI状態を持つenhancer UI]
    #   戻り値: []
    # }
    def auto_select_video_object(self):
        try:
            import cv2
            import numpy as np
            from PIL import Image, ImageTk

            source = Path(self.input_path.get())
            video = find_input_video(source)
            if video is None:
                raise ValueError("入力動画が見つかりません")
            capture = cv2.VideoCapture(str(video))
            try:
                ok, frame = capture.read()
            finally:
                capture.release()
            if not ok:
                raise ValueError(f"動画を読めません: {video}")
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            height, width = rgb.shape[:2]
            segmentation = np.zeros((height, width), np.uint8)
            background = np.zeros((1, 65), np.float64)
            foreground = np.zeros((1, 65), np.float64)
            cv2.grabCut(
                rgb,
                segmentation,
                grabcut_rect(width, height),
                background,
                foreground,
                2,
                cv2.GC_INIT_WITH_RECT,
            )
            mask = np.where((segmentation == 1) | (segmentation == 3), 255, 0).astype("uint8")
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                raise ValueError(
                    "自動対象を検出できませんでした。動画対象を選択で範囲を指定してください"
                )
            largest = max(contours, key=cv2.contourArea)
            x, y, object_width, object_height = cv2.boundingRect(largest)
            left, top, right, bottom = padded_box(
                x, y, object_width, object_height, width, height
            )
            preset = choose_object_preset(
                (left, top, right, bottom), cv2.contourArea(largest), width, height
            )
            label = next(label for label, value in OBJECT_PRESET_LABELS.items() if value == preset)
            self.roi.set(roi_text((left, top, right, bottom), width, height))
            self.object_preset.set(label)
            preview = rgb.copy()
            preview[mask == 0] = (preview[mask == 0] * 0.22).astype("uint8")
            cv2.rectangle(preview, (left, top), (right, bottom), (0, 255, 255), 2)
            image = Image.fromarray(preview)
            image.thumbnail((900, 600))
            dialog = tk.Toplevel(self)
            dialog.title("Auto object 結果")
            photo = ImageTk.PhotoImage(image)
            canvas = tk.Canvas(dialog, width=image.width, height=image.height)
            canvas.pack()
            canvas.create_image(0, 0, anchor="nw", image=photo)
            canvas.image = photo
            ttk.Label(dialog, text=f"対象: {label}  ROI: {self.roi.get()}").pack(padx=8, pady=8)
            self.logbox.log(f"Auto object: {label} / ROI={self.roi.get()}")
        except Exception as exc:
            self.logbox.log(f"動画Auto objectエラー: {exc}")

    # {
    # 責務: [select_preview_range: 動画プレビュー候補の開始位置と長さを手動設定する]
    # 処理: [1: 動画durationを取得してcaptureを解放する, 2: 範囲選択dialogを表示する]
    # 引数: [self]
    # 戻り値: []
    # }
    def select_preview_range(self):
        try:
            import cv2

            source = Path(self.input_path.get())
            video = find_input_video(source)
            if video is None:
                raise ValueError("入力動画が見つかりません")
            capture = cv2.VideoCapture(str(video))
            try:
                fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
                frames = capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            finally:
                capture.release()
            duration = max(1.0, frames / fps)
            dialog = tk.Toplevel(self)
            dialog.title("候補プレビュー範囲")
            dialog.transient(self.winfo_toplevel())
            ttk.Label(dialog, text=f"{video.name}  /  {duration:.1f} 秒").pack(
                padx=12, pady=(12, 6)
            )
            initial_start, initial_length = initial_preview_range(
                self.preview_start_seconds.get(), self.preview_seconds.get(), duration
            )
            start = tk.DoubleVar(value=initial_start)
            length = tk.DoubleVar(value=initial_length)
            ttk.Label(dialog, text="開始秒").pack(anchor="w", padx=12)
            ttk.Scale(
                dialog,
                from_=0,
                to=max(0, duration - 0.1),
                variable=start,
                orient="horizontal",
                length=420,
            ).pack(padx=12)
            ttk.Label(dialog, text="候補の長さ（秒）").pack(anchor="w", padx=12)
            ttk.Scale(
                dialog,
                from_=0.5,
                to=min(30.0, duration),
                variable=length,
                orient="horizontal",
                length=420,
            ).pack(padx=12)

            # {
            # 責務: [ apply_range: 確定したプレビュー範囲を画面とログへ反映する ]
            # 処理: [ 1: 開始秒と長さを確定する, 2: 表示の値を更新する, 3: 結果をログへ出す ]
            # 引数: [  ]
            # 戻り値: [  ]
            # }
            def apply_range():
                selected_start, selected_length = confirmed_preview_range(
                    start.get(), length.get(), duration
                )
                self.preview_start_seconds.set(f"{selected_start:.2f}")
                self.preview_seconds.set(f"{selected_length:.2f}")
                self.logbox.log(
                    f"プレビュー範囲: {selected_start:.2f}秒 から {selected_length:.2f}秒"
                )
                dialog.destroy()

            ttk.Button(dialog, text="この範囲を使う", command=apply_range).pack(pady=12)
        except Exception as exc:
            self.logbox.log(f"プレビュー範囲選択エラー: {exc}")

    # {
    # 責務: [auto_select_preview_range: 情報量の多い動画preview区間を自動設定する]
    # 処理: [1: frameを一定間隔で分析する, 2: 最大scoreを中心に区間を選ぶ, 3: 常にcaptureを解放する]
    # 引数: [self]
    # 戻り値: []
    # }
    def auto_select_preview_range(self):
        try:
            import cv2
            import numpy as np

            source = Path(self.input_path.get())
            video = find_input_video(source)
            if video is None:
                raise ValueError("入力動画が見つかりません")
            capture = cv2.VideoCapture(str(video))
            try:
                fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
                total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                if total_frames < 1:
                    raise ValueError(f"動画を読めません: {video}")
                roi = parse_roi(self.roi.get())
                best_frame = 0
                best_score = float("-inf")
                previous = None
                step = video_frame_step(fps)
                for frame_index in range(0, total_frames, step):
                    capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                    ok, frame = capture.read()
                    if not ok:
                        continue
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    if roi:
                        height, width = gray.shape
                        x, y, right, bottom = roi_pixel_box(roi, width, height)
                        gray = gray[y:bottom, x:right]
                    if gray.size < 16:
                        continue
                    detail = float(cv2.Laplacian(gray, cv2.CV_32F).var())
                    motion = (
                        0.0
                        if previous is None or previous.shape != gray.shape
                        else float(
                            np.mean(np.abs(gray.astype(np.float32) - previous.astype(np.float32)))
                        )
                    )
                    score = frame_score(detail, motion)
                    if score > best_score:
                        best_score = score
                        best_frame = frame_index
                    previous = gray
            finally:
                capture.release()
            start, length = representative_window(best_frame, fps, total_frames)
            self.preview_start_seconds.set(f"{start:.2f}")
            self.preview_seconds.set(f"{length:.2f}")
            self.logbox.log(
                f"代表区間を設定: {start:.2f}秒から {length:.2f}秒（解析score={best_score:.2f}）"
            )
        except Exception as exc:
            self.logbox.log(f"代表区間の自動選択エラー: {exc}")

    # {
    # 責務: [ open_scores: 候補のスコアJSONを既定のアプリで開く ]
    # 処理: [ 1: スコアJSONのパスを決める, 2: ファイルの存在を確認する, 3: 既定のアプリで開く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # エラー: [ Exception: 開けない場合はログへ出す ]
    # }
    def open_scores(self):
        path = Path(self.output_path.get()) / (
            "candidate_ranking.json" if self.profile.get() == "all" else "candidate_scores.json"
        )
        if not path.is_file():
            self.logbox.log(f"ランキングJSONがありません: {path}")
            return
        try:
            os.startfile(str(path))
        except Exception as exc:
            self.logbox.log(f"ランキング表示エラー: {exc}")

    # {
    # 責務: [ open_comparison: 候補比較画像を既定のアプリで開く ]
    # 処理: [ 1: 比較画像のパスを決める, 2: ファイルの存在を確認する, 3: 既定のアプリで開く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # エラー: [ Exception: 開けない場合はログへ出す ]
    # }
    def open_comparison(self):
        path = Path(self.output_path.get()) / "candidate_comparison.png"
        if not path.is_file():
            self.logbox.log(f"候補比較画像がありません（候補全生成後に作られます）: {path}")
            return
        try:
            os.startfile(path)
        except Exception as exc:
            self.logbox.log(f"候補比較画像を開けません: {exc}")

    # {
    # 責務: [ load_ranking: ランキングJSONを読み込んで表へ表示する ]
    # 処理: [ 1: ランキングJSONのパスを決める, 2: ファイルの存在を確認する, 3: 表の既存行を消す, 4: 行を解析して表へ入れる, 5: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # エラー: [ ValueError: JSONの解析に失敗した場合（ログへ出す） ]
    # }
    def load_ranking(self):
        path = Path(self.output_path.get()) / ranking_file_name(self.profile.get())
        if not path.is_file():
            self.logbox.log(f"ランキングJSONがありません: {path}")
            return
        try:
            rows = parse_ranking_rows(path.read_text(encoding="utf-8"))
            for item in self.ranking.get_children():
                self.ranking.delete(item)
            self.ranking_data = {}
            for index, item in enumerate(rows, 1):
                row_id = self.ranking.insert(
                    "",
                    "end",
                    values=ranking_row_values(index, item, self.profile.get()),
                )
                self.ranking_data[row_id] = item
            self.logbox.log(f"ランキングを読み込みました: {len(rows)}件")
        except Exception as exc:
            self.logbox.log(f"ランキング読込エラー: {exc}")

    # {
    # 責務: [ open_selected_candidate: ランキングで選んだ候補動画を開く ]
    # 処理: [ 1: ランキングの選択を確認する, 2: 選択行の値を取得する, 3: 候補動画が無ければログへ出す, 4: 既定のアプリで開く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 既定のアプリで動画を開く ]
    # }
    def open_selected_candidate(self):
        selection = self.ranking.selection()
        if not selection:
            self.logbox.log("ランキングから候補を選択してください")
            return
        path = self.ranking.item(selection[0], "values")[5]
        if not Path(path).is_file():
            self.logbox.log(f"候補動画が見つかりません: {path}")
            return
        try:
            os.startfile(path)
        except Exception as exc:
            self.logbox.log(f"候補動画を開けません: {exc}")

    # {
    # 責務: [ open_selected_mask: ランキングで選んだマスクプレビューを開く ]
    # 処理: [ 1: ランキングの選択を確認する, 2: 選択行の値を取得する, 3: マスクプレビューが無ければログへ出す, 4: 既定のアプリで開く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 既定のアプリで画像を開く ]
    # }
    def open_selected_mask(self):
        selection = self.ranking.selection()
        if not selection:
            self.logbox.log("ランキングから候補を選択してください")
            return
        path = self.ranking.item(selection[0], "values")[6]
        if not Path(path).is_file():
            self.logbox.log(f"マスクプレビューが見つかりません: {path}")
            return
        try:
            os.startfile(path)
        except Exception as exc:
            self.logbox.log(f"マスクプレビューを開けません: {exc}")

    # {
    # 責務: [ show_selected_diagnostics: ランキングで選んだ候補の診断情報を表示する ]
    # 処理: [ 1: ランキングの選択を確認する, 2: 候補の情報を取得する, 3: 診断内容をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def show_selected_diagnostics(self):
        selection = self.ranking.selection()
        if not selection:
            self.logbox.log("ランキングから候補を選択してください")
            return
        item = self.ranking_data.get(selection[0])
        if item is None:
            self.logbox.log("ランキングを読み込み直してください")
            return
        fields = (
            ("score", "総合スコア"),
            ("profile", "候補"),
            ("object_preset", "強調対象プリセット"),
            ("surface_preset", "透過対象プリセット"),
            ("reference_preset", "強調対象参考画像の形状ヒント"),
            ("reference_image_count", "強調対象参考画像数"),
            ("surface_reference_dir", "透過対象参考画像"),
            ("surface_reference_image_count", "透過対象参考画像数"),
            ("surface_reference_clusters", "透過対象の色クラスタ"),
            ("tracking_confidence", "追跡信頼度"),
            ("target_motion", "対象移動量"),
            ("camera_motion", "カメラ移動量"),
            ("temporal_shape_consistency", "形状の時間安定"),
            ("temporal_fusion_frames", "時間融合フレーム数"),
            ("temporal_fusion_strength", "時間融合の平均強度"),
            ("observed_color_frames", "観測色蓄積フレーム数"),
            ("flicker", "フリッカー"),
            ("noise", "ノイズ増加"),
            ("halo", "ハロー"),
            ("clipping", "白飛び・黒潰れ"),
            ("scene_change_count", "シーン切替"),
            ("mask_reinitialize_count", "マスク再初期化"),
            ("track_reacquire_count", "追跡再取得"),
        )
        lines = ["候補診断", ""]
        for key, label in fields:
            value = item.get(key, "-")
            lines.append(
                f"{label}: {value:.4f}" if isinstance(value, float) else f"{label}: {value}"
            )
        dialog = tk.Toplevel(self)
        dialog.title("候補診断")
        text = tk.Text(dialog, width=54, height=len(lines) + 2, wrap="word")
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")
        text.pack(padx=12, pady=12)

    # {
    # 責務: [ render_selected_candidate: ランキングで選んだ候補を描画する ]
    # 処理: [ 1: ランキングの選択を確認する, 2: プロファイルが描画対象か確認する, 3: 描画処理を実行する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 描画結果の画像または動画を作成する ]
    # }
    def render_selected_candidate(self):
        selection = self.ranking.selection()
        if not selection:
            self.logbox.log("ランキングから候補を選択してください")
            return
        profile = self.ranking.item(selection[0], "values")[1]
        if profile not in {
            "color",
            "color_strong",
            "shape",
            "shape_strong",
            "balanced",
            "balanced_strong",
            "conservative",
            "observed_color",
            "observed_conservative",
        }:
            self.logbox.log(f"全尺レンダリングできない候補です: {profile}")
            return
        self.profile.set(profile)
        self.preview_start_seconds.set("0")
        self.preview_seconds.set("0")
        self.logbox.log(f"全尺レンダリング開始: {profile}")
        self.start()

    # {
    # 責務: [ _path_row: パス入力欄と参照ボタンの行を作る ]
    # 処理: [ 1: 行のFrameを作る, 2: ラベルと入力欄を置く, 3: 参照ボタンを置く ]
    # 引数: [ label: 項目名, variable: パスの変数, output: 出力用の参照か ]
    # 戻り値: [  ]
    # }
    def _path_row(self, label, variable, output):
        row = ttk.Frame(self)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        ttk.Button(
            row, text="フォルダ", command=lambda: self._choose_directory(variable, output)
        ).pack(side="left", padx=(4, 0))
        ttk.Button(row, text="ファイル", command=lambda: self._choose_file(variable, output)).pack(
            side="left", padx=4
        )

    # {
    # 責務: [ _choose_directory: フォルダ選択ダイアログで選んだパスを変数へ設定する ]
    # 処理: [ 1: 用途に応じたダイアログを開く, 2: 選択されたら変数へ設定する ]
    # 引数: [ variable: 設定する変数, output: 出力用の参照か ]
    # 戻り値: [  ]
    # }
    def _choose_directory(self, variable, output):
        value = filedialog.askdirectory(
            title="入力フォルダを選択" if not output else "出力フォルダを選択"
        )
        if value:
            variable.set(value)

    # {
    # 責務: [ _choose_file: ファイル選択ダイアログで選んだパスを変数へ設定する ]
    # 処理: [ 1: 動画・画像の種類を用意する, 2: 出力用なら保存ダイアログを開く, 3: 入力用なら読み込みダイアログを開く, 4: 選択されたら変数へ設定する ]
    # 引数: [ variable: 設定する変数, output: 出力用の参照か ]
    # 戻り値: [  ]
    # }
    def _choose_file(self, variable, output):
        video_types = [("動画", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v"), ("すべて", "*.*")]
        image_types = [("画像", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"), ("すべて", "*.*")]
        if output:
            value = filedialog.asksaveasfilename(
                title="出力動画ファイルを指定", defaultextension=".mp4", filetypes=video_types
            )
        else:
            value = filedialog.askopenfilename(
                title="入力ファイルを選択",
                filetypes=video_types if self.mode.get() == "video" else image_types,
            )
        if value:
            variable.set(value)

    # {
    #   責務: [start: 東華エンハンサーの処理を入力検証の後に別プロセスで開始する]
    #   処理: [1: 処理中でないことを確認する, 2: 設定のスナップショットを取り検証する, 3: 設定を保存し実行ファイルを確認する, 4: 起動コマンドとプレビュー範囲を組み立てる, 5: 別スレッドで実行しログと評価履歴を出す]
    #   引数: [self: タブ]
    #   戻り値: []
    #   副作用: [設定ファイルを書き込み、子プロセスを起動し、評価履歴を書き込む。結果はログへ出力する]
    #   エラー: [入力・実行ファイルの問題はログへ出して戻る。子プロセス中の例外はログへ出す]
    # }
    def start(self):
        if self.process and self.process.poll() is None:
            self.logbox.log("処理中です")
            return
        settings = self.settings()
        source = Path(settings.input_path)
        reference_path = settings.reference_path
        surface_reference_path = settings.surface_reference_path
        error = validate_run_request(
            settings,
            source_exists=source.exists(),
            source_is_dir=source.is_dir(),
            reference_is_dir=Path(reference_path).is_dir(),
            surface_reference_is_dir=Path(surface_reference_path).is_dir(),
        )
        if error:
            self.logbox.log(error)
            return
        self.save_settings()
        executable = packaged_executable("Touka")
        if not executable.is_file():
            self.logbox.log(f"Touka が未導入です: {executable}")
            return
        preview_start, preview_seconds = parse_preview_range(settings)
        cpu_cores = settings.cpu_cores.strip()
        command = build_enhancer_command(
            settings, str(executable), preview_start, preview_seconds
        )
        target = Path(settings.output_path)

        # {
        # 責務: [ worker: 強調処理の子プロセスを実行し、出力をログへ流す ]
        # 処理: [ 1: 子プロセスを起動する, 2: 出力を1行ずつログへ出す, 3: 終了コードをログへ出す ]
        # 引数: [  ]
        # 戻り値: [  ]
        # エラー: [ Exception: 起動に失敗した場合はログへ出す ]
        # }
        def worker():
            try:
                self.process = subprocess.Popen(
                    command,
                    cwd=str(executable.parent),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                self.logbox.log(ProcessCpuLimiter.apply(self.process.pid, cpu_cores))
                for line in self.process.stdout or []:
                    self.logbox.log(line.rstrip())
                code = self.process.wait()
                self.logbox.log(f"完了 (code={code})")
                if code == 0:
                    history_dir = resolve_history_dir(settings)
                    evaluator = ToukaEvaluator()
                    record = evaluator.evaluate(
                        str(source), str(target), settings.profile, settings.object_preset
                    )
                    history = evaluator.write_history(history_dir, record)
                    self.logbox.log(f"評価履歴を保存しました: {history}")
            except Exception as exc:
                self.logbox.log(f"エラー: {exc}")

        _safe_thread(self.logbox, worker)

    # {
    # 責務: [ stop: 強調処理の子プロセスへ停止を要求する ]
    # 処理: [ 1: 実行中の子プロセスを確認する, 2: 終了を要求する, 3: 停止要求をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.logbox.log("停止要求を送信しました")
