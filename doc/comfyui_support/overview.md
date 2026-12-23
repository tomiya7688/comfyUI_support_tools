# ComfyUI サポート層の強化設計

[English](../en/comfyui_support/overview.md) | [設計書の目次](../README.md)

## 要約

- 目的: ComfyUI の workflow を「安全に読み取り、事前に検査し、再現できる形で実行する」ための共通のサポート層を作り、ツール名どおりの ComfyUI サポート機能を強化する。
- 状態: 提案（未承認）。#442 のパラメータ定義の基盤（ParameterSpec / Registry / Resolved Set / Run Manifest への記録）は実装済みで、UI・プリセットへの結び付け、seed・scheduler の core 化、`resolve()` の出力変更は未実装
- 最終確認日: 2026-12-20
- 親ページ: [設計書の目次](../README.md)
- 子文書: [実用 workflow プリセット](presets.md)、[環境の自動構築](environment_setup.md)、[配布物プリセット](distribution_presets.md)
- 関連: [モデル構成](../model_catalog.md)、[Sequence CLI](../sequence_cli.md)、[UPD 標準](../architecture/upd_standard.md)
- 関連 Issue:
  - #267（Workflow Preset Library）
  - #21（default flow とモデル系統）
  - #266（Qwen-Image 対応）
  - #74（実環境検証）
  - #435（Run Manifest）
  - #442（Generation Parameter Resolver v2）
  - #443（Model Family Evidence Registry）

## 背景と範囲

### 解決する問題

現在の ComfyUI 連携は、`scripts/backend/comfy_ui_client.py` に集中しています。調査で確認した問題は次のとおりです。

| 問題 | 確認した場所 | 影響 |
| --- | --- | --- |
| 特定モデル名の書き換えがコードに直書きされている | `_expand_single_subgraph`（`qwen_3_06b_base.safetensors` などを置換） | 新しいモデル・workflow のたびにコードを直す必要がある |
| モデル入力を入力名の正規表現（`ckpt_name`、`unet_name` など）で推測している | `model_inputs` | `LoraLoader` など正規表現外の入力や独自ノードを見落とす |
| 実行前にノードやモデルの有無を検査しない | `generate` 系のメソッド | 欠けたカスタムノードやモデルが、実行時の分かりにくい失敗になる |
| 生成条件と成果物を対応づける記録がない | 出力 PNG のみ | 再現できない（#435 と同じ課題） |
| 対応する生成の種類が txt2img と img2img のみ | `ComfyUIClient` | 動画・アップスケール・後処理の workflow を扱えない |

### 対象

- workflow（API 形式 JSON、エディタ形式 JSON）の解析と、操作可能な項目の宣言的な公開
- 実行前検査（Preflight Doctor）
- 実行（キュー投入・進捗・キャンセル・成果物回収）と実行記録
- 実用的な workflow プリセットの同梱（採用基準は[実用 workflow プリセット](presets.md)）
- ワイルドカードプリセットと設定プリセットの配布（公開してよい部分だけをコピーして作る、[配布物プリセット](distribution_presets.md)）
- 不足するカスタムノード・モデル・Python 依存の自動導入（承認つき、[環境の自動構築](environment_setup.md)）
- ComfyUI 環境の状態把握（接続、カスタムノード、モデル配置）

### 対象外

- ノードグラフを編集する画面（ComfyUI 本体の役割）
- 利用者の承認なしでの外部コードの導入（導入は承認つきで自動化し、承認なしの実行はしない）
- ComfyUI 本体の改造・フォーク
- クラウド上の ComfyUI の管理

## 要件

- 利用者が達成すること: 好みの workflow を置くだけで、プロンプト・モデル・サイズなどを GUI と CLI から安全に差し替えて実行できる。
- 機能要件:
  1. workflow ごとに、差し替え可能な項目（プロンプト、モデル、サンプラー、サイズなど）を一覧できる。
  2. 実行前に、不足しているノード・モデルを検出し、対処方法つきで表示する。
  3. 実行中の進捗を表示し、途中で安全にキャンセルできる。
  4. 実行ごとに、使った workflow・設定・seed・成果物を記録する。
- 品質要件・制約:
  - 新しいモデルや workflow の追加で、コア部分のコード改修を不要にする（Issue #442、#443 の方針と同じ）。
  - 既定では ComfyUI の接続先をローカル（`127.0.0.1`）に限る。
  - [UPD 標準](../architecture/upd_standard.md)に従い、1 つの Application として他の Application の内部を直接 import しない。
- 前提条件: 現行コードが未使用の ComfyUI サーバー API（`/queue`、`/ws`）は、実環境での確認（#74）が済むまで「想定」として扱う。

## 設計

### 構成要素と責務

```mermaid
flowchart LR
    GUI["GUI / Sequence CLI<br/>（呼び出し元）"] --> API["comfyui_support.api<br/>（公開窓口）"]
    API --> DESC["Workflow Descriptor<br/>解析と項目の公開"]
    API --> DOC["Preflight Doctor<br/>実行前検査"]
    API --> RUN["Run Manager<br/>実行・進捗・記録"]
    API --> PRV["Environment Provisioner<br/>不足の自動導入"]
    DESC --> LIB[("Workflow Library<br/>flows/ と sidecar")]
    DOC --> SRV["ComfyUI サーバー<br/>object_info など"]
    DOC --> PRV
    PRV --> ENV[("ComfyUI 環境<br/>ノード・モデル・依存")]
    RUN --> SRV
    RUN --> MAN[("Run Manifest<br/>実行記録")]
```

線の意味は「呼び出し」です。`Workflow Library` と `Run Manifest` はファイルとして保存します。

| 構成要素 | 責務 |
| --- | --- |
| Workflow Descriptor | workflow を解析し、差し替え可能な項目・必要なノード・必要なモデル・出力ノードを一覧にする |
| Preflight Doctor | Descriptor と ComfyUI サーバーの状態を突き合わせ、不足を報告する |
| Run Manager | キュー投入、進捗取得、キャンセル、成果物の回収、実行記録の保存を行う |
| Environment Provisioner | Doctor が作った導入計画を、利用者の承認後に実行し、検証と取り消しの記録を残す |
| Workflow Library | プリセット（workflow、sidecar、必要物の固定一覧、受け入れテスト）を保存する |

### データ形式・状態

**sidecar（対応表）**: workflow の隣に `<workflow名>.bindings.json` を置き、公開する項目を宣言します。ノード名や入力名のコード直書きを、このファイルに移します。

```json
{
  "schema": 1,
  "title": "Qwen-Image txt2img",
  "family": "qwen-image",
  "bindings": [
    {"id": "prompt", "kind": "text", "node": "6", "input": "text"},
    {"id": "checkpoint", "kind": "model.unet", "node": "37", "input": "unet_name"},
    {"id": "seed", "kind": "int", "node": "3", "input": "seed"}
  ],
  "outputs": [{"node": "9", "kind": "image"}]
}
```

- sidecar が無い workflow は、Descriptor がノードの種類（`class_type`）から項目を推定します。推定結果は「推定」と明示し、利用者が sidecar として保存して確定できるようにします。
- `kind` は `text`、`int`、`float`、`enum`、`model.*`（checkpoint、unet、lora、vae など）、`image`、`file` の固定語彙とします。語彙の追加は ADR で決めます。

**Run Manifest**: 実行ごとに 1 ファイルを JSON で保存します。

- workflow のハッシュ、sidecar のハッシュ
- 差し替えた項目の値（seed を含む）
- 接続先とサーバーのバージョン（取得できた場合）
- 成果物のパスとハッシュ、所要時間、結果（成功・失敗・キャンセル）

### 入力・出力・エラー

| 処理 | 入力 | 出力 | 主なエラー |
| --- | --- | --- | --- |
| 解析 | workflow ファイルのパス | Descriptor | JSON が不正、未対応のエディタ形式 |
| 検査 | Descriptor、接続先 | 検査結果（不足の一覧と対処方法） | サーバーに接続できない |
| 実行 | Descriptor、項目の値 | 成果物と Run Manifest | 検査未通過、サーバーエラー、キャンセル |

### 権限・セキュリティ

- workflow の JSON はデータとして扱い、評価や実行をしません。ただしカスタムノードはサーバー上でコードを実行するため、導入は承認つきで行い、固定したコミットとハッシュを検証します（詳細は[環境の自動構築](environment_setup.md)）。
- 成果物の保存先に使う値（`filename_prefix` など）は、`..` や絶対パスを拒否して、設定した出力フォルダの外へ書き出せないようにします。
- 接続先がローカル以外のときは、利用者が設定で明示した場合のみ許可します。

### 代替案と採用理由

| 案 | 採用 | 理由 |
| --- | --- | --- |
| 現行の `ComfyUIClient` にモデルごとの分岐を足し続ける | しない | 追加のたびにコア改修が必要で、#442・#443 の方針に反する |
| workflow をすべて独自の高水準 DSL に変換する | しない | ComfyUI 本体の更新に追随し続ける負担が大きい |
| workflow はそのまま、項目の対応表だけ sidecar で宣言する | する | コード改修なしで追加でき、ComfyUI の workflow をそのまま使える |

### パラメータ定義（ParameterSpec / Registry / Resolved Set / Run Manifest への記録）

要約: 生成パラメータを、仕様（ParameterSpec）、登録簿（ParameterRegistry）、バックエンドとの結び付け（BackendBinding）、確定値の組（ResolvedParameterSet）、Run Manifest への記録の順に扱います。実装は `src/comfyui_support_tools/shared/` にあり、GUI・ComfyUI・A1111 の各バックエンドに依存しません。

#### ParameterSpec の解決戦略

| 戦略 | 型 | 設定値の扱い | 既定値・失敗時 |
| --- | --- | --- | --- |
| 固定（fixed） | `FixedSpec` | 設定を見ず、常に固定値を返す | 固定値そのもの |
| 数値範囲（numeric range） | `NumericRangeSpec` | 範囲内の int / float を採用する | 無効・範囲外なら既定値（既定値は範囲内であること） |
| 整数範囲（integer range） | `IntegerRangeSpec` | 範囲内の整数だけを採用する。bool と float は拒否する | 数値範囲と同じ |
| 候補（candidate） | `CandidateSpec` | 候補の要素と型まで一致する値だけを採用する | 既定値は持たず、候補外・無しは `ValueError` |
| 選択肢（choice） | `ChoiceSpec` | 選択肢に含まれる文字列を採用する | 無効・無しなら既定値（既定値は選択肢内であること） |

#### ParameterRegistry と BackendBinding

- `ParameterRegistry` は、名前が重複しない `ParameterSpec` の不変な集まりです。`register` は元を変えず新しい登録簿を返し、`resolve_all` は全仕様を解決して `ResolvedParameterSet` を作ります。
- 種類（kind）は仕様の型で決めます。整数範囲は `integer`、数値範囲は `number`、候補と選択肢は `choice`、固定値は値の型で `integer` / `number` / `choice` のいずれかになります。
- `BackendBinding` は、バックエンドが使うパラメータ名（`parameter_names`）と機能名（`capabilities`）を宣言し、`bind` で使用名だけの部分登録簿を作ります。
- **名前空間の規則**: バックエンド固有のパラメータ名は `namespace + "."`（例: `vendor.`）で始めます。名前空間を要さない共有名は `core_names` で宣言し、この接頭辞を付けません。登録に無い名前や、名前空間外の非 core 名は `ValueError` にします。
- 現時点では、全バックエンド共通の core 名の一覧をコードで固定していません。core 名は各 `BackendBinding` が宣言します。

#### データからの仕様登録（スキーマ駆動）

- `parameter_schema.py` は、仕様をデータ（mapping）から作ります。`build_spec` は1件を、`registry_from_data` は列を `ParameterRegistry` にします。
- 種類（kind）と必須項目・生成関数は `SpecKind` の表（既定は `DEFAULT_SPEC_KINDS`: `fixed`・`number_range`・`integer_range`・`candidate`・`choice`）で与えます。種類を増やすときは、呼び出し側で表を1件足した新しい表を渡します。core の検証・変換の本体は変更しません。
- 検証: 仕様データは mapping、`name` は空でない文字列、`kind` は表にある種類、必須項目の欠落と未知の項目は拒否します。候補と選択肢は list または tuple だけを受け付け（文字列の分解を防ぐ）、値の整合性（範囲・既定値・重複）は各 `ParameterSpec` の検証に任せます。違反はすべて `ValueError` です。
- 登録は `ParameterRegistry.register` を使うため、同名の重複は拒否されます。既存の `resolve()` の出力と既存の仕様クラスの挙動は変えていません。

#### ResolvedParameterSet（確定値の組）

- 各要素は `ParameterValue`（`value`・`kind`・`source`）です。`value` は JSON 互換の値だけを許し、タプルは保存時にリストへ変換します。
- `source` は `default`（設定が無く既定値を使った）、`configuration`（設定の値を使った）、`migrated`（旧 #8 設定から移行した）のいずれかです。
- `to_dict` は `{名前: {"value", "kind", "source"}}` の形を返し、`from_dict` は同じ形だけを受け入れます（余分なキーは拒否）。
- **旧 #8 設定の移行**（`from_legacy_settings`）: `cfg`（number）、`steps`（integer）、`resolution`（`WxH` 文字列または整数2要素、kind は resolution）、`sampler`（choice）を、型を検証して移行します。それ以外のキーは文字列のみ `string` として受け入れ、すべて `source` を `migrated` にします。

#### Run Manifest への記録

- `to_manifest_settings(parameters)` は、`settings["resolved_parameters"]` の下に名前順の `to_dict` 形式を入れた新しい dict を返します。入力は変更しません。
- `from_manifest_settings(settings)` は、そのキーを検証して `ResolvedParameterSet` に戻します。キーが無い、またはmappingでない場合は `ValueError` にします。

#### 段階 3: 解決順と確定値の検証（純粋ロジック）

- 実装は `shared/parameter_verification.py` にあります。UI・プリセット・既存の `resolve()` には接続していません。
- `resolution_order` は、パラメータを解決する順序を登録順で返します。`resolve_all` も登録順に解決し、結果は名前順に並びます。そのため、登録順を変えても確定値の組は同じになります。
- `verify_resolved_set` は、確定値の組が登録簿と一致するかを検証します。名前の不足と余分、種類（`_kind_of` で決まる integer・number・choice）の不一致、由来（`default`・`configuration`・`migrated` のいずれか）の未対応、仕様の `validate_value` に合わない値を、すべて `ValueError` で拒否します。
- `resolve_verified` は、`resolve_all` で解決した結果を `verify_resolved_set` で検証してから返します。値の正規化で保存形式になったタプル候補も、そのまま検証できます。
- 新しい種類や仕様を追加しても、この検証の本体は変更しません。仕様の `validate_value` と `_kind_of` の対応だけで判定します。

#### 現時点で未実装のこと

- UI（GUI の設定契約）とプリセットスキーマ（workflow の sidecar の `bindings`）への結び付けは未実装です。UI は同じ仕様データから入力欄を作る必要があります（未実装）。
- seed と scheduler は、正式な core パラメータとしてはまだ登録していません（データ登録の仕組みはあるが、標準の登録簿への追加は未実施）。
- 旧 #8 設定の移行（legacy preset migration）は、仕様データ経由ではまだ接続していません。
- Run Manifest への保存は既存の `to_manifest_settings` まで。生成・実行フローから resolved 値を書き出す配線は未実装です。
- 既存の `resolve()` の出力は変更していません。新しい `resolve_set()` を追加しただけです。既存の公開出力は従来どおりです。

## 動作フロー

```mermaid
sequenceDiagram
    participant U as 利用者（GUI / CLI）
    participant A as comfyui_support.api
    participant S as ComfyUI サーバー
    U->>A: workflow と項目の値を指定
    A->>A: Descriptor を作成（sidecar を読む）
    A->>S: object_info など（想定）で状態を取得
    A-->>U: 検査結果（不足があれば中止して対処方法を表示）
    A->>S: キューへ投入
    S-->>A: 進捗（想定: WebSocket）
    A-->>U: 進捗表示（キャンセル可）
    A->>A: 成果物を回収し Run Manifest を保存
    A-->>U: 成果物と実行記録
```

## インターフェース

- 呼び出し元: GUI のタブ、Sequence CLI（`comfyui_generate_command`）。
- 呼び出し先: ComfyUI サーバーの HTTP / WebSocket。現行コードが既に使っているのは `/prompt`、`/history/{id}`、`/view`、`/interrupt`、`/object_info/{node}` です（`/object_info` は候補の取得のみで、実行前検査には使っていません）。`/queue`（キュー削除）と `/ws`（進捗）は未使用で、想定です。実環境での確認は #74 の範囲です。
- 公開窓口は `src/comfyui_support_tools/applications/comfyui_support/api.py` に置きます（予定）。他の Application は内部の処理を直接 import せず、この窓口だけを使います。
- 互換性: 既存の `ComfyUIClient` と `ComfyUIImageGenerationBackend` は、新しい窓口へ段階的に載せ替えます。載せ替えが終わるまで公開メソッドを変えません。

## 失敗時・運用

- サーバーに接続できない場合は、検査結果に接続先と原因を表示し、実行しません。
- キャンセルは `/interrupt`（想定）とキュー削除で行い、途中の成果物は成功と区別して記録します。
- ログには、利用者のプロンプト本文とファイルパスを必要以上に出しません（Run Manifest にのみ保存）。
- 移行: sidecar が無い既存の workflow は、これまでどおり動作します（項目は推定）。ロールバックは、新しい窓口を使う呼び出しを元の `ComfyUIClient` へ戻すだけで済む形にします。

## 実装の段階

| 段階 | 内容 | 完了の目安 |
| --- | --- | --- |
| 1 | Workflow Descriptor と sidecar。直書きのモデル名置換を sidecar へ移す | 現行の 2 つの置換が sidecar で再現され、既存テストが通る |
| 2 | Preflight Doctor | 不足ノード・不足モデルを、実環境で検出できる（#74） |
| 3 | Run Manager と Run Manifest | 実行・キャンセル・記録が通る（#435 と統合） |
| 4 | Environment Provisioner（導入計画、承認、導入、取り消し） | 空の環境へ 1 つのプリセットの必要物を導入し、取り消せる |
| 5 | 実用プリセットの同梱（[基準](presets.md)を満たすものから 1 つずつ） | 各プリセットが 7 つの基準と受け入れテストを通る（#267、#21、#266） |
| 6 | 配布物プリセット（ワイルドカードの公開用コピーと設定プリセットを、配布物に同梱） | 試験用の原本で、除外リストどおりのコピーが作れ、原本が変わらない |
| 7 | 環境の状態把握（カスタムノード・モデル配置の一覧） | 既存の `sync_comfyui_model_links.py` と統合 |

各段階は、1 件の Issue と 1 件の PR に限定して進めます。

## 検証

- 正常系: 代表的な workflow（txt2img、img2img、Qwen-Image 系）で、Descriptor の項目が sidecar の宣言と一致する。実行して成果物と Run Manifest が得られる。
- 異常系: 壊れた JSON、不足ノード、不足モデル、接続不可、実行中のキャンセル、`..` を含む出力名を、それぞれ安全に拒否または中止できる。
- 性能・セキュリティ: 解析が大きな workflow（数百ノード）でも短時間で終わる。出力先の外へ書き出せない。
- 完了条件: 段階 1 から順に、対応するテストと、この文書の更新が同じ PR に含まれる。
- 未検証: 想定したエンドポイントの挙動、ComfyUI のバージョン差。実環境での確認（#74）まで「想定」と扱います。

## 未解決事項

1. sidecar を workflow の `extra` 領域に埋め込む案と、別ファイルにする案のどちらが ComfyUI のエディタ保存で壊れにくいか（別ファイルを仮に採用）。
2. 進捗の取得を WebSocket にするか、`/history` のポーリングにするか（実環境で確認）。
3. `kind` の語彙の拡張手順（ADR にする）。

## 関連資料

- 実装（現行）:
  - `scripts/backend/comfy_ui_client.py`
  - `scripts/backend/comfyui_backend_catalog.py`
  - `scripts/backend/comfyui_image_generation_backend.py`
- 設定の保存場所: `scripts/context.py`（`comfy_flows`）
- ツール: `tools/maintenance/sync_comfyui_model_links.py`
