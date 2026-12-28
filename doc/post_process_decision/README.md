# 後処理の次の一手判定（#247・純粋ロジック）

[English](../en/post_process_decision/README.md)

## 要約

判定結果（採用・局所repair・parameter調整・backend切替・再生成など）と探索予算、候補の履歴から「次の一手」（`PostProcessDecision`）を決める純粋ロジックの設計です。Evaluate → Decide → Repair/Retry/Fallback → Re-evaluate の Decide 段階を担います。実装は `src/comfyui_support_tools/shared/post_process_decision.py`（次の一手の判定）、`compute_budget.py`（探索予算）、`candidate_history.py`（候補の系譜）です。生成・評価・Backend 操作は行わず、次に行う行動の意図を payload として返します。実行は生成側（Commander / Processing）が担当します。採用可能な候補（keep / warn）があれば最高スコアを選び、無ければ行動を要求する判定の最高スコアを基に次の一手を決めます。予算超過・スコア停滞・同一失敗の反復のいずれかに当たれば停止します。

## 範囲

| 範囲 | 内容 |
| --- | --- |
| 実装済み（第2段階・純粋ロジック） | `decide_next_step`、`CandidateFinding`、`StopPolicy`、`PostProcessDecision`、`ComputeBudget`・`BudgetUsage`・`budget_for_mode`・`exhausted_limit`、`CandidateRecord`・`CandidateHistory`（追加・結果更新・系譜・JSON変換） |
| 未実装・未達 | 後述の「未達・判断待ち」を参照 |

## 既存部品との関係

| 項目 | 担当 |
| --- | --- |
| 候補の採点（score） | 既存の評価。本機能は score を受け取るだけで採点しない |
| 判定の定数（`ACCEPTABLE_DECISIONS` = keep / warn、`REGENERATE_DECISIONS` = reject / retry / reroll）と `CandidateVerdict` | `regen_decision.py` の既存定義を再利用する |
| 次の一手の決定・停止判定・予算判定 | 本機能（`post_process_decision.py`、`compute_budget.py`） |
| 候補の系譜・JSON 保存形式 | 本機能（`candidate_history.py`）。ファイルへの読み書きは Application 側の担当 |

## 次の一手の判定順序

`decide_next_step` は次の順で判定します。

1. 入力検証: `findings` が空、候補IDが重複、型が不正なら `ValueError` にする。
2. 採用: keep / warn の候補があれば最高スコアを選ぶ（同点は入力順が先）。`action = keep` を返す。
3. 主要候補: 行動を要求する判定（再生成・局所repair・parameter調整・backend切替・予算引き上げ・人の確認）のうち最高スコアを主要候補とする。無ければ停止（`none`）。
4. 人の確認: 主要候補が `manual_review` なら `manual_review` を返す。停滞・反復・予算の判定より前に行う。
5. 停滞判定: スコア停滞なら停止（`none`）。
6. 反復判定: 同一失敗の反復なら停止（`none`）。
7. 行動の決定（下表）。
8. 予算引き上げ（`escalate_budget`）は予算超過判定を通さず、次のモードの予算を `next_budget` として返す。
9. 予算超過判定: 生成を伴う行動が上限に達していれば停止（`none`）。
10. 停止しなければ、行動と補助情報（`target_region`・`parameter_delta`・`preferred_backend`）を返す。

主要候補の判定から行動を決める規則は次のとおりです。

| 主要候補の判定 | 行動 | 補助情報が無い場合 |
| --- | --- | --- |
| `local_repair` | `local_repair`（`target_region`） | `reroll` に切り替える |
| `parameter_adjust` | `parameter_adjust`（`parameter_delta`） | `reroll` に切り替える |
| `switch_backend` | `switch_backend`（`preferred_backend`） | `reroll` に切り替える |
| `escalate_budget` | `escalate_budget`（次モードの予算） | 最大モード（overnight）なら `none` |
| `reject` / `retry` / `reroll` | `reroll` | - |
| その他（行動を要求しない判定） | `none` | - |

## 停止条件

既定の `StopPolicy` は、`min_improvement` = 0.01、`stall_window` = 3、`repeat_window` = 3 です。

| 条件 | 判定方法 | 結果 |
| --- | --- | --- |
| スコア停滞 | 試行ごとのベストスコアで、直近 `stall_window` 件の最大値と、その直前の基準との差が `min_improvement` 未満。履歴が `stall_window + 1` 件未満なら判定しない | `none` |
| 同一失敗の反復 | 直近 `repeat_window` 件の失敗理由がすべて同じ。履歴が `repeat_window` 件未満なら判定しない | `none` |
| 予算超過 | 経過時間・費用が上限に達した。または生成を伴う行動で、候補数・行動別の上限（再生成・repair・backend切替）に達した | `none`（理由に達した項目名を入れる） |
| 行動要求なし | 行動を要求する判定が無い | `none` |
| 最大モードの引き上げ要求 | overnight の次は無い | `none` |

## 探索予算

### モード別の既定値

| モード | 候補数 | 再生成 | repair | backend切替 |
| --- | --- | --- | --- | --- |
| fast | 1 | 0 | 0 | 0 |
| standard | 4 | 1 | 1 | 0 |
| quality | 8 | 2 | 3 | 1 |
| overnight | 32 | 8 | 12 | 3 |

- 経過時間（`max_wall_time_seconds`）と費用（`max_cost`）の既定は無制限（`None`）。
- 予算引き上げの順序は fast → standard → quality → overnight。
- 行動と上限の対応: `reroll` と `parameter_adjust` は再生成の上限、`local_repair` は repair の上限、`switch_backend` は backend切替の上限を使う。生成を伴う行動は、すべて候補数の上限も確認する。
- fast は再生成の上限が 0 のため、主要候補が再生成を要求すると停止する。
- 上表の数値は可逆な既定値であり、実環境での計測に基づかない。実環境確認の後に見直す。

### 使用量

`BudgetUsage` は、候補数・再生成・repair・backend切替の使用回数、経過時間（秒）、費用を持ちます。すべて 0 以上で検証します。

## 候補の系譜と JSON 保存

| 項目 | 内容 |
| --- | --- |
| `CandidateRecord` | 候補ID、親ID（根はNone）、backend、seed、params（写し）、score（未評価はNone）、action、outcome（pending / selected / rejected）、reason |
| `CandidateHistory` | 候補記録を登録順に保持する。追加は新しい履歴を返し、既存の記録を書き換えない |
| 登録の規則 | 候補IDは重複不可。親は既に登録済みのものに限る |
| 結果の更新 | `mark` で結果と理由だけを差し替えた新しい履歴を返す |
| 系譜 | `lineage` は親を辿って根から対象までの候補IDの列を返す |
| 保存形式 | `to_dict` は `{"records": [...]}` の JSON 変換可能な dict を返す。`from_dict` は通常の登録と同じ検証を通して復元する |

## 検証

既存のテストは次の3ファイルです。`tests/test_post_process_decision.py`、`tests/test_compute_budget.py`、`tests/test_candidate_history.py`。本設計書の作成では、テストの実行や実環境での確認は行っていません。

## 未達・判断待ち

1. Application 側の局所 repair 統合: 未達。`local_repair` の payload を実行する Commander / Processing 側の接続は未実装。
2. 既存 failure filter の移行先: 判断待ち。既存の失敗フィルタを本判定へ移すか、既存の場所に残すかは未決定。
3. Top-K: 未実装。候補の Top-K 選択は本段階の対象外。
4. 実環境確認: 未実施。ComfyUI・A1111 などの実環境での動作確認は実環境待ち。予算の既定値と停滞の閾値は、実環境の計測後に見直す。

## 判断の理由

- 判定・予算・系譜を純粋関数と不変な値オブジェクトに分けたのは、生成・評価との結合を避け、実環境なしでテストできるようにするためです。
- 予算の既定値と停止の閾値は可逆な選択として既定値を置きました。
