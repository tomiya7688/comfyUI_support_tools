# 生成後処理の共通 Post Processor パイプライン

[English](../en/post_processing/README.md)

## 要約

生成結果に対する後処理（破綻画像の検査と隔離、NSFW領域の検出、モザイク適用、形式変換・保存）を、特定機能に固定しない共通パイプラインとして分離する機能の親ページです。処理器ごとにON/OFFでき、処理結果・検出領域・失敗理由を共通の metadata として残す方針です。第1段階として実装済みなのは、処理器の定義、検出領域と処理結果の型、実行計画の作成と検証という外部依存の無い純粋ロジックだけです。

- 関連Issue: [#7](https://github.com/tomiya7688/comfyUI_support_tools/issues/7)（親Issue: #1）
- 実行計画と型の詳細: [パイプライン計画（純粋ロジック）](pipeline_plan.md)

## 目標と対応案

```text
Generate/Input
  ↓
FailureInspector（inspection）
  ↓
NSFWDetector（detection）
  ↓
MosaicProcessor（transform）
  ↓
Format/Save（output）
```

- 処理器は段階（inspection → detection → transform → output）に属し、段階順に実行する。
- 処理器ごとにON/OFFでき、破綻隔離とモザイクは互いに独立して切り替えられる。
- モザイクは検出結果に依存するため、NSFW検出がOFFのときは計画を拒否する（依存関係の検証）。
- 処理器は backend 非依存の定義で表し、A1111 と ComfyUI の差は画像取得側で吸収する。
- 新しい処理器（将来の品質評価・レタッチ）は、定義を1つ追加すれば段階順に組み込める。生成本体の変更は不要。

## 段階と範囲

| 段階 | 内容 | 第1段階 |
| --- | --- | --- |
| 型と計画 | ProcessorSpec、DetectedRegion、ProcessorResult、build_plan | 実装済み（`shared/post_processing/`） |
| 実画像の処理 | 破綻検査・NSFW検出・モザイクの実行 | 対象外（後続段階） |
| 呼び出し置換 | `scripts/backend/image_failure_inspector.py`、`scripts/backend/embedded_random_image.py` 等の既存後処理を新パイプラインへ置換 | 対象外（後続段階） |
| UI | 処理器のON/OFF設定画面 | 対象外（後続段階） |
| 既存画像への適用 | フォルダ内画像への同一パイプラインの適用 | 対象外（後続段階） |

## 完了条件（Issue #7）の状況

- NSFWモザイクがRandom Imageの内部実装へ固定されない: 第1段階では処理器名を共通名（`nsfw_detector`、`mosaic`）で定義済み。既存実装の置換は後続。
- A1111/ComfyUI 双方へ同じ後処理を適用できる: 後続（実行と呼び出し置換が必要）。
- フォルダ内既存画像にも適用できる: 後続。
- 破綻隔離とモザイクを独立してON/OFFできる: 計画の段階で確認済み（テストあり）。
- processor 追加時に生成本体の変更が不要: 計画側は確認済み。生成本体側は後続。

上記のとおり、Issue #7 の完了条件はまだ全て満たしていません。本PRは段階1の純粋ロジックに限ります。
