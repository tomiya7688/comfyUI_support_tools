# A1111 から Stable Diffusion WebUI Neo への移行可否と差分（Issue #35）

[English](en/a1111_neo_migration.md)

## 要約

現行の Automatic1111（以下 A1111）依存部分を、リポジトリのコードから洗い出して一覧化します。Neo 側の API・起動引数・配置の互換性は、この環境では実機で確認できないため未確認です。移行可否の最終判定と、Neo を新 backend として起動・生成できるかの確認は実環境が必要です。そのため本文書は「コードから確定できる事実」と「実環境で確認する項目」を分けて記録します。既存の A1111 backend は変更せず、そのまま利用できる状態を維持します。

## 判定の状態

| 項目 | 状態 | 理由 |
| --- | --- | --- |
| A1111 依存の洗い出し | 完了（本文書） | コードから確定できる |
| Neo の API・起動・配置の互換性 | [blocked:REAL_ENV] 未確認 | Neo の実インストールで確認が必要 |
| 移行可否の最終判定 | [blocked:REAL_ENV] 未判定 | 上記の確認結果が必要 |
| Neo を新 backend として起動・生成 | [blocked:REAL_ENV] 未実施 | 実環境と実モデルが必要 |
| 既存 A1111 利用を壊さない | コード上は維持（既存テストで検証） | 本PRは A1111 の挙動を変更しない。実環境での確認は未実施 |

## 既存 A1111 依存の一覧（コード由来）

### API endpoint

| endpoint | 用途 | 参照元 |
| --- | --- | --- |
| `/sdapi/v1/txt2img` | 画像生成 | `scripts/backend/image_generation_profile.py`、`src/comfyui_support_tools/applications/sequence/data/processing/a1111_generate_command.py` |
| `/sdapi/v1/img2img` | 画像から画像への生成 | `scripts/backend/image_to_image_profile.py` |
| `/sdapi/v1/interrogate` | 画像からのタグ推定（A1111 standard） | `scripts/backend/image_to_image_profile.py` |
| `/sdapi/v1/interrupt` | 生成の中断 | `scripts/backend/a1111_image_generation_backend.py` |
| `/sdapi/v1/progress` | 起動後の疎通確認（health URL） | `scripts/backend/backend_launch_spec.py` |
| `/sdapi/v1/sd-models` | checkpoint 候補の取得 | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/loras` | LoRA 候補の取得 | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/sd-vae` | VAE 候補の取得 | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/upscalers` | upscaler 候補の取得 | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/samplers` | sampler 候補の取得 | `scripts/backend/a1111_backend_catalog.py` |

API のベース URL 正規化は `scripts/backend/a1111_api_url.py` が担当し、上記 endpoint の suffix を除去します。

### 起動設定（`_create_a1111_launch_spec`）

| 項目 | 値 | 備考 |
| --- | --- | --- |
| 起動スクリプト | `launch.py` | Neo で同名か未確認 |
| 既定 port | 7860 | 未確認 |
| 起動フラグ | `--lowvram`、`--disable-safe-unpickle`、`--api` | Neo で同名か未確認 |
| 共有配置フラグ | `--ckpt-dir`、`--lora-dir`、`--vae-dir`、`--embeddings-dir`、`--hypernetwork-dir`、`--esrgan-models-path`、`--gfpgan-models-path`、`--codeformer-models-path` | Neo で同名か未確認 |
| 配置名 | `Stable-diffusion`、`models/Lora`、`models/VAE`、`models/ESRGAN` など | Neo の配置名は未確認 |

### 既定候補

- sampler: Euler a、Euler、DPM++ 2M（Karras 含む）、DDIM、UniPC など（`_A1111_SAMPLER_CHOICES`）
- upscaler: None、Lanczos、Nearest、Latent、R-ESRGAN 4x+ など（`_A1111_UPSCALER_CHOICES`）

## 移行で確認する差分（Neo 側・実環境で確認）

1. 上記 endpoint がすべて存在し、応答の項目名（`title`、`model_name`、`filename`、`name` など）が同じか。
2. 起動スクリプト名、port、`--api` 相当のフラグ、共有配置フラグの名前が同じか。
3. checkpoint・LoRA・VAE・upscaler の配置フォルダ名が同じか。
4. `interrupt`、`progress` の応答形式が同じか。
5. 拡張機能（NudeNet 等）と設定ファイルの互換性。
6. 生成結果（seed、サイズ、保存先）が A1111 と同じ条件で再現するか。

## 共存方針

- A1111 backend（`a1111`）は既存の登録を変更しません。
- Neo は backend ID として登録しません。実 API と起動方法が未確認のまま登録すると、誤った前提で動く恐れがあるためです。
- Neo を登録する場合は、確認結果を本文書に追記し、新しい backend ID として別の PR で追加します。

## 再確認の手順

- 本文書の endpoint 一覧は、`tests/test_a1111_neo_migration_inventory.py` がソースの `/sdapi/v1/` 参照と照合します。endpoint を追加・削除したら、この文書と英語版を同じPRで更新します。
- 実環境の確認（Neo 起動、A1111 既存利用の回帰確認）は、ローカル環境で行い、結果を本文書の判定表へ追記します。
