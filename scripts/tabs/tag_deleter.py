from ..context import *
from ..context import _safe_thread
from ..services import *
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.tag_deleter_settings import TagDeleterSettings

# {
# 責務: [ TagDeleterTab: プロンプトから削除タグを取り除くタブを管理する ]
# フィールド: [ delete_tag_path: 削除タグ一覧のパス, prompt_target_path: 対象プロンプトのパス, preset_store: プリセット保存先, preset_name: 選択中プリセット名 ]
# 処理: [ 1: 画面部品を配置する, 2: 削除タグ一覧を読み込む, 3: 対象プロンプトからタグを除く ]
# }
class TagDeleterTab(ttk.Frame):
    DEFAULT_DELETE_TAG = str(INPUT_MODELS_DIR / "tag_deleter" / "tagger_ng_tags_for_character.txt")

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10)
        self.delete_tag_path = tk.StringVar(value=self.DEFAULT_DELETE_TAG)
        self.prompt_target_path = tk.StringVar(value="")
        self.preset_store = PresetStore("tag_deleter")
        self.preset_name = tk.StringVar()
        self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: 削除タグ一覧の欄を置く, 2: 対象プロンプトの欄と参照ボタンを置く, 3: 実行ボタンとプリセット欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        LabeledPathRow(self, "delete_tag_input", self.delete_tag_path, mode="file", filetypes=[("Text files", "*.txt"), ("All files", "*.*")]).pack(fill="x", pady=4)

        frame = ttk.Frame(self)
        frame.pack(fill="x", pady=4)
        ttk.Label(frame, text="prompt_file_input / dir", width=22).pack(side="left", padx=(0, 6))
        ttk.Entry(frame, textvariable=self.prompt_target_path).pack(side="left", fill="x", expand=True)
        ttk.Button(frame, text="ファイル参照", command=self.select_prompt_file).pack(side="left", padx=(6, 0))
        ttk.Button(frame, text="フォルダ参照", command=self.select_prompt_dir).pack(side="left", padx=(6, 0))

        buttons = ttk.Frame(self); buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="実行", command=self.run_thread).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16,4)); self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18); self.preset_combo.pack(side="left"); ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4); ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self.logbox.log(f"delete_tag_input 初期値: {self.DEFAULT_DELETE_TAG}")
        self._refresh_preset_choices()

    # {
    # 責務: [ _refresh_preset_choices: プリセット候補を再読込する ]
    # 処理: [ 1: 保存済みプリセット名を取得する, 2: 選択欄の候補へ反映する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _refresh_preset_choices(self): self.preset_combo.configure(values=self.preset_store.names())

    # {
    #   責務: [settings: 画面のTk変数をTagDeleterSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [TagDeleterSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return TagDeleterSettings(delete_tag_path=self.delete_tag_path.get(), prompt_target_path=self.prompt_target_path.get())

    # {
    # 責務: [ save_preset: 現在の設定をプリセットとして保存する ]
    # 処理: [ 1: 設定をプリセット形式へ変換する, 2: 保存する, 3: 候補を更新する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset()); self.preset_name.set(path.stem); self._refresh_preset_choices(); self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error: self.logbox.log(f"プリセット保存エラー: {error}")

    # {
    # 責務: [ load_preset: 選択中のプリセットを画面へ読み込む ]
    # 処理: [ 1: プリセットを読み込む, 2: 画面へ反映する, 3: 失敗時はログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def load_preset(self):
        try:
            s = TagDeleterSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings()); self.delete_tag_path.set(s.delete_tag_path); self.prompt_target_path.set(s.prompt_target_path); self.logbox.log("プリセットを読み込みました")
        except Exception as error: self.logbox.log(f"プリセット読込エラー: {error}")

    # {
    # 責務: [ select_prompt_file: 対象プロンプトのファイルを選択する ]
    # 処理: [ 1: ファイル選択ダイアログを開く, 2: 選択されたら対象欄へ設定する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def select_prompt_file(self):
        path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if path:
            self.prompt_target_path.set(path)

    # {
    # 責務: [ select_prompt_dir: 対象プロンプトのフォルダを選択する ]
    # 処理: [ 1: フォルダ選択ダイアログを開く, 2: 選択されたら対象欄へ設定する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def select_prompt_dir(self):
        path = filedialog.askdirectory()
        if path:
            self.prompt_target_path.set(path)

    # {
    # 責務: [ run_thread: タグ削除処理を別スレッドで開始する ]
    # 処理: [ 1: 処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def run_thread(self):
        threading.Thread(target=self.process_files, daemon=True).start()

    # {
    # 責務: [ normalize_tag: タグを比較用の表記へ正規化する ]
    # 処理: [ 1: 前後の空白を除く, 2: 空白と下線を単一の空白へ置換する, 3: 大文字小文字を区別しない形にする ]
    # 引数: [ tag: 正規化するタグ ]
    # 戻り値: [ normalized: 正規化後のタグ ]
    # }
    @staticmethod
    def normalize_tag(tag: str) -> str:
        return re.sub(r"[\s_]+", " ", tag.strip().casefold())

    # {
    # 責務: [ is_protected_prompt_token: 削除から保護すべきトークンかを判定する ]
    # 処理: [ 1: 前後の空白を除く, 2: 特殊トークンか照合する, 3: 結果を返す ]
    # 引数: [ tag: 判定するトークン ]
    # 戻り値: [ protected: 保護対象ならtrue ]
    # }
    @staticmethod
    def is_protected_prompt_token(tag: str) -> bool:
        token = tag.strip()
        return bool(re.fullmatch(r"__.+__", token) or re.fullmatch(r"<\s*(?:lora|lyco|hypernet|embedding)\s*:[^>]+>", token, re.IGNORECASE))

    # {
    # 責務: [ load_delete_tags: 削除タグ一覧ファイルを読み込み正規化した集合を作る ]
    # 処理: [ 1: ファイルをUTF-8で開く, 2: 空行を読み飛ばす, 3: 末尾のカンマを除く, 4: 正規化して集合へ入れる ]
    # 引数: [ file_path: 削除タグ一覧のパス ]
    # 戻り値: [ tags: 正規化済み削除タグの集合 ]
    # エラー: [ OSError: ファイルを開けない場合 ]
    # }
    @staticmethod
    def load_delete_tags(file_path: str) -> set[str]:
        tags: set[str] = set()
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                tag = line.strip()
                if not tag:
                    continue
                if tag.endswith(","):
                    tag = tag[:-1].strip()
                if tag:
                    tags.add(TagDeleterTab.normalize_tag(tag))
        return tags

    # {
    # 責務: [ clean_prompt_line: 1行のプロンプトから削除対象タグを取り除く ]
    # 処理: [ 1: 改行の有無を保持する, 2: 空行ならそのまま返す, 3: カンマ区切りに分ける, 4: 削除対象と保護対象を除外する, 5: 残りを結合して返す ]
    # 引数: [ line: 対象の1行, delete_tags: 削除タグの集合 ]
    # 戻り値: [ new_line: 処理後の行 ]
    # }
    @staticmethod
    def clean_prompt_line(line: str, delete_tags: set[str]) -> str:
        has_newline = line.endswith("\n")
        stripped_line = line.rstrip("\n").strip()
        if not stripped_line:
            return "\n" if has_newline else ""
        parts = [p.strip() for p in stripped_line.split(",")]
        filtered_parts = [
            part for part in parts
            if part and (TagDeleterTab.is_protected_prompt_token(part) or TagDeleterTab.normalize_tag(part) not in delete_tags)
        ]
        new_line = ",".join(filtered_parts)
        if has_newline:
            new_line += "\n"
        return new_line

    # {
    # 責務: [ get_target_txt_files: 対象パスからtxtファイルの一覧を得る ]
    # 処理: [ 1: パスがファイルなら拡張子を確認する, 2: フォルダならtxtを列挙する, 3: それ以外は空を返す ]
    # 引数: [ target_path: ファイルまたはフォルダのパス ]
    # 戻り値: [ files: 対象txtの一覧 ]
    # }
    @staticmethod
    def get_target_txt_files(target_path: str) -> list[Path]:
        path = Path(target_path)
        if path.is_file():
            return [path] if path.suffix.lower() == ".txt" else []
        if path.is_dir():
            return sorted([p for p in path.iterdir() if p.is_file() and p.suffix.lower() == ".txt"])
        return []

    # {
    # 責務: [ process_files: 対象txtから削除タグを取り除いて書き戻す ]
    # 処理: [ 1: 削除タグ一覧と対象の指定を検証する, 2: 削除タグ一覧を読み込む, 3: 対象txtを列挙する, 4: 各行を処理して書き戻す, 5: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 対象のtxtファイルを上書きする ]
    # }
    def process_files(self):
        s = self.settings()
        delete_tag_file = s.delete_tag_path.strip()
        prompt_target = s.prompt_target_path.strip()
        if not delete_tag_file:
            self.logbox.log("エラー: delete_tag_input が未指定です")
            return
        if not prompt_target:
            self.logbox.log("エラー: prompt_file_input またはディレクトリが未指定です")
            return
        try:
            self.logbox.log("処理開始")
            self.logbox.log(f"delete_tag_input: {delete_tag_file}")
            self.logbox.log(f"処理対象: {prompt_target}")
            delete_tags = self.load_delete_tags(delete_tag_file)
            self.logbox.log(f"削除対象タグ数: {len(delete_tags)}")
            target_files = self.get_target_txt_files(prompt_target)
            if not target_files:
                self.logbox.log("エラー: 処理対象の .txt ファイルが見つかりませんでした")
                return

            total_changed = 0
            total_lines = 0
            for file_path in target_files:
                with open(file_path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                new_lines = []
                changed_count = 0
                for line in lines:
                    new_line = self.clean_prompt_line(line, delete_tags)
                    if new_line != line:
                        changed_count += 1
                    new_lines.append(new_line)
                with open(file_path, "w", encoding="utf-8") as f:
                    f.writelines(new_lines)
                total_changed += changed_count
                total_lines += len(lines)
                self.logbox.log(f"完了: {file_path} / 変更行数: {changed_count} / 総行数: {len(lines)}")

            self.logbox.log("----")
            self.logbox.log("全処理完了")
            self.logbox.log(f"処理ファイル数: {len(target_files)}")
            self.logbox.log(f"合計行数: {total_lines}")
            self.logbox.log(f"合計変更行数: {total_changed}")
            self.logbox.log("すべて上書き保存しました")
        except Exception as e:
            self.logbox.log(f"エラー発生: {e}")
