# Qwen-Image 系の Workflow Preset 定義（第1段階）

[English](../en/comfyui_support/qwen_image_presets.md) | [ComfyUI サポート層の設計](overview.md) | [実用 workflow プリセット設計](presets.md) | [設計書の目次](../README.md)

## 要約

- 目的: Qwen-Image 系（Qwen-Image、2512、Edit、Edit-2509、2.1）を、用途別の Workflow Preset として扱えるようにするためのデータ定義（スキーマ・登録・検証）を作る。
- 状態: 第1段階を実装済み。モデル取得・ComfyUI 実行・GPU・通信は行わない。実機での確認は未確認。
- 親ページ: [ComfyUI サポート層の設計](overview.md)、[実用 workflow プリセット設計](presets.md)
- 関連: Issue #266（Qwen-Image 系対応）、Issue #267（Workflow Preset Library）

## 背景と範囲

- 解決する問題: Qwen-Image 系の workflow を、利用者が JSON を直接編集せずに選べるようにしたい。そのためには、モデル世代ごとの能力・ライセンス・必要部品・露出パラメータを、コードから独立したデータとして宣言する必要がある。
- 第1段階の対象: Preset のスキーマ（`WorkflowPresetSpec`、`ModelFamilySpec`、`ExposedParameter`、`ModelComponent`）、登録簿（`WorkflowPresetRegistry`）、検証規則、Qwen-Image 系の定義データ、部品の不足検査（ファイル名の一覧との突き合わせ）。
- 第1段階の対象外（後続）:
  - ComfyUI 公式 workflow JSON の同梱（`workflow_file` は未同梱の `None`）。
  - 必要部品のファイル名の確定（公式名の確認後に設定する。未確認の間は「未確認」として報告する）。
  - モデルの自動判別（ファイル名・safetensors metadata による世代判定）。
  - Qwen 向けプロンプト方針、Structure control（Canny / Depth / Inpaint / Union Control）の Preset、加速 LoRA の Preset。
  - ComfyUI 実行、Preflight Doctor との接続、GUI への露出、Direct backend。

## 設計

### 構成

| 構成要素 | ファイル | 責務 |
| --- | --- | --- |
| スキーマ | `shared/workflow_preset/schema.py` | 能力・パラメータ語彙・部品の役割・定義の検証 |
| 登録簿 | `shared/workflow_preset/registry.py` | 世代と Preset の登録（登録時に検証）、検索、部品の不足検査 |
| Qwen-Image 定義 | `shared/workflow_preset/qwen_image_catalog.py` | 5 世代と標準 Preset 8 件の定義データ |

Generation 側は Preset の定義（能力とパラメータ）だけを見て、Qwen 専用ノードの詳細には依存しない。

### 能力と世代

| 能力 | 意味 | 対応する世代 |
| --- | --- | --- |
| `txt2img` | テキストから画像 | qwen-image、qwen-image-2512、qwen-image-2.1 |
| `image_edit` | 1 枚の画像を編集 | qwen-image-edit、qwen-image-edit-2509、qwen-image-2.1 |
| `multi_reference_edit` | 複数の参照画像で編集 | qwen-image-edit-2509、qwen-image-2.1 |
| `rgba_output` | 透過（RGBA）の出力 | qwen-image-2.1 |
| `inpaint` / `controlnet` | マスク編集・構造制御（語彙のみ。対応世代は後続） | なし |

Preset の能力は、その世代が対応する能力の部分集合でなければ登録できません。

### 露出パラメータ

パラメータ id は共通語彙に限り、種類を id ごとに固定します（例: `prompt` は text、`reference_images` は image_list）。能力ごとに、必要なパラメータのいずれかを露出していることを検査します（例: `txt2img` は `prompt`、`multi_reference_edit` は `reference_images`）。

### ライセンス（世代ごと）

| 世代 | 条件 | 商用利用 | 重みの同梱 |
| --- | --- | --- | --- |
| qwen-image、qwen-image-2512、qwen-image-edit、qwen-image-edit-2509 | Apache-2.0 | 可 | 同梱しない（既定） |
| qwen-image-2.1 | Qwen RESEARCH LICENSE AGREEMENT | 不可（非商用の研究・評価に限る） | 同梱しない（必須） |

- 非商用の世代で重みを同梱する定義は、登録時に拒否します。
- ライセンス情報は Issue #266 本文の記載に基づきます。原典のライセンス本文との照合は未確認です。

### 検証規則

- 世代・Preset の id は小文字の英数字で始まり、`-` `_` `.` を使えます（例: `qwen-image-2.1-txt2img`）。
- 未知の世代・能力・パラメータ id、種類の食い違い、既定値の範囲外、選択肢の無い enum を拒否します。
- 同じ preset_id、同じ family の二重登録を拒否します。
- 拡散モデルの部品を 1 つ以上要求します。
- `workflow_file` は相対の単純名で `.json` のものだけを許し、絶対パスと `..` を拒否します。
- 部品の検査では、ファイル名が未確認の部品を「未確認」、必須で利用可能な一覧に無い部品を「不足」として分けて返します。

## 代替案と採用理由

| 案 | 採用 | 理由 |
| --- | --- | --- |
| ライセンスを Preset ごとに持つ | 不採用 | 同じ世代の Preset で条件が食い違う危険がある。ライセンスは世代（版）ごとに 1 箇所で管理する |
| ファイル名を今すぐ確定して宣言する | 不採用 | 公式名を未確認のまま固定すると誤りが残る。未確認を明示し、後続で確定する |
| 能力を文字列の自由記述にする | 不採用 | 世代との照合ができない。既知の語彙に限る |

## 検証

- 単体テスト: `tests/test_workflow_preset_schema.py`、`tests/test_qwen_image_presets.py`（26 件）。
- 実機確認（未確認）: ComfyUI での実行、モデル部品の実在確認、公式 workflow との整合。

## 後続

- ComfyUI 公式 workflow の同梱と、必要部品のファイル名の確定（実機または公式情報で確認）。
- モデル世代の判別（証拠の強さは #443 の枠組みに合わせる）。
- Structure control と加速 LoRA の Preset、Qwen 向けプロンプト方針。
