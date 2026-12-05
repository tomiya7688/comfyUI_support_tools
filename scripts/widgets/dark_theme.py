from __future__ import annotations

from tkinter import font as tkfont
from tkinter import ttk

# {
#   責務: [_pick_family: 利用可能な最初の日本語対応フォントを選ぶ]
#   処理: [1: 候補の順に導入済みフォント名を調べる, 2: 最初に見つかった名前を返す, 3: 無ければ既定のフォントを返す]
#   引数: [candidates: 優先順のフォント名, fallback: 見つからない時の名前]
#   戻り値: [str: 使うフォント名]
# }
def _pick_family(candidates: tuple[str, ...], fallback: str) -> str:
    installed = set(tkfont.families())
    for name in candidates:
        if name in installed:
            return name
    return fallback


PRIMARY_ACTION_WORDS = ("起動", "開始", "実行", "変換", "生成", "作成", "出力", "タグ化")


# {
#   責務: [mark_primary_actions: 画面内の主要な操作ボタンへ強調用のスタイルを付ける]
#   処理: [1: 子widgetを再帰的にたどる, 2: ttkのボタンで文字が主要な操作語を含むものへAccent.TButtonを付ける]
#   引数: [widget: 調べる親widget]
#   戻り値: []
# }
def mark_primary_actions(widget) -> None:
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button):
            label = str(child.cget("text"))
            if any(word in label for word in PRIMARY_ACTION_WORDS):
                child.configure(style="Accent.TButton")
        mark_primary_actions(child)


# {
#   責務: [DarkTheme: 作業用の暗いテーマを全タブと共通部品へ適用する]
#   フィールド: [色・フォント・余白の値を保持する（クラス属性）]
#   副作用: [rootの背景色、既定フォント、ttkのスタイル、Tkのoption_addを変更する]
#   エラー: [フォントが無い環境では既定のフォントへ切り替え、例外は出さない]
#   補足: [色の値は1か所にまとめ、画面ごとの直書きを避ける]
# }
class DarkTheme:
    """作業用の暗いテーマを適用する。

    責務: 色・文字・余白を1か所にまとめ、全タブと共通部品へ同じ見た目を与える。
    方針: 温かみのある墨色の面に、琥珀色の信号色を「今いる場所」「操作の焦点」だけに使う。
    処理: applyでTkの既定色・フォント・ttkのスタイルを設定する。
    副作用: rootの背景色、既定フォント、ttkのスタイル、Tkのoption_addを変更する。
    エラー: フォントが無い環境では既定のフォントを使い、例外は出さない。
    補足: 色は属性として公開し、タブ切替など他の部品から同じ値を参照できるようにする。
    """

    BACKGROUND = "#1c1b19"
    PANEL = "#242320"
    INPUT = "#2c2a26"
    HOVER = "#33302b"
    BORDER = "#3a3731"
    TEXT = "#ece7dd"
    MUTED = "#9d968a"
    ACCENT = "#e3a545"
    ACCENT_TEXT = "#1c1b19"
    OK = "#9cc48a"
    ERROR = "#e8856f"

    UI_FAMILY_CANDIDATES = ("Yu Gothic UI", "Meiryo UI", "Noto Sans CJK JP", "Segoe UI")
    MONO_FAMILY_CANDIDATES = ("Consolas", "Noto Sans Mono CJK JP", "DejaVu Sans Mono")

    # {
    #   責務: [apply: 作業用テーマをTk rootとttkのスタイルへ適用する]
    #   処理: [1: 既定色とフォントを設定する, 2: ttkの部品ごとに色・枠・状態の見た目を設定する]
    #   引数: [root: 適用先のTkまたはToplevel]
    #   戻り値: []
    # }
    def apply(self, root) -> None:
        ui = _pick_family(self.UI_FAMILY_CANDIDATES, "TkDefaultFont")
        mono = _pick_family(self.MONO_FAMILY_CANDIDATES, "TkFixedFont")
        root.configure(bg=self.BACKGROUND)
        for name, size, weight in (("TkDefaultFont", 10, "normal"), ("TkTextFont", 10, "normal"), ("TkHeadingFont", 10, "bold")):
            tkfont.nametofont(name).configure(family=ui, size=size, weight=weight)
        tkfont.nametofont("TkFixedFont").configure(family=mono, size=9)
        root.option_add("*Text.Background", self.INPUT)
        root.option_add("*Text.Foreground", self.TEXT)
        root.option_add("*Text.InsertBackground", self.ACCENT)
        root.option_add("*Text.SelectBackground", self.ACCENT)
        root.option_add("*Text.SelectForeground", self.ACCENT_TEXT)
        root.option_add("*Text.Font", (mono, 9))
        root.option_add("*Text.Relief", "flat")
        root.option_add("*Text.highlightThickness", 1)
        root.option_add("*Text.highlightBackground", self.BORDER)
        root.option_add("*Text.highlightColor", self.ACCENT)
        root.option_add("*Canvas.Background", self.BACKGROUND)
        root.option_add("*Canvas.HighlightBackground", self.BACKGROUND)
        root.option_add("*Listbox.Background", self.INPUT)
        root.option_add("*Listbox.Foreground", self.TEXT)
        root.option_add("*Listbox.SelectBackground", self.ACCENT)
        root.option_add("*Listbox.SelectForeground", self.ACCENT_TEXT)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=self.BACKGROUND, foreground=self.TEXT, fieldbackground=self.INPUT,
                        bordercolor=self.BORDER, lightcolor=self.BORDER, darkcolor=self.BORDER, font=(ui, 10))
        style.configure("TFrame", background=self.BACKGROUND)
        style.configure("TLabel", background=self.BACKGROUND, foreground=self.TEXT)
        style.configure("Hint.TLabel", background=self.BACKGROUND, foreground=self.MUTED, font=(ui, 9))
        style.configure("Status.TLabel", background=self.BACKGROUND, foreground=self.MUTED, font=(ui, 9))
        style.configure("TButton", background=self.PANEL, foreground=self.TEXT, bordercolor=self.BORDER,
                        focuscolor=self.ACCENT, padding=(12, 5), relief="flat")
        style.map("TButton", background=[("active", self.HOVER), ("pressed", self.INPUT), ("disabled", self.BACKGROUND)],
                  foreground=[("disabled", "#6f6a61")], bordercolor=[("focus", self.ACCENT), ("active", self.MUTED)])
        style.configure("Accent.TButton", background=self.ACCENT, foreground=self.ACCENT_TEXT, bordercolor=self.ACCENT)
        style.map("Accent.TButton", background=[("active", "#f0b655"), ("pressed", "#c98f30")],
                  foreground=[("disabled", "#6f6a61")])
        style.configure("TCheckbutton", background=self.BACKGROUND, foreground=self.TEXT, focuscolor=self.ACCENT)
        style.map("TCheckbutton", background=[("active", self.BACKGROUND)], foreground=[("active", self.TEXT)],
                  indicatorbackground=[("selected", self.ACCENT), ("!selected", self.INPUT)],
                  indicatorforeground=[("selected", self.ACCENT_TEXT)])
        style.configure("TRadiobutton", background=self.BACKGROUND, foreground=self.TEXT, focuscolor=self.ACCENT)
        style.map("TRadiobutton", background=[("active", self.BACKGROUND)],
                  indicatorbackground=[("selected", self.ACCENT), ("!selected", self.INPUT)])
        style.configure("TEntry", fieldbackground=self.INPUT, foreground=self.TEXT, insertcolor=self.ACCENT,
                        bordercolor=self.BORDER, padding=(6, 4))
        style.map("TEntry", bordercolor=[("focus", self.ACCENT)], lightcolor=[("focus", self.ACCENT)])
        style.configure("TCombobox", fieldbackground=self.INPUT, foreground=self.TEXT, background=self.PANEL,
                        arrowcolor=self.MUTED, bordercolor=self.BORDER, padding=(6, 4))
        style.map("TCombobox", fieldbackground=[("readonly", self.INPUT)], selectbackground=[("readonly", self.INPUT)],
                  selectforeground=[("readonly", self.TEXT)], bordercolor=[("focus", self.ACCENT)])
        style.configure("TLabelframe", background=self.BACKGROUND, foreground=self.TEXT, bordercolor=self.BORDER,
                        relief="solid", borderwidth=1)
        style.configure("TLabelframe.Label", background=self.BACKGROUND, foreground=self.ACCENT, font=(ui, 11, "bold"))
        style.configure("Treeview", background=self.INPUT, fieldbackground=self.INPUT, foreground=self.TEXT,
                        bordercolor=self.BORDER, rowheight=26)
        style.configure("Treeview.Heading", background=self.PANEL, foreground=self.MUTED, bordercolor=self.BORDER,
                        font=(ui, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", self.ACCENT)], foreground=[("selected", self.ACCENT_TEXT)])
        style.map("Treeview.Heading", background=[("active", self.HOVER)])
        style.configure("TScrollbar", background=self.PANEL, troughcolor=self.BACKGROUND, bordercolor=self.BACKGROUND,
                        arrowcolor=self.MUTED, gripcount=0)
        style.map("TScrollbar", background=[("active", self.BORDER)])
        style.configure("TProgressbar", background=self.ACCENT, troughcolor=self.INPUT, bordercolor=self.INPUT)
        style.configure("TSeparator", background=self.BORDER)
