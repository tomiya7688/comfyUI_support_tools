# Many prompt パックの設計

[English](../en/comfyui_support/many_prompt.md) | [配布物プリセット](distribution_presets.md) | [ComfyUI サポート層の設計](overview.md) | [設計書の目次](../README.md)

## 要約

- 目的: 原本の `many_prompt_by_artist/` を、配布用の `many_prompt` パックに作り替える。作者の名前を残さず、プロンプトをパートに分けて、混ぜて使える形にする。
- 状態: 提案（未承認・未実装）
- 最終確認日: 2026-12-01
- 親ページ: [配布物プリセット](distribution_presets.md)
- 関連: [キャラクタープロンプト](character_prompts.md)

## 背景と範囲

- 原本の状態（確認済み）: `many_prompt_by_artist/` に 88 ファイル、約 11.9 万行がある。1 行が 1 件の完成したプロンプトで、ファイル名は人名や投稿者の ID（例: `Curly_Brace-7084577.txt`）になっている。行の中に、`__illust_styles__` のような別のワイルドカードへの参照が含まれる。
- 解決する問題: ファイル名に人名が残る。プロンプトが完成した形で固定されていて、組み合わせを変えられない。
- 対象: `many_prompt_by_artist/` から作る `many_prompt` パック。
- 対象外: 原本の変更。`many_prompt_by_character/`、`many_prompt_by_manga/`、`manyprompt_by_past/` の扱い（未解決事項に記載）。

## 方針

利用者の指示にもとづき、次の 3 点を行います。

1. 名前の変更: パックの名前を `many_prompt` とする。作者の名前（ファイル名）は引き継がない。
2. 作者名の除去: ファイル名由来の人名や ID を、配布物のどこにも残さない。
3. パックへの分割と混合: プロンプトをパートに分け、全ファイルのパートを 1 か所に集めて混ぜられるようにする。

パートを全ファイル分まとめて重複を除くと、元の 1 件のプロンプトや元のファイルの並びを、出力から復元しにくくなります。

## 作り方

```mermaid
flowchart LR
    SRC[("原本<br/>many_prompt_by_artist/<br/>（読み取りのみ）")] --> F["1. 公開用の除外<br/>過激な行・LoRA 記法"]
    F --> R["2. 参照の整理<br/>未公開の参照を除く"]
    R --> S["3. パートに分割<br/>TagCategorySplitter"]
    S --> D["4. 集約と重複除去"]
    D --> M["5. 混合用の行を作る"]
    M --> REPORT["6. 差分レポート"]
    REPORT --> REVIEW{"7. 利用者が確認"}
    REVIEW -->|承認| OUT[("presets/wildcards/many_prompt/")]
```

1. 公開用の除外: [配布物プリセット](distribution_presets.md)の規則に従い、過激な表現の行と LoRA の記法を除く。この手順を、分割より先に行う。
2. 参照の整理: 行の中の `__名前__` が、公開物に含まれないワイルドカードを指す場合は、その参照を除く。
3. パートに分割: 既存の `scripts/backend/tag_category_splitter.py`（`TagCategorySplitter`）を使い、各行のタグを分ける。
4. 集約と重複除去: 全ファイルの結果をパートごとにまとめ、同じ内容の行は 1 件だけ残す。
5. 混合用の行を作る: パートを組み合わせて 1 つのプロンプトにする行を作る。
6. 差分レポート: 除いた行数、分割後のパートごとの行数、重複の件数を出す。
7. 利用者の確認: 承認するまで出力しない。

## 出力の構成

```text
presets/wildcards/many_prompt/
  character.txt                 # キャラクターのタグ
  clothes.txt                   # 服装
  pose.txt                      # ポーズ
  expression.txt                # 表情
  background.txt                # 背景
  situation.txt                 # 状況
  image_style.txt               # 画質と画風
  pose_situation_expression.txt # ポーズ・状況・表情をまとめたもの
  mix.txt                       # パートを組み合わせて 1 つのプロンプトにする
```

次は `mix.txt` の例です（記法は原本のワイルドカードに合わせる）。

```text
__many_prompt/image_style__, __many_prompt/character__, __many_prompt/clothes__, __many_prompt/pose_situation_expression__, __many_prompt/background__
```

- 整合性: 独立したパートを混ぜると、矛盾した組み合わせ（服装と状況が合わないなど）になりうる。そのため、関係が深いパートは、`pose_situation_expression` のようにまとまったもので提供する。
- 原本のハブが決め打ちしていた `censored` などの個人の好みのタグは、`mix.txt` に含めない。

## 失敗時・運用

| 失敗 | 対応 |
| --- | --- |
| 除外の結果、ほとんど残らない | 行数をレポートに出し、パックを出力するかを利用者が決める |
| 分割で、どのパートにも入らないタグがある | 既存の分割の規則では「キャラクター」に入る。利用者がレポートで確認する |
| 人名や ID が、行の内容に残っている | レポートに候補として出し、利用者が確認する |
| 参照が解決できない | 該当する参照を除く |

## 検証

- 正常系: 試験用の小さな原本で、出力のファイル名に人名や ID が無く、重複が除かれ、出力のどの行も原本の 1 件のプロンプトと全文一致しない。
- 異常系: 空のファイル、参照だけの行、タグが 1 つだけの行、文字コードの違いを安全に処理する。
- 完了条件: 実際の原本での実行と、差分レポートの確認は、利用者が行う。それまで、実際の原本から作った出力は未検証とする。

## 未解決事項

1. 実際の原本は、過激な表現を多く含む。除外した結果に残る量は、まだ測っていない（差分レポートで確認する）。
2. `many_prompt_by_character/`、`many_prompt_by_manga/`、`manyprompt_by_past/` にも、同じ手順を適用するか。
3. 原本にすでにある `many_prompt/` フォルダ（`many_prompt_all.txt`、81 行）を、入力に含めるか。
4. 既存の分割はキーワード方式で、精度に限りがある。より正確な分類（タグ辞書の利用など）に置き換えるか。
