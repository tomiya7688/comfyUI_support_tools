from __future__ import annotations

import threading

from ..context import *
from ..backend.touka_evaluation_report import ToukaEvaluationReport
from ..services import LogBox, LabeledPathRow


# {
# 責務: [ ToukaEvaluationReportTab: 評価履歴の集計結果を表示するタブを管理する ]
# フィールド: [ history_dir: 評価履歴フォルダ, output: Markdown出力先, table: 集計結果の表, logbox: 結果表示欄 ]
# 処理: [ 1: 画面部品を配置する, 2: 評価履歴を集計して表示する, 3: Markdownへ書き出す ]
# }
class ToukaEvaluationReportTab(ttk.Frame):
    """Display and export grouped Touka evaluation history."""

    # {
    # 責務: [ __init__: タブを生成し入力値と画面部品を用意する ]
    # 処理: [ 1: 親Frameを初期化する, 2: 入力値の変数を作る, 3: UIを構築する ]
    # 引数: [ master: 親widget ]
    # 戻り値: [  ]
    # }
    def __init__(self, master):
        super().__init__(master, padding=10); self.history_dir = tk.StringVar(); self.output = tk.StringVar(); self._build()

    # {
    # 責務: [ _build: タブの画面部品を配置する ]
    # 処理: [ 1: フォルダと出力先の欄を置く, 2: 集計ボタンを置く, 3: 結果の表とログ欄を置く ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def _build(self):
        LabeledPathRow(self, "評価履歴フォルダ", self.history_dir, mode="dir").pack(fill="x", pady=3)
        LabeledPathRow(self, "Markdown出力", self.output, mode="save", filetypes=[("Markdown", "*.md"), ("All files", "*.*")]).pack(fill="x", pady=3)
        ttk.Button(self, text="評価を集計", command=self.start).pack(anchor="w", pady=6)
        self.table = ttk.Treeview(self, columns=("profile", "preset", "runs", "change", "edge", "score", "best"), show="headings", height=10)
        for key, title in (("profile", "profile"), ("preset", "強調対象"), ("runs", "実行数"), ("change", "平均変化"), ("edge", "平均輪郭変化"), ("score", "平均score"), ("best", "最良score")): self.table.heading(key, text=title); self.table.column(key, width=110, anchor="w")
        self.table.pack(fill="x", pady=5); self.logbox = LogBox(self); self.logbox.pack(fill="both", expand=True)

    # {
    # 責務: [ start: 集計処理を別スレッドで開始する ]
    # 処理: [ 1: 処理をdaemonスレッドへ渡す, 2: スレッドを開始する ]
    # 引数: [  ]
    # 戻り値: [  ]
    # }
    def start(self): threading.Thread(target=self.run, daemon=True).start()

    # {
    # 責務: [ run: 評価履歴を読み込んで集計し、表とMarkdownへ出す ]
    # 処理: [ 1: 評価履歴を読み込む, 2: 表の既存行を消す, 3: 集計結果を表へ入れる, 4: 指定があればMarkdownへ書き出す, 5: 結果をログへ出す ]
    # 引数: [  ]
    # 戻り値: [  ]
    # 副作用: [ 指定時はMarkdown出力ファイルを作成する ]
    # }
    def run(self):
        try:
            evaluator = ToukaEvaluationReport(); records, errors = evaluator.read(self.history_dir.get().strip()); rows = evaluator.summarize(records)
            for item in self.table.get_children(): self.table.delete(item)
            for row in rows: self.table.insert("", "end", values=(row["profile"], row["object_preset"], row["runs"], f"{row['mean_change']:.3f}", f"{row['mean_edge_change']:.3f}", f"{row['mean_score']:.3f}", f"{row['best_score']:.3f}"))
            output = self.output.get().strip()
            if output: evaluator.write_markdown(output, rows)
            self.logbox.log(f"評価 {len(records)}件を{len(rows)}グループへ集計しました" + (f"（不正行 {errors}件）" if errors else ""))
        except Exception as error: self.logbox.log(f"評価集計エラー: {error}")
