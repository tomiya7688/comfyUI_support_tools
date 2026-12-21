# LoRA Composition Lab: 複数LoRAの干渉解析（第1段階）

[English](en/lora_composition.md)

## 要約

複数LoRAの適用強度と、各LoRAの影響の大きさ（外部から与える数値）から、合計重みの上限超過・影響の合計の上限超過・組み合わせごとの干渉を決定的に算出する純粋ロジックを追加する。LoRAファイルの読み込み、マージ実行、推論、GUIは含まない。

- 対象: `src/comfyui_support_tools/shared/lora_composition.py`
- 関連Issue: #359（LoRA Composition Lab: 複数LoRAの干渉解析・自動合成）

## 背景と範囲

Issue #359 は、複数LoRAを同時に適用したときの干渉を解析し、自動合成につなげる機能を求めている。第1段階では、後続の読み込み・合成処理から独立して検証できる判定部分だけを作る。

含むもの:

- LoRAごとの入力（名前・適用強度・影響の大きさ）の検証と不変データ型
- 合計重み・影響の合計・組み合わせの干渉を求める純粋関数
- 警告の不変データ型と、決定的な警告順序

含まないもの:

- LoRAファイルの読み込み、safetensorsのメタデータ解析
- LoRAのマージ実行、ComfyUIへの投入、推論
- GUI、設定の保存
- 影響の大きさを自動推定する処理（外部から与える）

## 入力と範囲

| 項目 | 範囲 | 備考 |
| --- | --- | --- |
| name | 空でない文字列、同じ合成内で一意 | 重複はエラー |
| weight（適用強度） | 有限の数値、絶対値 2.0 以下 | bool は拒否 |
| influence（影響の大きさ） | 有限の数値、0 以上 1 以下 | 外部から与える |

## 判定規則

`assess_lora_composition(entries, *, total_weight_limit, total_load_limit, interference_threshold)` は次を行う。

1. しきい値が有限で 0 より大きいことを検証する。
2. 入力がすべて `LoraEntry` で、名前が一意であることを検証する。
3. 入力順に次の値を求める。
   - `total_abs_weight` = Σ |weight|
   - `total_load` = Σ |weight| × influence
4. `total_abs_weight > total_weight_limit` なら `total_weight_exceeded` を出す（既定 2.0）。
5. `total_load > total_load_limit` なら `total_load_exceeded` を出す（既定 1.5）。
6. 両方の weight が 0 でない組み合わせごとに、`overlap = min(load_i, load_j)` を求め、`overlap >= interference_threshold` なら `pair_interference` を出す（既定 0.5）。

警告の順序は、合計重み、合計影響、組み合わせ（入力順の i < j）の順に固定する。同じ入力は必ず同じ結果になる。

空の入力は合計 0 で警告なしを返す。

## 警告の意味

- `total_weight_exceeded`: 適用強度の絶対値の合計が上限を超えた。
- `total_load_exceeded`: 影響の合計が上限を超えた。
- `pair_interference`: 2つのLoRAの影響の重なりが閾値以上になった。

警告が無いことは、合成結果の品質を保証しない。この判定基準で明らかな問題が無いことを示すだけである。

## 既定値の根拠

既定のしきい値は初期値であり、実測に基づく確定値ではない。調整は後続の段階で実測データに基づいて行う。

## 未決事項

- 既定のしきい値の妥当性（実際の複数LoRA合成での検証が必要）。
- 影響の大きさを外部からどの指標で与えるか（後続のIssueで決める）。
- 負の適用強度の扱い（現状は絶対値で合計する）。

## テスト

`tests/test_lora_composition.py` で次を確認する。

- 空入力で警告が出ない
- 合計重みの上限超過（上限ちょうどでは出ない）
- 合計影響の上限超過
- 組み合わせの干渉と、重み0の除外
- 同じ入力で同じ結果になる
- 範囲外・非有限・bool・空の名前・重複名・不正なしきい値・LoraEntry以外の入力を拒否する
