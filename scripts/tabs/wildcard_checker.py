from __future__ import annotations

import re
import threading
from pathlib import Path

from ..context import *
from ..services import *
from ..widgets.preset_store import PresetStore
from ..backend.wildcard_reference_index import build_reference_index, reference_key
from comfyui_support_tools.shared.contracts.wildcard_checker_settings import WildcardCheckerSettings


class WildcardCheckerTab(ttk.Frame):
    """ワイルドカード参照の存在確認と、表記ゆれの安全な修正を行う。"""

    REFERENCE_PATTERN = re.compile(r"__([^\r\n]+?)__")

    def __init__(self, master):
        super().__init__(master, padding=10)
        self.root_dir = tk.StringVar(value=str(WILDCARDS_DIR))
        self.auto_fix = tk.BooleanVar(value=False)
        self.preset_store = PresetStore("wildcard_checker")
        self.preset_name = tk.StringVar()
        self._build()

    def _build(self):
        LabeledPathRow(self, "wildcard root", self.root_dir, mode="dir").pack(fill="x", pady=4)
        ttk.Checkbutton(self, text="確認できた表記ゆれ（大小文字・\\ /）を自動修正", variable=self.auto_fix).pack(anchor="w", pady=4)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="参照を検査", command=self.start).pack(side="left")
        ttk.Label(buttons, text="preset").pack(side="left", padx=(16, 4))
        self.preset_combo = ttk.Combobox(buttons, textvariable=self.preset_name, width=18)
        self.preset_combo.pack(side="left")
        ttk.Button(buttons, text="保存", command=self.save_preset).pack(side="left", padx=4)
        ttk.Button(buttons, text="読込", command=self.load_preset).pack(side="left", padx=4)
        self.logbox = LogBox(self)
        self.logbox.pack(fill="both", expand=True)
        self._refresh_preset_choices()

    def _refresh_preset_choices(self):
        self.preset_combo.configure(values=self.preset_store.names())

    # {
    #   責務: [settings: 画面のTk変数をWildcardCheckerSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [WildcardCheckerSettings: 処理へ渡す設定値]
    # }
    def settings(self):
        return WildcardCheckerSettings(root_dir=self.root_dir.get(), auto_fix=self.auto_fix.get())

    def save_preset(self):
        try:
            path = self.preset_store.save(self.preset_name.get(), self.settings().to_preset())
            self.preset_name.set(path.stem)
            self._refresh_preset_choices()
            self.logbox.log(f"プリセットを保存しました: {path}")
        except Exception as error:
            self.logbox.log(f"プリセット保存エラー: {error}")

    def load_preset(self):
        try:
            s = WildcardCheckerSettings.from_preset(self.preset_store.load(self.preset_name.get()), self.settings())
            self.root_dir.set(s.root_dir)
            self.auto_fix.set(s.auto_fix)
            self.logbox.log("プリセットを読み込みました")
        except Exception as error:
            self.logbox.log(f"プリセット読込エラー: {error}")

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        s = self.settings()
        root = Path(s.root_dir.strip()).expanduser()
        if not root.is_dir():
            self.logbox.log(f"wildcard rootが存在しません: {root}")
            return
        files = sorted((path for path in root.rglob("*.txt") if path.is_file()), key=lambda path: path.as_posix().casefold())
        index = build_reference_index(root, files)
        missing = 0
        repaired = 0
        checked = 0
        self.logbox.log(f"検査開始: {len(files)} ファイル / root={root}")
        for path in files:
            try:
                original = path.read_text(encoding="utf-8")
            except OSError as error:
                self.logbox.log(f"読込失敗: {path}: {error}")
                continue
            replacements = []
            for match in self.REFERENCE_PATTERN.finditer(original):
                raw = match.group(1)
                normalized, key = reference_key(raw)
                if not key:
                    continue
                checked += 1
                canonical = index.get(key)
                if canonical is None:
                    missing += 1
                    self.logbox.log(f"欠損参照: {path.relative_to(root)} -> __{raw}__")
                    continue
                if s.auto_fix and raw != canonical:
                    replacements.append((match.start(1), match.end(1), canonical))
            if replacements:
                updated = original
                for start, end, canonical in reversed(replacements):
                    updated = updated[:start] + canonical + updated[end:]
                try:
                    path.write_text(updated, encoding="utf-8")
                    repaired += len(replacements)
                    self.logbox.log(f"修正: {path.relative_to(root)} ({len(replacements)}箇所)")
                except OSError as error:
                    self.logbox.log(f"書込失敗: {path}: {error}")
        self.logbox.log(f"検査完了: 参照 {checked} / 欠損 {missing} / 修正 {repaired}")
