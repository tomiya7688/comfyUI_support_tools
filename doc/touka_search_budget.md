# 東華の探索予算と評価履歴（段階1・純粋ロジック）

[English](en/touka_search_budget.md)

## 要約

Issue #16 の段階1として、東華の探索実行の評価履歴を保存・集計し、Fast・Balanced・Quality・Auto の探索予算を決める純粋ロジックを実装します。GPU・実推論・実モデル・UI は呼びません。候補の採点は既存の評価（`touka_candidate_ranker.py` など、#444 の evaluator 系）が担当し、本機能は採点結果を受け取って履歴化・集計・予算決定だけを行います。実装は `scripts/backend/touka_evaluation_history.py`（履歴）と `scripts/backend/touka_search_budget.py`（予算）です。

## 段階1の範囲

| 範囲 | 内容 |
| --- | --- |
| 対象（実装済み） | 評価履歴の記録型、重複しない追記、JSON辞書との相互変換、generator・parameter・難易度別の集計、同一入力での探索設定比較、反復ごとの平均改善量、精度レベルの予算表、Auto の解決、early stop 判定、秒あたり改善量の判定 |
| 範囲外（後続） | GPU・実推論・実モデルでの実測、UI、履歴ファイルの永続化（JSONL 読み書き）、#81 orchestrator への接続、動画の時間窓の実処理、VRAM の実測取得、Top-N 指標の算出（既存の評価を使う） |

## 既存評価との分担

| 項目 | 担当 |
| --- | --- |
| 候補の採点、Top-1 / Top-K 包含率、順位の一致（`touka_candidate_ranker.py`） | 既存。本機能では算出しない |
| 履歴の JSONL 要約（`touka_evaluation_report.py`） | 既存。profile と preset 別の平均。本機能は generator・parameter・難易度別の集計を新設する |
| 評価履歴の記録型・追記・集計・探索予算 | 本機能（段階1） |

Top-N 指標（`top1_quality` `top3_good_rate` `top5_good_rate` `best_of_n_quality`）は、呼び出し側が既存の評価で求めた値を記録に渡します。本機能は再計算しません。

## 評価履歴: EvaluationRecord

| フィールド | 型 | 意味 |
| --- | --- | --- |
| `record_id` | str | 履歴内で一意な識別子（重複は追記時に拒否） |
| `input_key` | str | 同一入力を識別するキー（探索設定比較の単位） |
| `input_difficulty` | float | 推定入力難易度。0.0〜1.0 |
| `generator` / `backend` | str | 使用した generator と backend。空は不可 |
| `parameters` | dict | 探索パラメータ。内部では名前順の組に正規化し、変更不可。値は数・文字列・bool・None・それらの tuple に限り、list・dict など変更可能な値は拒否 |
| `candidate_count` / `iterations` | int | 候補数と refinement の反復回数。0 以上 |
| `top1_quality` / `best_of_n_quality` | float | Top-1 品質と N 候補の最良品質。有限の数 |
| `top3_good_rate` / `top5_good_rate` | float | 良好な結果を含んだ割合。0.0〜1.0 |
| `failed` | bool | 実行が失敗したか。失敗は平均から除く |
| `runtime_seconds` / `vram_mb` | float | 実行時間と最大 VRAM。0 以上 |
| `iteration_gains` | tuple[float] | 反復ごとの品質改善量（反復順） |

範囲外の値・空の識別子・有限でない数（`iteration_gains` の NaN・無限大を含む）・変更可能なパラメータ値は `ValueError` になります。

## 追記と集計

- `EvaluationHistory.append(record)` は元の履歴を変えず、末尾に加えた新しい履歴を返します。同じ `record_id` は拒否します。
- `to_dicts()` / `from_dicts()` で JSON 化できる辞書へ変換します。版の印 `touka-evaluation-history-v1` が一致しない辞書は拒否します。
- `summarize(history, key_fn, input_key=None)` は記録をキーごとに分け、件数・失敗率・成功記録の平均（Top-1・Top-3・Top-5・Best-of-N・実行時間）を返します。`input_key` を指定すると同一入力の探索設定だけを比較できます。
- `mean_iteration_gains(history)` は反復番号ごとの平均改善量を返します。
- `difficulty_band(record)` は入力難易度を easy / medium / hard の区分にします（境界は 1/3 と 2/3）。

## 探索予算

| 精度レベル | generator | 候補数 | 反復 | top_k | early stop の改善下限 | 融合 | 追加backend | 動画の時間窓 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fast | 2 | 4 | 1 | 1 | 0.05 | なし | なし | 1.0 |
| balanced | 3 | 8 | 2 | 3 | 0.02 | あり | なし | 1.0 |
| quality | 3 | 16 | 4 | 5 | 0.01 | あり | あり | 1.5 |

これは段階1の初期値で、実測の履歴で後から調整します。

- `budget_for_level(level)` は固定の3段階だけを受け付けます（`auto` は `ValueError`）。
- `resolve_auto_level(confidence, difficulty, historical_gain_per_second=None)` は、confidence ≥ 0.8 かつ難易度 ≤ 1/3 なら fast、confidence ≥ 0.5 かつ難易度 ≤ 2/3 なら balanced、それ以外は quality を選びます。過去履歴の秒あたり改善量が下限（0.001）未満なら1段階軽くします。
- `decide_search_budget(request_level, ...)` は fast / balanced / quality / auto の指定から予算を返します。
- `should_stop_early(iteration_gains, min_gain, patience=1)` は直近 patience 回の改善量がすべて下限未満のとき True を返します。
- `quality_gain_per_second(...)` は追加の計算時間に対する品質改善を秒あたりで求め、`is_worth_more_compute(...)` で見合うかを判定します。追加時間が正でない時は `ValueError` です。

## テスト

- `tests/test_touka_evaluation_history.py`（追記、検証、辞書往復、集計、同一入力比較、反復改善量）
- `tests/test_touka_search_budget.py`（段階の増加、Auto の解決と降格、early stop、秒あたり改善量）

実行: `PYTHONPATH=src python -m unittest tests.test_touka_evaluation_history tests.test_touka_search_budget -q`

## 判断の理由

- 段階1は外部依存を持たず、Auto の入力を confidence・難易度・過去改善量の3つに限った。履歴の永続化と #81 orchestrator への接続は、評価 score の校正（#444）が揃ってから段階2で扱う。
- 履歴の Top-N 指標は再計算せず、既存の評価の結果を受け取る。二重の評価を避けるため。
