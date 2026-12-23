# LoRA 学習の推奨とリスク判定（純粋ロジック）

[English](../en/lora_training_advice/README.md)

## 要約

LoRA 学習を開始する前に、データセットを検査して主要リスクを可視化し、推奨の学習戦略を決める純粋ロジックの親ページです。第1段階として実装済みなのは、データ検査（阻止エラーとリスク）、戦略推奨、Auto / Manual / Advanced の上書き解決、表示用の facade だけです。画面（UI）、学習の実行、GPU、通信は後続の段階に残します。

- 関連Issue: [#280](https://github.com/tomiya7688/comfyUI_support_tools/issues/280)（親: #274、関連: #217）

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | データ検査（阻止エラーとリスク）、戦略推奨、Auto / Manual / Advanced の解決、表示用 facade（純粋ロジックと単体テスト） | 本PR |
| 2 | 推奨戦略の表示（recommendation summary UI）、リスクの表示（risk summary UI）、推奨理由の表示 | 後続 |
| 3 | Manual 上書き UI、Advanced 設定への導線、resolved Training Profile のプレビュー画面 | 後続 |
| 4 | 警告（warning）と阻止エラー（hard error）の画面上の区別、学習開始ボタンとの接続 | 後続 |
| 5 | 画像解析による集計値の取得（枚数・重複・背景・多様性・解像度などの計測） | 後続 |

## 設計方針

- 入力は集計済みの数値（`DatasetSummary`）だけにし、画像の読込や計測は行わない。
- 判定の閾値は `dataset_risk.py` と `strategy_resolver.py` の定数で定義し、処理本体に数値を散在させない。
- 阻止エラー（学習を止める）と警告（理由を示すが学習は止めない）を、別の一覧として返す。
- 画面は `advice.py` の facade だけを呼ぶ。戦略解決の内部（`strategy_resolver.py`）へ直接依存しない。
- Auto は推奨をそのまま採用し、上書きを受け付けない。Manual は回数（repeats / epochs）だけ上書きできる。Advanced は全項目を上書きできる。各項目の由来（auto / manual / advanced）を残す。
- 数値（閾値・推奨の回数やランク）は初期値であり、実機での検証後に調整する。

## 判定の一覧

| リスク（RiskKind） | 判定条件（既定の閾値） |
| --- | --- |
| overfitting | 有効枚数が 20 未満 |
| underfitting | 有効枚数が 1000 を超える |
| background_leakage | 背景の漏れ込み比率が 0.3 以上 |
| insufficient_diversity | 多様性スコアが 0.4 未満 |
| duplicate_dominance | 重複比率が 0.3 以上 |
| caption_quality | キャプション欠落比率が 0.1 以上 |
| insufficient_resolution | 短辺の中央値が系統の推奨解像度未満（sd1.5: 512px、sdxl: 1024px、未知: 512px） |
| class_imbalance | 2クラス以上で、最大クラスの占有率が 0.8 以上 |

阻止エラーは「画像が0枚」だけです。有効枚数は「画像枚数 − 重複枚数」です。

## 関連

- 実装: `src/comfyui_support_tools/shared/lora_training_advice/`（`dataset_risk.py`、`strategy_resolver.py`、`advice.py`）
- テスト: `tests/test_lora_training_advice.py`
- 学習本体の設計: [モデル学習（LoRA）](../モデル学習.md)
