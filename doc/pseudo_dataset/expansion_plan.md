# 擬似データ拡張の計画（純粋ロジック）

[English](../en/pseudo_dataset/expansion_plan.md)

## 要約

元画像（1〜5枚）と方針から、生成する擬似サンプルの計画を決め、元画像と擬似サンプルを出自付きの順序で並べる純粋ロジックです。画像生成や評価は行わず、同じ入力からは必ず同じ結果を返します。実装は `shared/pseudo_dataset/expansion_plan.py` です。

## 方針: PseudoExpansionPolicy

| フィールド | 既定値 | 範囲・意味 |
| --- | --- | --- |
| `enabled` | `False` | 拡張のON/OFF。OFFなら擬似サンプルを計画しない |
| `max_per_original` | 3 | 1 以上 16 以下。元画像1枚あたりの擬似サンプル上限 |
| `max_total_synthetic` | 12 | 0 以上 200 以下。擬似サンプル全体の上限 |
| `min_original_percent` | 25 | 1 以上 100 以下。データセット全体に占める元画像の最低割合（%） |
| `variation_axes` | composition, pose, background | 変動軸の順序付きタプル。既知の軸のみ、重複と空は不可 |

不正な型、範囲外の値、未知または重複した軸は `ValueError` にします。

## 計画: plan_pseudo_expansion

1. 元画像IDは 1〜5 枚、空でない文字列、重複なしを要求します（それ以外は `ValueError`）。
2. 拡張がOFFなら空の計画を返します。
3. 総数の予算は `min(max_total_synthetic, n * (100 - p) // p)` です（n は元画像数、p は `min_original_percent`）。これにより元画像の割合が p% 以上に保たれます。
4. 連番（0 から `max_per_original - 1`）を外側、元画像を入力順に内側として巡回し、予算に達するまで擬似サンプルを追加します。1枚の入力でも同じ規則で候補を作れます。
5. 変動軸は連番を軸の数で割った余りで選びます。
6. seed は `生成元|軸|連番` の SHA-256 先頭4バイトで決めます。Python 標準の `hash()` は使いません。

## 組み立て: assemble_pseudo_dataset

- 元画像を入力順に `origin=original` として並べ、続けて擬似サンプルを計画順に `origin=synthetic` として並べます。
- 擬似サンプルの生成元が元画像に無い場合は `ValueError` にします。
- `original_share_percent` は、全項目に占める元画像の割合を切り捨ての整数%で返します。

## 段階1に含めないもの

画像生成、生成バックエンド、品質評価と除外、one-shot / low-shot 学習への接続、可視化、manifest への永続化は後続です（[親ページ](README.md)）。
