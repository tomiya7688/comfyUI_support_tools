# データセット対応 Strategy Resolver（LoRA 学習戦略の決定）

> 要約: 画像枚数・重複率・多様性の集計値から、LoRA 学習戦略を決定的に選ぶ純粋関数と、理由を記録する結果型を定義する第1段階の設計です。学習の実行・GUI・ファイル I/O は含みません。

関連Issue: #277「Dataset-aware Strategy Resolver」

[English](../../en/dataset_strategy/README.md)

## 目的

学習データの状態に応じて LoRA の学習戦略（枚数帯ごとの方針、重複除去の推奨、多様性不足の警告）を決める処理を、副作用の無い関数として分離します。同じ入力からは必ず同じ結果が得られ、判定理由が記録されます。

## 範囲（第1段階）

| 含む | 含まない |
| --- | --- |
| 入力型 `DatasetProfile`（枚数・重複率・多様性）と検証 | 学習の実行・学習パラメータの適用 |
| 判定関数 `resolve_lora_strategy` | GUI 表示・ユーザー操作 |
| 結果型 `LoraStrategy`（戦略ID・フラグ・理由の列） | 画像の読み込み・重複率や多様性の算出 |
| 単体テスト | 既存の LoRA 関連コードとの型共有 |

既存の LoRA 関連の純粋ロジックとは型を共有せず、依存は標準ライブラリのみとします。

## 入力

| 項目 | 型 | 許容範囲 |
| --- | --- | --- |
| `image_count` | int | 1 以上（bool は不可） |
| `duplicate_ratio` | float | 0.0〜1.0 |
| `diversity` | float | 0.0〜1.0（大きいほど多様） |

範囲外・型不正は `ValueError` とします。

## 判定規則

1. 枚数の帯で戦略IDを決める（上限を含む）。

| 枚数 | 戦略ID |
| --- | --- |
| 1〜10 | `tiny` |
| 11〜30 | `small` |
| 31〜200 | `standard` |
| 201 以上 | `large` |

2. 重複率が `DUPLICATE_RATIO_THRESHOLD`（0.3）以上なら `needs_dedup` を真にし、理由を追加します。
3. 多様性が `LOW_DIVERSITY_THRESHOLD`（0.4）未満なら `low_diversity` を真にし、理由を追加します。
4. 理由は判定順（枚数、重複、多様性）に `reasons` へ記録します。

## 出力

`LoraStrategy`（不変）: `strategy`、`needs_dedup`、`low_diversity`、`reasons`（タプル）。

## 実装

- 本体: `src/comfyui_support_tools/shared/lora_strategy_resolver.py`
- テスト: `tests/test_lora_strategy_resolver.py`（枚数の境界、閾値、同一入力での同一結果、入力検証）

## 今後の段階（本PRの対象外）

- 戦略IDから学習パラメータ（エポック数・リピート数など）への変換
- 集計値の算出（画像ハッシュによる重複率、タグ分布による多様性）
- 学習実行・GUI への接続。GPU 学習は未実行であり、実機での確認は未確認です。
