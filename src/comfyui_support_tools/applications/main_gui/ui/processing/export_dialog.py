"""Explicit output choices for caption/TXT/metadata migration."""
import tkinter as tk
from tkinter import filedialog, ttk

from comfyui_support_tools.shared.contracts.inspector_contracts import ExportSettings


# {
# 責務: [ 分析結果の書出し形式（caption・metadata・Batch TXT）と上書きを選ぶダイアログです ]
# フィールド: [ on_export: 書出し実行の関数, log: ログ出力の関数, caption: キャプションTXTを作るか, metadata: metadata JSONを作るか, batch_enabled: Batch TXTを作るか, batch_path: Batch TXTの保存先, include_style: キャプションにStyle tagsを含めるか, overwrite: 既存ファイルの上書きを許すか ]
# 処理: [ 1: 出力形式のチェックボックスを表示する, 2: Batch TXTの保存先を選ばせる, 3: 設定をExportSettingsにして書出し関数へ渡す, 4: 失敗はログへ出して画面を残す ]
# }
class ExportDialog(tk.Toplevel):
    # {
    # 責務: [ 親ウィンドウと書出し・ログの関数を受け取り、ダイアログを組み立てる ]
    # 処理: [ 1: タイトルと大きさを設定する, 2: 各チェック項目と保存先欄を作る, 3: 説明と「書き出す」「閉じる」ボタンを配置する ]
    # 引数: [ parent: 親ウィンドウ, on_export: 書出し実行の関数, log: ログ出力の関数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, parent, on_export, log):
        super().__init__(parent)
        self.on_export = on_export
        self.log = log
        self.title("Analysis結果を書き出す")
        self.transient(parent.winfo_toplevel())
        self.geometry("620x330")
        self.minsize(520, 330)
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        self.caption = tk.BooleanVar(self, value=True)
        self.metadata = tk.BooleanVar(self, value=True)
        self.batch_enabled = tk.BooleanVar(self, value=False)
        self.batch_path = tk.StringVar(self)
        self.include_style = tk.BooleanVar(self, value=False)
        self.overwrite = tk.BooleanVar(self, value=False)
        ttk.Checkbutton(
            body,
            text="画像と同じ場所へ caption sidecar (.txt)",
            variable=self.caption,
        ).pack(anchor="w", pady=3)
        ttk.Checkbutton(
            body,
            text="画像と同じ場所へ構造化 metadata (.画像拡張子.kadoka.json)",
            variable=self.metadata,
        ).pack(anchor="w", pady=3)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Checkbutton(row, text="Batch TXT", variable=self.batch_enabled).pack(side="left")
        ttk.Entry(row, textvariable=self.batch_path).pack(side="left", fill="x", expand=True, padx=5)
        ttk.Button(row, text="選択", command=self._choose_batch).pack(side="left")
        ttk.Checkbutton(
            body,
            text="caption生成時にStyle tagsも連結する",
            variable=self.include_style,
        ).pack(anchor="w", pady=3)
        ttk.Checkbutton(
            body,
            text="既存sidecar/metadata/batch TXTの上書きを許可",
            variable=self.overwrite,
        ).pack(anchor="w", pady=3)
        ttk.Label(
            body,
            text=(
                "captionはimage-to-text captionがあれば優先し、なければcontent/character/copyright tagsから生成します。\n"
                "元画像は変更しません。既存ファイルは上書きONにしない限り失敗します。"
            ),
            wraplength=570,
        ).pack(anchor="w", pady=8)
        buttons = ttk.Frame(body)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="書き出す", command=self._submit).pack(side="left")
        ttk.Button(buttons, text="閉じる", command=self.destroy).pack(side="right")

    # {
    # 責務: [ Batch TXTの保存先をダイアログで選び、有効にする ]
    # 処理: [ 1: 保存ダイアログを開く, 2: 選ばれたら有効にして保存先を入れる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _choose_batch(self):
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Batch TXT出力",
            defaultextension=".txt",
            filetypes=[("Text", "*.txt")],
        )
        if path:
            self.batch_enabled.set(True)
            self.batch_path.set(path)

    # {
    # 責務: [ 現在の設定をExportSettingsにして書出しを依頼する ]
    # 処理: [ 1: チェック項目と保存先からExportSettingsを作る, 2: on_exportへ渡す, 3: 成功ならダイアログを閉じる, 4: 失敗は例外メッセージをログへ出す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _submit(self):
        settings = ExportSettings(
            caption_sidecar=self.caption.get(),
            metadata_sidecar=self.metadata.get(),
            batch_txt_path=self.batch_path.get().strip() if self.batch_enabled.get() else "",
            include_style_in_caption=self.include_style.get(),
            overwrite=self.overwrite.get(),
        )
        try:
            if self.on_export(settings):
                self.destroy()
        except (ValueError, OSError) as exc:
            self.log(str(exc))
