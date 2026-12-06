# Run Manifest（再現可能な実行記録）

## 要約
全Applicationの1回の実行について、入力・解決済み設定・seed・backend/modelの版・出力・警告・失敗・判断・系譜を、共通の形式で記録します。記録は `shared/contracts/run_manifest.py`（契約）と `shared/run_manifest_io.py`（保存粒度の適用とJSON出力）に分けます。Application固有の項目は知らず、設定値はこの層で保存粒度を選べます。

## 契約
- `RunManifest`: run_id、application_id/version、schema_version、開始・終了時刻、status、再現性区分、seeds、inputs、settings、backend_versions、environment、outputs、warnings、errors、decisions、selected_refs/rejected_refs、parent_run_id/child_run_ids、overrides。
- `Reproducibility`: `deterministic`（完全再現）、`best_effort`（条件付きで近い再現）、`non_deterministic`（再現を保証しない）。GPU・backend・modelで bit-exact でない場合は `best_effort` を使い、完全再現と誤表示しません。
- `PrivacyLevel`: `full`、`hash`（SHA-256）、`summary`（先頭のみ）、`none`（省略）。settingsとoverridesに適用し、prompt等を無条件に保存しません。
- `OutputRef.state` は `ArtifactState` の値（planned/writing/complete/failed/quarantined/superseded）と一致させます。

## 記録の作成（RunRecorder）
- `RunRecorder`（`shared/run_recorder.py`）は、開始時に実行IDと時刻を決め、入力・出力・警告・失敗・判断を追記し、`finish` で不変の `RunManifest` を返します。終了後の追記は `RuntimeError` で拒否し、渡された辞書はコピーします。時刻とIDは差し替え可能で、テストで固定できます。
- 記録形式の版は `RUN_SCHEMA_VERSION`（現在 `1`）です。

## 保存
- `write_manifest` は JSON（UTF-8、整形済み）を `atomic_write_bytes` で書きます。衝突時の扱いは成果物出力ポリシーと同じ `ConflictPolicy` に従い、完成名に不完全なJSONを残しません。

## 初回の組込み（sequence）
- `sequence run` に `--manifest PATH` を追加しました。指定すると、系列の各ステップの結果（done/error/skipped）と失敗内容を記録し、終了後に記録JSONを書きます。既存のファイルは置き換えず、結果の出力に `manifest_path` を含めます。
- 記録の終了は呼び出し側（CLI）の責務です。`SequenceRunner.run` は記録へ追記するだけで、終えません。
- 系列の保存（`SequenceStore.save`）と Tagger 結果の書込みは、共通の原子的な書込みを使うように変えました。どちらも従来どおり既存を上書きします（利用者が明示的に保存した先のため）。

## 範囲外（後続の作業）
- 各Applicationからの記録呼び出し（生成・動画・Dataset・LoRA等への組み込み）。
- 読み戻し時の意味検証（`validate_manifest_dict` は必須項目・版・再現性区分の整合だけを確かめる）。
- 入力ファイルのハッシュ計算（`InputRef.digest` は呼び出し側が与える）。
- 動画のrequested/actual timestamp、PTS、time_base の記録。
- 既存の成果物・ログとの相互参照、読み込み側の検証。

## 配置の理由
契約は Application-neutral な値の定義なので `shared/contracts/` に置きます。JSON化と原子的な書込みは特定のApplicationに依存しないため `shared/` の共通ユーティリティにします。
