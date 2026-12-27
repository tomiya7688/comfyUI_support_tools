# Built-in Tagger Service（第1段階: 契約と検証）

[English](../en/tagger/README.md)

## 要約

Built-in Tagger Service（Issue #229）の第1段階として、backend共通の契約（不変データ型）、backend登録簿、要求と生応答の検証、タグ結果の正規化だけを実装します。推論の実行、モデルの読み込み、GPU/CPUの選択、ネットワーク通信は行いません。実モデルでの確認は未確認です。推論と個別backendは後続段階で追加します。

## 範囲

| 項目 | 第1段階 | 後続 |
| --- | --- | --- |
| 不変データ型（閾値・backend仕様・要求・結果） | 実装済み（`shared/contracts/built_in_tagger.py`） | - |
| `TaggerBackend` インターフェース（Protocol） | 定義のみ（`shared/built_in_tagger_service.py`） | `infer` の実装（推論） |
| backend登録簿（重複・未登録の拒否） | 実装済み | - |
| 要求の検証と解決（`BuiltInTaggerService.resolve`） | 実装済み | - |
| 生応答の正規化（`BuiltInTaggerService.normalize`） | 実装済み（既存 `tag_result_normalizer` を再利用） | - |
| backendごとの閾値 | 型と範囲検証まで | 各backendの既定値の割当て |
| 推論実行・モデル読み込み・model discovery/download | 対象外 | 後続（子Issue #230〜#232） |
| CPU/GPU/ONNX Runtime等のdevice選択 | 対象外 | 後続 |
| Fast/Balanced/Quality/Ensemble モード | 対象外 | 後続 |
| 既存 `tagger_backend.py`（External Adapter） | 変更なし | 統合方法は後続で検討 |

## 主な型

- `TaggerThresholds`: 一般・キャラクタータグの閾値（0〜1、有限数のみ）。既定値は 0.35 / 0.85。
- `TaggerBackendSpec`: backend_id、表示名、model_id、version。空文字を拒否する。
- `TaggerRequest`: 画像参照、backend_id、閾値。画像は読み込まない。
- `BuiltInTagResult`: 正規化済みの `NormalizedTagResult` と backend_id、model_id、backend_version。

## 正規化

backend固有の生応答は、既存の `parse_tag_result` で `NormalizedTagResult`（general/character/copyright/rating、scores、backend、model）へ変換します。これにより Folder Tagger・Media Inspector は既存の結果型をそのまま使えます。

## 検証

- 単体テスト: `tests/test_built_in_tagger_contracts.py`（推論を行わない fake backend で登録・差し替え・正規化を確認）。
- 外部Tagger（PixAI HTTP等）の既存経路には影響しません。
