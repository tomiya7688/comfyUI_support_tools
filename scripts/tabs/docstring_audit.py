from __future__ import annotations
import threading
from pathlib import Path
from ..context import *
from ..backend.docstring_auditor import DocstringAuditor
from ..services import LogBox, LabeledPathRow
from ..widgets.preset_store import PresetStore
from comfyui_support_tools.shared.contracts.docstring_audit_settings import DocstringAuditSettings

class DocstringAuditTab(ttk.Frame):
    def __init__(self,master):
        super().__init__(master,padding=10); self.target=tk.StringVar(); self.output=tk.StringVar(value=str(USER_DATA_DIR/"output"/"docstring_audit.md")); self.recursive=tk.BooleanVar(value=True); self.preset_name=tk.StringVar(); self.preset_store=PresetStore("docstring_audit"); self._build()
    def _build(self):
        row=ttk.Frame(self); row.pack(fill="x",pady=3); ttk.Label(row,text="Pythonファイル / フォルダ",width=22).pack(side="left"); ttk.Entry(row,textvariable=self.target).pack(side="left",fill="x",expand=True); ttk.Button(row,text="ファイル",command=lambda:self._choose(False)).pack(side="left",padx=3); ttk.Button(row,text="フォルダ",command=lambda:self._choose(True)).pack(side="left")
        LabeledPathRow(self,"レポートMarkdown",self.output,mode="save",filetypes=[("Markdown","*.md")]).pack(fill="x",pady=3); ttk.Checkbutton(self,text="サブフォルダも検査",variable=self.recursive).pack(anchor="w")
        buttons=ttk.Frame(self); buttons.pack(fill="x",pady=6); ttk.Button(buttons,text="検査開始",command=self.start).pack(side="left"); self.logbox=LogBox(self); self.logbox.pack(fill="both",expand=True)
    def _choose(self,folder):
        path=filedialog.askdirectory() if folder else filedialog.askopenfilename(filetypes=[("Python","*.py")])
        if path:self.target.set(path)
    # {
    #   責務: [settings: 画面のTk変数をDocstringAuditSettingsへ変換する]
    #   処理: [現在のTk変数の値を読み、処理用の設定値を作る]
    #   引数: [self: タブ]
    #   戻り値: [DocstringAuditSettings: 処理へ渡す設定値]
    # }
    def settings(self): return DocstringAuditSettings(target=self.target.get(),output=self.output.get(),recursive=self.recursive.get())
    def start(self): threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        try:
            s=self.settings(); target,output=Path(s.target.strip()),Path(s.output.strip())
            if not(target.is_file() or target.is_dir()): raise ValueError(f"対象がありません: {target}")
            auditor=DocstringAuditor(); results=auditor.audit(target,s.recursive); count=auditor.write_report(results,output); self.logbox.log(f"検査完了: {len(results)}ファイル / 不足 {count}件 / {output}")
        except Exception as error:self.logbox.log(f"検査エラー: {error}")
