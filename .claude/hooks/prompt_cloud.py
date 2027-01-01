"""クラウド用UserPromptSubmitフック: 単独の「次」を共通の読み替え指示に展開する（個人情報・E:依存なし）。"""

import json
import sys

NEXT_WORDS = {"次", "つぎ", "次へ", "next", "n"}
NEXT_TEXT = (
    "[自動読み替え] ユーザーの「次」は次の作業ループを意味する。"
    "(1) PRの処理: 開いているPRを確認し、CI成功はpr_safety・AIレビュー確認後にマージ、失敗は原因を直してpushする。"
    "(2) PRの作成: 完了した単位はコミット・push・PR作成まで行う。"
    "(3) 設計を深める: 候補を比べ、最も良い案を1つ採用する。"
    "(4) 実装: 依存元になっているものを優先する。"
    "(5) 評価・分析: 結果を分析し、設計書を更新し、必要ならIssueを立てる。"
    "(6) Issueの確認: 本文の完了条件を1つずつ確認する。"
    "(7) 学習テスト: GPUで学習を回し、並列作業とCPUを取り合わないようCPU側のワーカー数だけ1に指定する。"
    "これらの作業が無くなるまで、上記から必ず8〜12件を選んで1つのメッセージで並列に起動し、完了ごとに補充して8〜12件を常に保つ。3件などの少数で止めない。学習テストも、この並列作業の1件として組み込む。"
    "実装は implementer（haiku）のみ、sonnet は3%以下。同じ共有ファイルを触る作業だけ直列にする。"
    "破壊的操作・課金・秘密・必須CIの迂回は確認する。"
)


# {
# 責務: [ main: 「次」だけの入力に読み替え指示を添える ]
# 処理: [ 1: 入力JSONを読む, 2: promptが「次」類なら追加文脈をJSONで出力する ]
# 引数: [ ]
# 戻り値: [ ]
# }
def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return
    if str(data.get("prompt", "")).strip().lower() in NEXT_WORDS:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": NEXT_TEXT,
            }
        }
        print(json.dumps(out, ensure_ascii=False))


main()
