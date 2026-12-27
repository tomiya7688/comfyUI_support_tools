# #442 Generation Parameter Resolver の UI・プリセット接続設計

[English](../en/comfyui_support/generation_parameter_wiring.md) | [ComfyUI サポート層の強化設計](overview.md) | [設計書の目次](../README.md)

## 要約

- 目的: #442 の残りである「UI（Random Image タブ）とプリセット（sidecar の bindings）から、パラメータ Resolver への接続」の設計を定めます。この文書は設計だけを扱い、実装は範囲外です。
- 結論: 接続点は4つです。A は GUI 入力を純粋な configuration へ変換する、B はプリセットの bindings を ParameterSpec 名へ写像する、C は Resolver の入口で `resolve_set` を使い backend を渡す、D は確定値を Run Manifest の `resolved_parameters` へ記録する、です。
- 既存コードは変更しません。
- 状態: 提案（未承認）。#442 は完了にしません。
- 親ページ: [ComfyUI サポート層の強化設計](overview.md)

## 背景: 現状の接続（コードで確認した事実）

| 箇所 | 現状 | 課題 |
| --- | --- | --- |
| GUI 入力 | `scripts/tabs/random_image.py` の `_generation_parameter_config` が Tk 変数（`var_cfg_spec` など）を読み、mode 付きの dict を作る | 範囲・候補の文字列解析が GUI クラス内にあり、GUI を起動せずにテストできない |
| 実行時の解決 | `scripts/backend/embedded_random_image.py` の `_resolve_generation_parameters` が `GenerationParameterResolver().resolve()` を呼ぶ | 設定が無い時の既定値 `cfg: 7.0` が呼び出し側に直書きされている |
| Resolver の出力 | `resolve()` は cfg / steps / resolution / sampler の4項目だけを型付きで返す。`resolve_set()` は種類・由来つきの組を返すが、本番コードからの呼び出しは無く、テストだけが使う | 登録簿を使う新しい入口が本番に接続されていない |
| backend 指定 | `resolve_parameters(configuration, backend)` は backend を受け取るが、`resolve` と `resolve_set` は渡さない | backend 固有のパラメータを本番で扱えない |
| 記録 | 生成画像の `<画像>.generation.json` に `parameters.to_dict()` を保存する。`to_manifest_settings`（`src/comfyui_support_tools/shared/resolved_parameter_manifest.py`）は本番から呼ばれていない | Run Manifest に確定値が残らない |
| 由来（source）の判定 | `resolve_set` は「設定値が None でないか」で決める。`ParameterRegistry.resolve_all` は `spec.accepts()` で決める | 2つの規則が並存し、None と無効値の扱いが一致しない |
| 種類名（kind） | ParameterSpec の `value_type`（number / integer / text / resolution）、`_kind_of` の結果（integer / number / choice）、sidecar の kind（text / int / model.unet / image）の3系統がある | 語彙が揃わず、どこで写すかが決まっていない |

## 接続点の設計

### A. GUI 入力から configuration へ（UI 層）

- 責務: Tk 変数の文字列を、GUI に依存しない純粋な関数で mode 付き configuration へ変換する。
- 形: タブは Tk 変数を読み、文字列だけを持つ値オブジェクト（仮称 `GenerationParameterForm`、frozen dataclass）を作る。変換関数はそれを受け取り、現行と同じ形の dict（キーは `cfg` / `steps` / `resolution` / `sampler`）を返す。
- 失敗時: 形式が不正な入力は `ValueError` とし、現行のメッセージを維持する。UI はその文言を表示し、生成を始めない。
- 検証: GUI を起動せず、全 mode の組み合わせと不正入力を単体テストで確認する。

### B. プリセット bindings から ParameterSpec へ（プリセット層）

- 対象: sidecar の `bindings` のうち、`id` が登録簿の名前（`cfg` / `steps` / `resolution` / `sampler`、将来は `seed` / `scheduler`）と一致するものを「パラメータ binding」とします。
- 写像: パラメータ binding の `id` を `BackendBinding.parameter_names` へ写します。`node` と `input` は ComfyUI workflow への書き込み先であり、Resolver は関知しません。
- 種類の変換: sidecar の `kind` は workflow 上の入力型で、ParameterSpec の `value_type` とは別の語彙です。変換表は binding を読む1か所だけに置きます（`int` → `integer`、`float` → `number`、`text` → `text`）。`resolution` は単一の入力に対応しないため、width / height が別 node に分かれる場合の複合 binding として、実 workflow を見て決めます（#74 と合わせる）。
- 未知の `id`: `BackendBinding.bind` が `ValueError` を返すので、Descriptor はそのプリセットを「未対応パラメータ」として Preflight に表示します。黙って無視したり、既定値で実行したりしません。
- プリセットの既定設定: プリセットは `generation_parameters` ブロックを持ってよく、その中身は GUI と同じ mode 付き schema にします。プリセット専用の schema は作りません。検証も GUI と同じ `validate_options` の経路を通します。

### C. Resolver の入口（Process 層）

- 入口: 既存の `GenerationParameterResolver.resolve_set` を使います。新しい入口は作りません。
- 追加: `backend` を keyword-only 引数として追加します。既定値は `None` とし、既存の呼び出しは変わりません。
- 出力: `resolve()` の出力は変えません（[概要](overview.md)の既存方針）。埋め込み実行は段階的に `resolve_set` へ移し、4項目の結果は `resolve_set` の値から組み立てます。`to_dict` の保存形式も維持します。
- 由来の判定: 新しい入口では `spec.accepts()` の規則を正とします。理由は、判定が spec 単位で閉じ、拡張時に1か所の変更で済むためです。None と無効値の扱いの差は、実装時にテストで固定します。
- 既定値の定義元: `cfg` の `7.0` を呼び出し側から外し、登録簿の既定値へ移す案です。現在の `default_parameter_registry` は cfg に既定値を持たないため、この変更は cfg 未指定時の挙動を変えます。実装Issueで既存テストと合わせて決めます（未決）。

### D. 確定値の記録（Run Manifest）

- 記録: `to_manifest_settings` の結果を `settings["resolved_parameters"]` として Run Manifest へ追加します。既存のキーは変えません。
- 画像側: `<画像>.generation.json` は既存の読み手を壊さないため、形式を変えません。Manifest への記録は追加です。
- 復元: `from_manifest_settings` は `resolved_parameters` が無い場合 `ValueError` を返します。そのため呼び出し側は、キーの有無を先に確認し、無い場合は「未記録の旧 Manifest」として扱います。エラーにはしません。

## 全体の流れ

```mermaid
flowchart LR
    F["GUI の入力（文字列）"] --> A["A: 純粋な変換（UI 層）"]
    P["プリセット sidecar<br/>bindings と generation_parameters"] --> B["B: 写像と検証（プリセット層）"]
    A --> C["C: resolve_set(configuration, backend)"]
    B --> C
    C --> G["生成（確定値を ComfyUI へ渡す）"]
    C --> D["D: to_manifest_settings → Run Manifest"]
```

## 失敗時の挙動

- 設定の形式や値が不正: `ValueError`。UI は表示して生成しません。プリセットは Preflight で「未対応」と表示します。
- 確定値が JSON 互換でない: `ParameterValue` が `ValueError` を返し、生成前に止まります。
- 旧 Manifest に `resolved_parameters` が無い: 未記録として扱い、エラーにしません。
- 確定値は ComfyUI へ送る前にすべて作るので、一部だけ送られる状態は起きません。

## 互換性

- 既存の公開メソッド（`resolve`、`resolve_parameters`、旧 #8 設定の移行）は変えません。
- `.generation.json` の形式は変えません。
- sidecar が無い workflow は、これまでどおり動きます。bindings の写像は行いません。

## テスト方針（実装時）

- A: GUI を起動せず、全 mode と不正入力を純粋な変換関数で検証します。
- B: bindings の `id` から ParameterSpec への写像、未知の `id` の失敗、kind 変換表を検証します。
- C: `resolve_set` の backend 指定、由来の規則、`resolve` の出力が変わらないことを検証します。
- D: `to_manifest_settings` から `from_manifest_settings` への往復と、旧 Manifest の扱いを検証します。
- 差し替え: 別の binding 実装や fake を使っても、UI と embedded 実行の呼び出し側を変えずに動くことを contract test で確認します。
- 実 ComfyUI での確認は #74 の範囲です。未確認の項目は未確認と記録します。

## 決定事項（可逆な選択と理由）

1. UI 変換の入力は文字列だけを持つ dataclass とします。理由: Tk への依存を外し、GUI なしでテストするためです。
2. 新しい入口の由来規則は `accepts()` に統一します。理由: 規則を spec 単位に閉じ、拡張時の変更箇所を1つにするためです。
3. sidecar の kind は ComfyUI の入力型として別に扱い、1か所で `value_type` へ写します。理由: 2つの語彙を混ぜると kind の比較が崩れるためです。
4. `resolve()` の出力は変えません。理由: 既存利用者を守り、概要の既存方針に合わせるためです。
5. Run Manifest への記録は追加だけにします。理由: 既存の Manifest 読み手との互換を保つためです。

## 未決・範囲外

- seed と scheduler の core 登録（#442 の別の項目で、未実装）。
- resolution の sidecar 表現（width / height が別 node に分かれる場合）。実 workflow を見て決めます。
- cfg の既定値を登録簿へ置く変更。挙動が変わるため、実装Issueで決めます。
- 本設計は #442 を完了にしません。実装の後に、Issue の完了条件を1つずつ確認します。
