from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


# {
# 責務: [ ToukaEvaluationReport: Touka評価履歴をプロファイルと対象別に集計し、Markdownへ書き出す ]
# フィールド: []
# 処理: [ 1: JSONL履歴を読み込む, 2: プロファイルと対象ごとに集計する, 3: Markdownの表を作って書き出す ]
# }
class ToukaEvaluationReport:
    """Summarize Touka JSONL evaluation history by profile and preset."""

    # {
    # 責務: [ read: 評価履歴のJSONLを読み込み、有効な記録と壊れた行数を返す ]
    # 処理: [ 1: 履歴ファイルの存在を確認する, 2: 1行ずつJSONとして読む, 3: 辞書の記録だけを集める, 4: 解析失敗行を数える, 5: 記録と失敗数を返す ]
    # 引数: [ history_dir: 履歴フォルダ ]
    # 戻り値: [ records: 有効な記録の一覧, errors: 解析できなかった行数 ]
    # エラー: [ FileNotFoundError: 履歴ファイルが無い場合 ]
    # }
    def read(self, history_dir: str) -> tuple[list[dict], int]:
        path = Path(history_dir) / "touka_evaluation.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"評価履歴が見つかりません: {path}")
        records = []; errors = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                value = json.loads(line)
                if isinstance(value, dict): records.append(value)
            except json.JSONDecodeError: errors += 1
        return records, errors

    # {
    # 責務: [ summarize: 記録をプロファイルと対象ごとに集計する ]
    # 処理: [ 1: プロファイルと対象で記録をまとめる, 2: 各グループの実行数を数える, 3: 指標の平均と最良スコアを求める, 4: 行の一覧を返す ]
    # 引数: [ records: 評価記録の一覧 ]
    # 戻り値: [ rows: グループごとの集計行の一覧 ]
    # }
    def summarize(self, records: list[dict]) -> list[dict]:
        groups = defaultdict(list)
        for record in records: groups[(str(record.get("profile", "")), str(record.get("object_preset", "")))].append(record)
        rows = []
        for (profile, preset), values in sorted(groups.items()):
            # {
            # 責務: [ average: 指定キーの数値の平均を求める ]
            # 処理: [ 1: グループ内の記録から数値を集める, 2: 数値が無ければ0とする, 3: 平均を返す ]
            # 引数: [ key: 集計する項目名 ]
            # 戻り値: [ mean: 平均値 ]
            # }
            def average(key):
                numbers = [float(item[key]) for item in values if isinstance(item.get(key), (int, float))]
                return sum(numbers) / len(numbers) if numbers else 0.0
            rows.append({"profile": profile, "object_preset": preset, "runs": len(values), "mean_change": average("mean_absolute_change"), "mean_edge_change": average("edge_change"), "mean_score": average("mean_score"), "best_score": max((float(item.get("best_score", 0.0)) for item in values), default=0.0)})
        return rows

    # {
    # 責務: [ write_markdown: 集計行をMarkdownの表として書き出す ]
    # 処理: [ 1: 出力先フォルダを作る, 2: 見出しと表の行を作る, 3: 集計行を表へ加える, 4: ファイルへ書き込む ]
    # 引数: [ output: 出力するMarkdownのパス, rows: 集計行の一覧 ]
    # 戻り値: [ path: 書き出したファイルのパス ]
    # 副作用: [ ファイル: Markdownを作成または上書きする ]
    # }
    def write_markdown(self, output: str, rows: list[dict]) -> Path:
        path = Path(output); path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Touka評価サマリー", "", "| profile | 強調対象 | 実行数 | 平均変化 | 平均輪郭変化 | 平均score | 最良score |", "|---|---|---:|---:|---:|---:|---:|"]
        lines.extend(f"| {row['profile']} | {row['object_preset']} | {row['runs']} | {row['mean_change']:.3f} | {row['mean_edge_change']:.3f} | {row['mean_score']:.3f} | {row['best_score']:.3f} |" for row in rows)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8"); return path
