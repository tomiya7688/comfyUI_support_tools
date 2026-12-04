# 画風のプロンプトの設計

[English](../en/comfyui_support/style_prompts.md) | [配布物プリセット](distribution_presets.md) | [ComfyUI サポート層の設計](overview.md) | [設計書の目次](../README.md)

## 要約

- 目的: 原本の `illust_styles_by_artist/` と、それを束ねる `illust_styles.txt` を、ほぼそのまま配布用にし、偏りと重複を減らす。
- 状態: 提案（未承認・未実装）
- 最終確認日: 2026-12-01
- 親ページ: [配布物プリセット](distribution_presets.md)
- 関連: [偏りと重複の共通規則](distribution_presets.md#偏りと重複の共通規則)

## 背景と範囲

- 利用者の判断: `illust_styles_by_artist/` は、ほぼそのままで構わない。作家名は使ってよい。
- 対象: `illust_styles_by_artist/`（15 ファイル）と、`illust_styles.txt`（束ねるファイル）。
- 対象外: `illust_styles_byLora/`（LoRA を呼び出す記法を含むため、配布しない）。

## 原本の状態（確認済み）

| 項目 | 内容 |
| --- | --- |
| 構成 | 作家ごとの小さなファイル（1 行から 14 行）と、大きな `illust_styles_many.txt`（508 行）、`illust_styles_artist_random.txt` |
| 表記 | 1 人の作家について、`style of 名前`、`名前 style`、`名前` の 3 つの書き方がある |
| LoRA の参照 | 各行に `__illust_styles_byLora/名前__` のような、LoRA 用のワイルドカードへの参照がある |
| 重複 | 全体で 583 行のうち、内容が異なるのは 373 行。`illust_styles_many.txt` は 508 行のうち 308 行だけが異なり、最大 25 回の重複がある |
| 重みの偏り | `illust_styles.txt` が、`illust_styles_many` を 3 回参照している（参照の繰り返しで選ばれやすくしている） |

## 配布用の変更

作家名はそのまま使います。次の 4 点だけを変更します。

1. LoRA の参照の除去: `__illust_styles_byLora/...__` のような参照を除く。残った部分（`style of 名前` など）は残す。LoRA の記法は、配布物のどこにも残さない。
2. 重複の除去: [共通規則](distribution_presets.md#偏りと重複の共通規則)に従い、同じ内容の行を 1 件にする。`illust_styles_many.txt` の最大 25 回の重複も、1 件にする。
3. 繰り返しによる重みの廃止: `illust_styles.txt` の参照の繰り返しをやめ、各ファイルを 1 回だけ参照する。選ばれやすさに差をつけたい場合は、重み付き行の記法で明示する（既定は均等）。
4. 作家ごとの均等な選択: 作家のファイルの行数に差があるため、作家を均等に選ぶ `by_artist.txt` を用意する。この 1 行は 1 人の作家を表す。件数に比例して選ぶ既存の形（`illust_styles_many.txt` を含む）も残す。

## 出力の構成

```text
presets/wildcards/illust_styles/
  by_artist.txt                 # 作家を均等に選ぶ（1 行 = 1 人の作家）
  many.txt                      # 件数に比例して選ぶ（重複を除いた全体）
  artists/<作家ID>.txt           # 作家ごとの書き方（style of / style / 名前のみ）
```

## 失敗時・運用

| 失敗 | 対応 |
| --- | --- |
| 参照を除いた結果、行が空になる | その行を出力しない |
| 重複を除いたあとの件数が極端に少ない | 件数をレポートに出し、利用者が確認する |
| 強調の記法（`(タグ:1.2)`）を含む行 | 記法は変更せずに残す |

## 検証

- 正常系: 試験用の小さな原本で、LoRA の参照が出力に無く、重複が 1 件になり、`by_artist.txt` は作家 1 人につき 1 行である。
- 異常系: 空のファイル、参照だけの行、文字コードの違いを安全に処理する。
- 完了条件: 実際の原本での実行と、差分レポートの確認は、利用者が行う。それまで、実際の原本から作った出力は未検証とする。

## 未解決事項

1. 作家の 3 つの書き方を、すべて残すか、代表の 1 つに絞るか（現在は残す案）。
2. `illust_styles_many.txt` の内容が、作家名を含むかどうかの確認（中身は未確認）。
