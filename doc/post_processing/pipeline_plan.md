# パイプライン計画（純粋ロジック）

[English](../en/post_processing/pipeline_plan.md)

## 要約

処理器の定義の列から、有効な処理器を段階順（同段階は定義順）に並べた実行計画を作り、依存関係と名前の重複を検証する純粋ロジックです。画像処理・モデル呼び出し・UI・既存の後処理呼び出しには依存しません。実装は `shared/post_processing/` の `processor_types.py`（型）と `pipeline_plan.py`（計画）です。

## 処理段階

`STAGE_ORDER` の順に実行します。

| 値 | 意味 |
| --- | --- |
| `inspection` | 破綻画像の検査と隔離 |
| `detection` | NSFW などの領域検出 |
| `transform` | モザイクなどの加工 |
| `output` | 形式変換・保存 |

## 型

| 型 | 役割 | 主な検証 |
| --- | --- | --- |
| `ProcessorSpec` | 処理器の定義（name, stage, enabled, requires） | name は小文字英字で始まる識別子、stage は既知の段階、requires は自己参照・重複なし |
| `DetectedRegion` | 検出領域（x, y, width, height, label, score） | 座標は 0 以上の整数、寸法は 1 以上、score は 0〜1（任意） |
| `ProcessorResult` | 1処理器の結果（processor_name, status, reason, regions） | status は applied / skipped / rejected / failed。rejected と failed は reason 必須。skipped は領域を持てない |

いずれも不正な値は `ValueError` にします。`to_metadata()` は JSON へ直列化できる辞書を返し、ログ・metadata に残す共通形式です。

## 計画: build_plan

1. 処理器名の重複を拒否する。
2. `enabled` の処理器だけを段階順に並べる（同段階は定義順を保つ）。
3. OFF の処理器名を `disabled` として記録する。
4. 有効な処理器の `requires` について、依存先が登録済みで、有効で、先に実行されることを確認する。違反は `ValueError`。

既定の処理器は `build_default_specs()` で作ります。引数 `inspection_enabled`、`nsfw_detection_enabled`、`mosaic_enabled`、`format_save_enabled` で個別にON/OFFします。`mosaic` は `nsfw_detector` に依存します。

| 処理器名 | 段階 | 依存先 |
| --- | --- | --- |
| `failure_inspector` | inspection | なし |
| `nsfw_detector` | detection | なし |
| `mosaic` | transform | `nsfw_detector` |
| `format_save` | output | なし |

## 範囲外（後続段階）

- 実画像に対する処理器の実行、結果の収集、検出領域へのモザイク適用。
- `scripts/backend/image_failure_inspector.py`、`scripts/backend/embedded_random_image.py` など既存の後処理呼び出しの置換。
- UI による ON/OFF 設定、設定の保存。
- A1111 / ComfyUI の画像取得部分と、フォルダ内既存画像への適用。
- 品質評価・レタッチなど、新しい処理器の実装。ここでは段階に組み込める定義の仕組みだけを用意しています。

## テスト

`tests/test_post_processing_pipeline_plan.py`（unittest）で、型の検証、既定計画の段階順、破綻隔離とモザイクの独立したON/OFF、依存関係違反の拒否、新規処理器の段階への組み込み、metadata の JSON 直列化を確認します。
