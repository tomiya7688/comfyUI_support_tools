# 拡張性品質ゲート（段階1: 純粋な検査ロジック）

[日本語](README.md) | [English](../en/extensibility_gate/README.md)

## 要約

Issue #445（Extensibility & Integration Quality Gate）の**段階1**として、拡張性を損なう禁止パターンを**データとして検出する**純粋な検査モジュールを追加します。
検査は `tools/architecture/extensibility_check.py` が行い、既存の `app_boundary_check.py` と同じ考え方（違反一覧・baseline・失敗一覧）を採用します。
段階1では **completion gate や CI へは接続しません**。既存コードも変更せず、既存の違反は baseline に理由付きで記録するだけにします。CI 接続は残作業です。

## 目的

「動くか」だけでなく、次のbackend・model・action・evaluator・parameterを、既存coreの改修なし、または最小のcomposition-root変更だけで追加できるかを機械的に見るための土台を作ります。
対象は Issue #445 の次の禁止パターンです。

- 中央の固定リスト（registryを名乗りながら、追加のたびに中央のlist/dict/tupleを編集する設計）
- 中央の文字列分岐（extension追加のたびに if/elif を増やす設計）
- UI層での外部処理の混在（`scripts/tabs` で subprocess・通信・ファイル変更を直接行う）
- 大きすぎる責務（行数を超えたファイル・クラスへの新責務の追加）

## 検出規則

| 規則ID | 内容 | 既定の閾値・対象 |
| --- | --- | --- |
| XQG000 | 構文エラーで検査できない | すべての `.py` |
| XQG101 | モジュール直下の固定リスト（dict・list・tuple・set・frozenset）に文字列要素を列挙 | 文字列6件以上 |
| XQG102 | 文字列の一致比較（`==` と `in`）による if/elif 分岐の列挙 | 分岐3件以上 |
| XQG201 | `scripts/tabs/` で外部処理を直接呼出し | `subprocess.*`・`requests.*`・`urllib.request.*`・`shutil.*`・`os.system/popen/remove/unlink/rename`・`httpx` の HTTP 操作 |
| XQG301 | ファイルの責務監査トリガー | 1000行超 |
| XQG302 | クラスの責務監査トリガー | 500行超 |

閾値は `tools/architecture/extensibility_check.py` の定数です。
XQG301 と XQG302 は「直ちに違反」ではなく、分割レビューの対象を示すトリガーです（`doc/コーディング規約.md` の1000行監査の方針に従う）。

## 報告構造

- 違反1件は `Finding`（`path`・`line`・`rule`・`message`）で表します。
- `build_report` は `ok`・`finding_count`・`counts_by_rule`・`findings`・`errors` を持つ辞書を返します。
- 標準出力は `[規則ID] path:行: 内容` の形式です。`--json` を付けると、上の報告構造をJSONで出します。

## baseline の仕組み

baseline は `tools/architecture/extensibility_baseline.json` にあり、`(path, rule)` ごとに次を記録します。

- `max_count`: 許容する違反数（現状の件数）
- `reason`: 理由（空は失敗）。既存の所有Issueを書く

判定は次のとおりです。

- 検出数が `max_count` を超える → 失敗（新規の違反）
- 理由が空の許容 → 失敗
- 検出数が `max_count` を下回る → 失敗（baseline を減らす更新を求める）

段階1の baseline には、既存コードの47件（32組）を記録しています。既存の違反は一括で直しません。新規の違反と、既存の違反の増加だけを止めます。
所有Issueが決まっていないものは「未割当（次段で割当予定）」と書いています。Issue #445 が求める「既存負債の所有Issue化」は残作業です。

## 実行方法

```bash
/usr/bin/python3.12 tools/architecture/extensibility_check.py
/usr/bin/python3.12 tools/architecture/extensibility_check.py --json
```

終了コードは、合格が0、失敗（新規違反・baseline の不整合）が1です。

## 段階1の範囲と残作業

段階1で実装したもの:

- 純粋な検査ロジック（`scan_source`・`compare_baseline`・`build_report`）
- 報告構造と baseline の仕組み
- 単体テスト（`tests/tools/architecture/test_extensibility_check.py`、一時ディレクトリの小さな fixture を使用）
- 既存違反の baseline 記録（理由付き）

段階1で**やらない**もの（残作業）:

- `completion_gate.py` と CI への接続（Issue #445 の CI wiring。`app_boundary_check.py` と同じ位置づけで追加する）
- 差分ベースの検査（「触った mega-module への新責務追加」を、diff の行単位で判定する。現在は全体の行数だけを見る）
- fake extension を使った「既存coreを変えずに拡張できる」テスト（Acceptance の項目）
- EXT006（ドメイン定数の混入）、EXT009（settings schema 接続）、EXT010（共有runtimeの再実装）の検出
- 所有Issueが未割当の既存違反の割当

## 既知の制限

- 名前による判定である。`from subprocess import run` のように別名で取り込んだ呼出しは XQG201 で検出できない。
- XQG101 は「モジュール直下」だけを見る。クラス内の固定リストは対象外。
- XQG102 は文字列比較だけを数える。`match` 文や数値・enumの分岐は対象外。
- 検査範囲は `scripts/` 配下に限る（`app_boundary_check.py` と同じ既定範囲）。
- 行数の判定は全体の大きさだけを見る。責務が混在しているかは、人間のレビューで判断する。

## 段階2: 差分の評価（純粋なロジック）

段階2では、全体検査の違反を**差分の追加行**に当てはめて判定する純粋なロジックを `tools/architecture/extensibility_diff.py` に追加します。git の起動・ファイルの書換え・CI 接続は行いません。

段階2で実装したもの:

- `parse_added_lines`: unified diff の全文から、対象パスごとの追加行番号（新ファイルの行番号）を抽出します。削除行は行番号を進めず、hunk の内側の `+++` 風の内容は見出しとして扱いません。
- `evaluate_diff`: 違反を次の2種類に分けます。
  - 差し戻し対象: XQG101・XQG102・XQG201 は、追加行上に検出された場合だけ対象にします。XQG000 は、対象ファイルに触れた時に対象にします。
  - 分割レビュー対象: XQG301 は、対象ファイルに1行でも追加があれば対象にします。失敗にはしません。
- `build_diff_report`: 差し戻し件数・規則ごとの件数・分割レビュー対象を報告構造にまとめます。`ok` は差し戻しが無い時だけ true です。
- 単体テスト `tests/tools/architecture/test_extensibility_diff.py`（diff の文字列を fixture として使用）

判定の方針:

- 既存違反の行を変えていない差分では差し戻しません。baseline の件数ではなく、追加行との一致で判定します。
- 差分の中で触れていないファイルの違反は、差し戻しにも監査にも入れません。

段階2で**やらない**もの（残作業）:

- `git diff` の取得と CLI への接続、`completion_gate.py` と CI への接続
- XQG302（クラスの大きさ）の差分判定。クラスの終了行が `Finding` に無いため、終了行を持つ検査が必要です。
- EXT006・EXT009・EXT010 の検出、所有Issueの割当、fake extension を使ったテスト

既知の制限（段階2）:

- 違反は検出の開始行で報告します。複数行の固定リストに要素を1つ足しただけでは、開始行が追加行にならないため XQG101 は差し戻しになりません。
- XQG301 は、1行でも触れたファイル全体を分割レビュー対象にします。追加の規模は見ません。

## 関連

- [コーディング規約](../コーディング規約.md)（EXT001〜EXT010 の拡張性規則の正本）
- [UPD + パーツ組み換え標準設計](../architecture/upd_standard.md)
- [アプリ境界検査](../../tools/architecture/README.md)（同じ考え方の既存検査）
- Issue #445（Extensibility & Integration Quality Gate）
