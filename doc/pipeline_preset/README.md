# Post Process Pipeline の処理登録簿・プリセット・段階実行（純粋ロジック）

[English](../en/pipeline_preset/README.md)

## 要約

Post Process Pipeline（Issue #245）の第2段階として、standard 処理と user-defined 処理を同じ登録簿で混在させ、段階列を JSON プリセットとして保存・復元し、生成ごと・機能ごと・既定の順にプリセットを選び、条件付きで段階を実行する純粋ロジックを定義します。実装は `src/comfyui_support_tools/shared/post_process_pipeline_preset.py`（登録簿・プリセット・選択）と `src/comfyui_support_tools/shared/post_process_pipeline_run.py`（条件評価・段階実行）で、段階列の検証は既存の `post_process_pipeline_model.py` が担当します。ファイルI/O・GUI・外部実行は含めません。実際の処理は呼び出し元が渡す executor が行い、本機能はその結果を受けて停止理由と段階ごとの報告を返します。

## 範囲

| 範囲 | 状態 | 内容 |
| --- | --- | --- |
| 処理の混在 | 実装済み | `ProcessorEntry` と `build_registry` による standard / user 処理の登録簿 |
| 段階列の検証 | 実装済み（既存モデル） | `validate_pipeline` による重複・未知段階・未知参照・循環の拒否 |
| プリセットの JSON 保存・復元 | 実装済み | `preset_to_json` と `preset_from_json`（形式バージョン 1） |
| プリセットの選択 | 実装済み | `resolve_preset`（生成 > 機能 > 既定） |
| 条件式と段階実行 | 実装済み | `parse_condition`・`evaluate_condition`・`run_pipeline` と停止報告 |
| プリセットの保存先 | 未達（判断待ち） | ファイルの場所と保存単位は未決定。本機能はファイルI/Oを持たない |
| GUI での選択と結果表示 | 未達（実環境待ち） | ComfyUI・A1111 などの実環境で動作を確認してから設計する |
| #243 との統合 | 未達（後日） | #243 の成果物と接続する作業は後日に行う |

## 処理の混在

standard 処理と user-defined 処理は、出自（`origin`）だけが異なる同じ `ProcessorEntry` として登録簿に入ります。

| 要素 | 責務 |
| --- | --- |
| `ProcessorEntry(name, origin)` | 処理名と出自（`standard` または `user`）を不変の値として表す。空の名前と未対応の出自は拒否する |
| `build_registry(entries)` | 処理名から `ProcessorEntry` への辞書を作る。同じ処理名が standard と user の間で併存する場合も、同名の重複として拒否する |

同名の処理が2つあると、どちらを実行するか決められないため、出自に関係なく拒否します。出自は保存せず、読込時の登録簿から決めます。

## プリセットの JSON 保存・復元

`Preset(name, stages)` は検証済みの段階列に名前を付けた保存単位です。段階列は `make_preset(name, stages, registry)` で `validate_pipeline` を通してから作ります。

保存形式は次のとおりです。

| キー | 内容 |
| --- | --- |
| `version` | 形式バージョン（現在 1）。一致しない値は拒否する |
| `name` | プリセット名 |
| `stages` | 段階の配列。各要素は `name`・`condition`・`depends_on`（段階名の配列） |

- `preset_to_json` は `ensure_ascii=False`、キーの昇順、インデント 2 で出力し、同じプリセットから同じ文字列を得られるようにします。
- `preset_from_json` は JSON として読めるか、オブジェクトか、バージョンが一致するか、`stages` が配列かを確認し、段階列を登録簿で検証します。`depends_on` が配列でない段階は拒否します。
- 読込時に登録簿に無い処理名を含むプリセットは、`validate_pipeline` が未知の段階名として拒否します。

## 選択の解決順

`resolve_preset(bindings, presets, generation_id, function_name, default_name)` は次の順で使うプリセット名を1つ決めます。

1. `generation:<id>` の指定があれば使う（生成ごと）
2. 無ければ `function:<name>` の指定を使う（機能ごと）
3. どちらも無ければ既定のプリセット名を使う（既定）

キーは接頭辞付きで区別するため、生成の識別子と機能名が衝突しません。選んだ名前がプリセットに存在しない場合は、既定に黙って戻さず `PipelineValidationError` で拒否します。

## 条件式の仕様

段階の `condition` は次のいずれかです。条件式の解釈は `parse_condition` が行い、不明な形式は拒否します。

| 条件 | 形式 | 満たす条件 |
| --- | --- | --- |
| 常時 | `always` | 常に実行する |
| スコア | `score>=数値`・`score<=数値`・`score>数値`・`score<数値` | 現在のスコアが閾値と比較して真。数値は有限の値に限る（nan・inf は拒否） |
| タグ（有） | `tag:NAME` | 現在のタグ集合に NAME がある |
| タグ（無） | `tag:!NAME` | 現在のタグ集合に NAME が無い |
| 参照段階 | `ran:STAGE` | STAGE が実行済み（`ran`）である |

- スコアが未設定の段階では、スコア条件は満たさないものとして扱います。
- `ran:STAGE` の参照先は、その段階の `depends_on` に含まれている必要があります。含まれない場合は実行前に拒否します。
- タグ名と参照段階名が空の条件は拒否します。

## 段階実行と停止報告

`run_pipeline(stages, registry, executor, payload, initial_score, initial_tags)` は検証済みの段階列を順に実行します。`executor(段階名, 入力)` は `StageResult` を返す呼出し可能オブジェクトで、実際の処理はこの中で行われます。

| 段階の結果 | 意味 | 後続 |
| --- | --- | --- |
| `ran` | 実行して成功した。出力は次段の入力になり、スコアとタグは状態に反映される | 続行 |
| `skipped` | 条件を満たさず飛ばした | 続行 |
| `rejected` | `StageResult.rejected` が真。reject の出力は次段へ渡さない | 停止 |
| `failed` | executor が例外を投げた、または `StageResult` 以外を返した。例外は呼び出し元へ投げず報告する | 停止 |
| `not_run` | 停止により未実行 | - |

- 実行前に全段階の条件を検証し、登録簿に無い処理名があれば拒否します。
- 報告 `PipelineRunReport` は `status`（`completed` または `stopped`）、`stopped_by`（停止させた段階名。完了時は None）、`stop_reason`（段階名と理由を含む文字列）、`records`（段階ごとの出自・結果・理由。停止後の段階は `not_run`）、`output`（最後に実行した段階の出力、停止時は停止直前の出力）を持ちます。

## 検証

- `tests/test_post_process_pipeline_model.py`: 段階列の検証（重複・未知・未知参照・循環）
- `tests/test_post_process_pipeline_run.py`: 登録簿、プリセットの保存・復元、選択の解決順、条件式、段階実行と停止報告

これらは純粋ロジックの単体テストです。ComfyUI・A1111 などの実環境での動作は未確認です。

## 未達と判断待ち

| 項目 | 状態 | 理由 |
| --- | --- | --- |
| プリセットの保存先 | 判断待ち | 保存先のファイル位置と保存単位が未決定。本機能は保存先を持たない |
| GUI での選択と結果表示 | 実環境待ち | 画面の動作は ComfyUI・A1111 などの実環境で確認してから決める。未確認 |
| #243 との統合 | 後日 | #243 との接続は別の作業として後日行う |
