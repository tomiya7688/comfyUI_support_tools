# Touka Hard-case（実写の失敗収集・分類・評価）

[English](../en/hard_case/README.md)

## 要約

実写で失敗した条件を記録し、複数軸でクラスタ化し、固定 regression set で再評価するための純粋ロジックです。Issue #341 の段階1として、失敗記録のスキーマ、難しさ信号、クラスタリング、サンプル選択、confidence の校正評価、regression set の集計と比較を実装しています。画像の読み込み、GPU 推論、学習、実データの評価は含みません（後続段階）。実装は `shared/hard_case/` です。

## 段階1の範囲

| モジュール | 役割 |
| --- | --- |
| `failure_record.py` | 失敗1件のスキーマ（入力ハッシュ、メタデータ、候補スコア、選択・却下候補、タグ、ローカル相対参照） |
| `hardness.py` | 難しさ信号（残差、低confidence領域比、候補不一致、時間不一致、アーティファクト）と統合スコア |
| `clustering.py` | 署名（メディア種別・素材・タグ全体）による複数軸クラスタと代表例 |
| `sampling.py` | 優先度（難しさ、不一致、高confidenceの誤り、希少素材）と、クラスタを交互に取る予算内選択 |
| `calibration.py` | 区間ごとの信頼度集計、expected calibration error、高confidenceの誤りの別枠抽出 |
| `regression.py` | 固定 regression set のケース定義、結果の集計（Top-1/3/5、破綻率、ECE）、実行間の比較 |

## 設計上の決定

- 画像バイトは保持しない。入力は SHA-256 のハッシュとローカル相対参照で表し、絶対パスと親ディレクトリ参照は拒否する。これにより実画像を外部へ送らない前提を守る。
- 失敗は1ラベルへ潰さない。タグは複数持てるものとし、クラスタの署名に全タグを含める。
- raw の confidence を確率として扱わない。正誤との対応を区間ごとに集計し、ECE と高confidenceの誤りを別枠で返す。
- 難しさ信号は未計測を許す。未計測の信号は重み付き平均から除き、全て未計測なら None を返す。
- すべての関数は決定的で、同じ入力から同じ結果を返す。

## 後続段階（未実装）

- ローカル履歴ストア（JSON Lines などへの保存と読み出し）。
- 埋め込み・視覚特徴の抽出と、それに基づくクラスタリング。
- 実写 regression set の固定と、Touka / Nuno による自動再評価の実行。
- 再学習・再ランキング用のエクスポート、低confidence時の conservative 出力への切り替え。
- 実データ・GPU での検証（本段階では未確認）。

## 関連

- テスト: `tests/test_hard_case_record_cluster_sampling.py`、`tests/test_hard_case_regression_calibration.py`
- 関連Issue: #341（親 #79、#14、#16、#81、#74）
