# 成果物出力ポリシー

## 要約

画像・動画・JSON等の成果物を書き出す共通方針を定めます。衝突時の扱い（FAIL / SKIP / OVERWRITE / RENAME / VERSION）、一時ファイルへの書込みと検証を経た原子的な確定、一時ファイルの検出、安全なファイル名を、`shared/artifact_io.py` と `shared/contracts/artifact_contracts.py` に集約します。Issue #441 が対象です。

## 方針

- 衝突時の既定は FAIL です。上書きは OVERWRITE を明示した時だけ行います。
- batch/CLI は GUI の「ユーザーに聞く」に依存しません。
- 書込みは、同じフォルダの一時ファイルへ行い、fsync → 検証の後、既存ファイルを上書きしないリンクで完成名として公開します（OVERWRITE時だけ置換）。検証後に同名が先に作られても、FAILなら失敗、SKIPならスキップ、RENAME/VERSIONなら次の空き名へ進みます。検証に失敗した時は、完成名も一時ファイルも残しません。ハードリンクに対応しないファイルシステムでは、OVERWRITE以外の公開は空の予約ファイルを作らず、OSErrorで明示的に失敗します（OVERWRITEは置換で従来どおり動きます）。
- 入力と出力先が同じ場合は書き込みを拒否します。
- 文字列の長さはUTF-8のバイト数で制限します（日本語を含む名前でも、ファイル名の上限を超えません）。
- 一時ファイルの検出は、起動時に行えるよう `find_stale_temp_files` で提供します。削除は呼び出し側が判断します。
- 成果物の状態（planned / writing / complete / failed / quarantined / superseded）は `ArtifactState` として #435 の Run Manifest と揃えます。

## 範囲外（今回の変更に含まない）

- 各Applicationの書込み処理の置き換え（段階的に移行します）。
- 画像・動画の内容検証（PIL・ffprobe等に依存するため、Application側で `validate` として渡します）。
- sidecar のグループ管理（`group_id` の受け皿のみ用意しています）。

## 配置の判断

`shared/` には「保存処理」を置かない方針です（`upd_standard.md`）。本モジュールは特定Applicationに依存しない汎用のファイル操作であり、Application固有の保存処理は含まないため、`shared/` に置きます。判断に迷う場合は、この節を見直してください。
