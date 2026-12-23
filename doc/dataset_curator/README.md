# LoRA Dataset Curator / Caption Planner（設計）

[日本語](#日本語) | [English](../en/dataset_curator/README.md)

## 日本語

### 要約

LoRA学習用フォルダをそのままtrainerへ渡さず、用途（character / clothing / style / object / pose）に応じて、学習画像のtrain/validation分割、用途別のcaption方針、近重複グループ単位の分割を決定的に作ります。本段階ではファイル読込・GPU・学習を行わない純粋関数のみを提供します。Issue #356 の全体要件のうち、分割とcaption方針の基盤部分を実装した段階です。

### 1. 範囲

| 項目 | 状態 |
| --- | --- |
| 用途別caption方針（吸収概念 / caption概念 / caption形式） | 実装済み（既定値の表） |
| group単位の決定的train/validation分割 | 実装済み |
| 画像枚数・比率・seedからの計画 | 実装済み |
| dataset inventory、重複検出、outlier分析、coverage matrix | 未実装（後続） |
| sample weight、crop policy、fingerprint、trainer export、#55 probe連携 | 未実装（後続） |

### 2. 契約（`shared/contracts/dataset_curation.py`）

- `DatasetImageEntry(image_id, group_id)`: 画像IDと近重複グループIDを持つ。
- `DatasetCurationRequest(usage, images, validation_ratio, seed)`: 計画入力。用途・画像一覧の非空と一意性、比率（0以上1未満）を検証する。
- `CaptionPolicy(usage, absorbed_concepts, caption_concepts, caption_format)`: 吸収概念とcaption概念の重複を拒否する。
- `DatasetCurationPlan(usage, train_image_ids, validation_image_ids, caption_policy, warnings)`: 学習側とvalidation側が重ならず、学習画像が1枚以上あることを検証する。

すべてfrozen dataclassとし、検証失敗は `ValueError` にする。

### 3. 計画ロジック（`shared/dataset_curation_planner.py`）

1. `group_id` ごとに画像をまとめ、画像IDでソートする。
2. group_id の並びを `random.Random(seed)` でシャッフルする（同じ入力・seedなら同じ結果）。
3. 目標枚数 `max(1, round(枚数 × 比率))`（比率0なら0）に達するまでgroup単位でvalidationへ回す。
4. 最後の1 groupは学習側に残し、学習画像が0枚になることを防ぐ。
5. validationが0枚なら `validation_empty`、目標に届かなければ `validation_short` の警告を返す。

同一groupの画像がtrainとvalidationに分かれることは無いため、near-duplicateがvalidationへ漏れにくい。

### 4. 用途別caption方針（既定値）

| 用途 | LoRAへ吸収する概念 | captionへ残す概念 | caption形式 |
| --- | --- | --- | --- |
| character | identity, face, unique_hairstyle, unique_accessory | pose, expression, camera, background, clothing | hybrid |
| clothing | garment_design | person_identity, pose, background, lighting | hybrid |
| style | line, coloring, shading, rendering | subject, composition, content | tags |
| object | object_identity, geometry | viewpoint, environment, lighting, composition | short_natural |
| pose | concept | pose, viewpoint, expression, background | tags |

caption形式は既定値であり、実データでの比較（#55 probe search）により変更する前提です。

### 5. 未確認事項

- 本段階はユニットテストのみ。実学習・GPU利用の確認は行っていない（未確認）。
- 既定のcaption形式と概念名は仮の値であり、実データの評価で見直す必要がある。
