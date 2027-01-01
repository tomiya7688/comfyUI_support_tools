from ..context import *

# {
#   責務: [ラベル・入力欄・参照ボタンを1行にまとめた部品]
#   フィールド: [var: 入力値のStringVar, mode: 参照種別（file・dir・save・file_or_dir）, filetypes: ファイル種別の絞り込み]
# }
class LabeledPathRow(ttk.Frame):
    # {
    #   責務: [行部品を組み立てる]
    #   処理: [1: 親frameを初期化する, 2: ラベルと入力欄を配置する, 3: modeに応じて参照ボタンを配置する（file_or_dirはファイルとフォルダの2つ）]
    #   引数: [master: 親widget, label: 表示名, var: 紐づく変数, mode: 参照種別, filetypes: ファイル種別（省略時は全ファイル）]
    #   戻り値: [None]
    # }
    def __init__(self, master, label: str, var: tk.StringVar, mode: str = "file", filetypes=None):
        super().__init__(master)
        self.var = var
        self.mode = mode
        self.filetypes = filetypes or [("All files", "*.*")]
        ttk.Label(self, text=label, width=22).pack(side="left", padx=(0, 6))
        ttk.Entry(self, textvariable=var).pack(side="left", fill="x", expand=True)
        if self.mode == "file_or_dir":
            ttk.Button(self, text="ファイル", command=self.browse_file).pack(side="left", padx=(6, 0))
            ttk.Button(self, text="フォルダ", command=self.browse_directory).pack(side="left", padx=(4, 0))
        else:
            ttk.Button(self, text="参照", command=self.browse).pack(side="left", padx=(6, 0))

    # {
    #   責務: [modeに応じたダイアログでpathを選び、変数へ入れる]
    #   処理: [1: 現在値の親フォルダを初期位置にする, 2: modeによりdir・save・fileのダイアログを切り替える, 3: 選択されたら変数へ設定する]
    #   引数: [self: 行部品]
    #   戻り値: [None]
    #   副作用: [変数を変更する]
    # }
    def browse(self) -> None:
        initial = self.var.get().strip()
        initialdir = os.path.dirname(initial) if initial else os.getcwd()
        if self.mode == "dir":
            path = filedialog.askdirectory(initialdir=initialdir or os.getcwd())
        elif self.mode == "save":
            path = filedialog.asksaveasfilename(
                initialdir=initialdir or os.getcwd(),
                defaultextension=".txt",
                filetypes=self.filetypes,
            )
        else:
            path = filedialog.askopenfilename(
                initialdir=initialdir or os.getcwd(),
                filetypes=self.filetypes,
            )
        if path:
            self.var.set(path)

    # {
    #   責務: [ファイルを開くダイアログで選び、変数へ入れる]
    #   処理: [1: 初期位置を決める, 2: ファイルのダイアログを開く, 3: 選択されたら変数へ設定する]
    #   引数: [self: 行部品]
    #   戻り値: [None]
    #   副作用: [変数を変更する]
    # }
    def browse_file(self) -> None:
        initial = self.var.get().strip()
        path = filedialog.askopenfilename(initialdir=os.path.dirname(initial) if initial else os.getcwd(), filetypes=self.filetypes)
        if path:
            self.var.set(path)

    # {
    #   責務: [フォルダ選択ダイアログで選び、変数へ入れる]
    #   処理: [1: 現在値がフォルダならそれを、無ければ親フォルダを初期位置にする, 2: フォルダのダイアログを開く, 3: 選択されたら変数へ設定する]
    #   引数: [self: 行部品]
    #   戻り値: [None]
    #   副作用: [変数を変更する]
    # }
    def browse_directory(self) -> None:
        initial = self.var.get().strip()
        path = filedialog.askdirectory(initialdir=initial if os.path.isdir(initial) else (os.path.dirname(initial) if initial else os.getcwd()))
        if path:
            self.var.set(path)
