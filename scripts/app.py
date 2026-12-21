import sys
from pathlib import Path

if __package__ in (None, ""):
    application_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(application_root))
    sys.path.insert(0, str(application_root / "src"))
    __package__ = "scripts"

from .context import *
from .context import _safe_thread
from .services import *
from .tabs.flat_file_copy import FlatFileCopyTab
from .tabs.tag_deleter import TagDeleterTab
from .tabs.tag_splitter import TagSplitterTab
from .tabs.tag_replacer import TagReplacerTab
from .tabs.text_merger import TextMergerTab
from .tabs.start_webui import StartWebUITab
from .tabs.random_image import RandomImageTab
from .tabs.random_img2img import RandomImg2ImgTab
from .tabs.folder_tagger import FolderTaggerTab
from .tabs.ai_image_cluster import AIImageClusterTab
from .tabs.random_line_picker import RandomLinePickerTab
from .tabs.body_prompt import BodyPromptTab
from .tabs.check_braces import CheckBracesTab
from .tabs.screenshot_from_movie import ScreenshotFromMovieTab
from .tabs.images_to_webp import ImagesToWebpTab
from .tabs.duplicate_line_delete import DuplicateLineDeleteTab
from .tabs.ffmpeg_repair import FfmpegRepairTab
from .tabs.zipper import ZipperTab
from .tabs.youtube_downloader import YouTubeDownloaderTab
from .tabs.video_reencoder import VideoReencoderTab
from .tabs.character_registry import CharacterRegistryTab
from .tabs.dependency_status import DependencyStatusTab
from .tabs.ollama_prompt import OllamaPromptTab
from .tabs.touka_enhancer import ToukaEnhancerTab
from .tabs.touka_training import ToukaTrainingTab
from .tabs.model_training import ModelTrainingTab
from .tabs.outfit_wildcard import OutfitWildcardTab
from .tabs.touka_evaluation_report import ToukaEvaluationReportTab
from .tabs.wildcard_checker import WildcardCheckerTab
from .tabs.wildcard_move import WildcardMoveTab
from .tabs.prompt_generate import PromptGenerateTab
from .tabs.tag_to_prompt import TagToPromptTab
from .tabs.movie_to_text import MovieToTextTab
from .widgets.scrollable_tab_container import ScrollableTabContainer
from .widgets.tk_tab_settings_adapter import TkTabSettingsAdapter
from .widgets.tab_navigation import TabNavigation
from .widgets.dark_theme import DarkTheme, mark_primary_actions
from .runtime_python import venv_python


# {
#   責務: [選択したbackendのGUIを別Python processで起動する]
#   処理: [1: backendのruntime directoryを解決する, 2: venvのPythonを解決する, 3: KADOKA_TOOLS_BACKENDを設定して子processを起動する]
#   引数: [backend: 起動するbackend ID]
#   戻り値: [subprocess.Popen: 起動した子process]
#   エラー: [FileNotFoundError: GUI起動用Pythonが無い場合]
#   副作用: [子processを起動する]
# }
def _launch_backend_gui(backend):
    runtime_directory = configured_backend_runtime_directory(backend)
    python_path = venv_python(runtime_directory / "venv")
    if python_path is None:
        raise FileNotFoundError(f"GUI起動用Pythonがありません: {runtime_directory}")

    environment = os.environ.copy()
    environment["KADOKA_TOOLS_BACKEND"] = backend
    creationflags = 0x00000200 if os.name == "nt" else 0
    return subprocess.Popen(
        [str(python_path), str(Path(__file__).resolve()), "--backend", backend],
        cwd=str(SD_ROOT),
        env=environment,
        creationflags=creationflags,
    )


# {
#   責務: [起動時にバックエンド選択windowを表示し、選んだGUIを起動する]
#   処理: [1: 選択windowとボタンを作る, 2: ボタンはchooseへbackendを渡す, 3: 起動成功時だけwindowを閉じる, 4: mainloopで選択を待つ]
#   引数: [なし]
#   戻り値: [None]
#   副作用: [Tk windowを作り、子processを起動する]
# }
def show_backend_selector():
    selector = tk.Tk()
    DarkTheme().apply(selector)
    selector.title("Kadoka Tools - 生成バックエンド選択")
    selector.geometry("520x250")
    selector.resizable(False, False)

    frame = ttk.Frame(selector, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(
        frame,
        text="生成に使うバックエンドを選んでください",
        font=("TkDefaultFont", 13, "bold"),
    ).pack(pady=(0, 14))
    status = tk.StringVar(value=f"checkpoint: {CHECKPOINTS_DIR}\nwildcard: {WILDCARDS_DIR}")

    # {
    #   責務: [指定backendのGUI起動を試み、成功時だけ選択windowを閉じる]
    #   処理: [1: _launch_backend_guiを呼ぶ, 2: 失敗時はstatusへ例外を表示して戻る, 3: 成功時にselectorを破棄する]
    #   引数: [backend: 選択されたbackend ID]
    #   戻り値: [None]
    # }
    def choose(backend):
        try:
            _launch_backend_gui(backend)
        except Exception as exc:
            status.set(f"起動エラー: {type(exc).__name__}: {exc}")
            return
        selector.destroy()

    ttk.Button(
        frame,
        text="WebUI1111 で開く",
        command=lambda: choose("a1111"),
    ).pack(fill="x", pady=4)
    ttk.Button(
        frame,
        text="ComfyUI で開く",
        command=lambda: choose("comfyui"),
    ).pack(fill="x", pady=4)
    ttk.Label(frame, textvariable=status, justify="left", wraplength=475).pack(
        anchor="w", pady=(14, 0)
    )
    selector.mainloop()


# {
#   責務: [全tabを束ねるメインwindowを表す]
#   フィールド: [tab_frames: tabごとの表示frame, tab_buttons: タブ切替ボタン, tab_indicators: 選択中の下線, tab_instances: 初期化済みtab, last_settings_store: 設定保存adapter, tab_navigation: タブ一覧navigation, current_tab_index: 表示中のタブ番号]
# }
class TabbedToolsApp(tk.Tk):
    # {
    #   責務: [__init__: Tabbed Tools GUIと全tabを初期化する]
    #   処理: [user_data pathをcomposition rootで解決し, Tk adapterと純Python settings storeを接続する]
    #   引数: [self: application window]
    #   戻り値: []
    # }
    def __init__(self):
        super().__init__()
        DarkTheme().apply(self)
        self.title(f"Kadoka Tools - {BACKEND_DISPLAY_NAME} Tabbed GUI")
        self.geometry("1080x760")
        self.minsize(900, 600)
        settings_path = USER_INPUT_DIR / "config" / "common" / "last_settings.json"
        self.last_settings_store = TkTabSettingsAdapter(
            create_configured_last_settings_store(settings_path)
        )

        tab_titles = [
            (f"{BACKEND_DISPLAY_NAME}起動", StartWebUITab),
            ("random txt2img", RandomImageTab),
            ("Prompt生成", PromptGenerateTab),
            ("Random img2img", RandomImg2ImgTab),
            ("Folder Tagger", FolderTaggerTab),
            ("AI画像クラスタ", AIImageClusterTab),
            ("Random Line Picker", RandomLinePickerTab),
            ("Body Prompt", BodyPromptTab),
            ("Tag Deleter", TagDeleterTab),
            ("Tag Splitter", TagSplitterTab),
            ("Tag Replacer", TagReplacerTab),
            ("Tag to Prompt", TagToPromptTab),
            ("Flat Copy/Move", FlatFileCopyTab),
            ("Text Merger", TextMergerTab),
            ("Movie Frames", ScreenshotFromMovieTab),
            ("Movie to Text", MovieToTextTab),
            ("画像をWEBP変換", ImagesToWebpTab),
            ("重複行削除", DuplicateLineDeleteTab),
            ("ffmpeg修復", FfmpegRepairTab),
            ("Brace Check", CheckBracesTab),
            ("Wildcard Check", WildcardCheckerTab),
            ("Wildcard Move", WildcardMoveTab),
            ("Zipper", ZipperTab),
            ("YouTube Downloader", YouTubeDownloaderTab),
            ("Video Reencoder", VideoReencoderTab),
            ("依存状態", DependencyStatusTab),
            ("Ollama Prompt", OllamaPromptTab),
            ("半透明素材強調", ToukaEnhancerTab),
            ("Touka評価履歴", ToukaEvaluationReportTab),
            ("Character Registry", CharacterRegistryTab),
            ("Touka学習", ToukaTrainingTab),
            ("服装ワイルドカード", OutfitWildcardTab),
            ("モデル学習", ModelTrainingTab),
        ]

        self.tab_frames = []
        self.tab_buttons = []
        self.tab_indicators = []
        self.tab_instances = []

        navigation = TabNavigation(self)
        navigation.pack(fill="x", pady=(4, 0))
        self.tab_navigation = navigation

        content = ttk.Frame(self)
        content.pack(fill="both", expand=True, padx=4, pady=4)
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)

        half = (len(tab_titles) + 1) // 2
        for index, (title, cls) in enumerate(tab_titles):
            try:
                frame = ScrollableTabContainer(content)
                tab = cls(frame.content)
                self.last_settings_store.restore(tab)
                tab.pack(fill="both", expand=True)
            except Exception as e:
                frame = ttk.Frame(content, padding=10)
                ttk.Label(
                    frame, text=f"{title} の初期化に失敗しました: {type(e).__name__}: {e}"
                ).pack(anchor="w")
                tab = None
            frame.grid(row=0, column=0, sticky="nsew")
            self.tab_frames.append(frame)
            if tab is not None:
                self.tab_instances.append(tab)

            btn_parent = navigation.first_row if index < half else navigation.second_row
            cell = tk.Frame(btn_parent, bg=DarkTheme.BACKGROUND)
            cell.pack(side="left", padx=(0, 4), pady=(4, 0))
            btn = tk.Button(
                cell,
                text=title,
                relief="flat",
                bd=0,
                bg=DarkTheme.BACKGROUND,
                fg=DarkTheme.MUTED,
                activebackground=DarkTheme.PANEL,
                activeforeground=DarkTheme.TEXT,
                highlightthickness=0,
                padx=12,
                pady=5,
                cursor="hand2",
                command=lambda idx=index: self.show_tab(idx),
            )
            btn.pack(side="top")
            indicator = tk.Frame(cell, height=2, bg=DarkTheme.BACKGROUND)
            indicator.pack(side="top", fill="x")
            self.tab_buttons.append(btn)
            self.tab_indicators.append(indicator)

        for frame in self.tab_frames:
            mark_primary_actions(frame)
        self.current_tab_index = None
        self.show_tab(0)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # {
    #   責務: [_close: GUI終了前にtab設定を保存してwindowを閉じる]
    #   処理: [Tk adapterへtab一覧を渡し, 保存エラー後もwindow破棄を続ける]
    #   引数: [self: application window]
    #   戻り値: []
    # }
    def _close(self):
        try:
            self.last_settings_store.save(self.tab_instances)
        except OSError:
            pass
        self.destroy()

    # {
    #   責務: [show_tab: 指定したタブを前面に出し、選択中の印を付け替える]
    #   処理: [1: 前のタブの文字と下線を通常色へ戻す, 2: 対象タブを前面に出す, 3: 対象タブの文字と琥珀色の下線を強調する]
    #   引数: [self: application window, index: 表示するタブの番号]
    #   戻り値: []
    # }
    def show_tab(self, index: int):
        if self.current_tab_index is not None:
            self.tab_buttons[self.current_tab_index].config(fg=DarkTheme.MUTED)
            self.tab_indicators[self.current_tab_index].config(bg=DarkTheme.BACKGROUND)
        self.tab_frames[index].tkraise()
        self.tab_buttons[index].config(fg=DarkTheme.TEXT)
        self.tab_indicators[index].config(bg=DarkTheme.ACCENT)
        self.tab_navigation.reveal(self.tab_buttons[index])
        self.current_tab_index = index


# {
#   責務: [GUIアプリを生成してイベントループを開始する]
#   処理: [1: TabbedToolsAppを生成する, 2: mainloopを実行する]
#   引数: [なし]
#   戻り値: [None]
#   副作用: [Tk windowを表示する]
# }
def main():
    app = TabbedToolsApp()
    app.mainloop()


if __name__ == "__main__":
    main()
