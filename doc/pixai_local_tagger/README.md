# ローカル PixAI Tagger（Built-in backend・Issue #230）

[English](../en/pixai_local_tagger/README.md)

## 要約

PixAI Tagger の推論を、外部 PixAI API を呼ばずにアプリ内（ONNX Runtime）で行う Built-in backend の設計です。結果は外部 API と同じ `NormalizedTagResult` 形式で返し、GUI は公開関数だけを使います。モデル重み（`model.onnx`）はリポジトリに含めず、利用者のモデル置き場へ配置します。配置の正しさは `metadata.json` と SHA-256 照合で判定します。GPU（CUDA）は利用可能な時だけ優先し、CPU は必ず末尾に残します。実装は `src/comfyui_support_tools/shared/pixai_local_model.py`（配置・メタデータ・プロバイダ選択）、`pixai_local_tagger.py`（前処理・推論・正規化）、`pixai_tag_selection.py`（閾値選択）です。

## 目的

- 外部 PixAI API が使えない環境や、API 通信を避けたい場合にもタグ付けできるようにする。
- 外部 API 経路（既存の External Adapter）は変更しない。
- 外部 API と同じ結果形式にし、呼び出し側（GUI・タグ選別）の分岐を増やさない。

## 外部 API なしの経路

1. `open_local_tagger(model_dir, prefer_gpu, thresholds)` がモデル配置を判定する。
2. 状態が `ready` の時だけ、ONNX セッションを作って `PixaiLocalTagger` を返す。
3. `PixaiLocalTagger.interrogate(image_path)` が画像を前処理し、推論し、閾値を適用して結果を返す。
4. 結果の `backend` は `pixai_local` になる。外部 API の結果と混ざっても区別できる。

GUI は ONNX Runtime を直接触らない。依存は `list_available_providers` と `create_onnx_session` に閉じ込め、テストでは `provider_lister` と `session_factory` を差し替えて実モデルなしに検証する。

## モデル配置

| 項目 | 内容 |
| --- | --- |
| 重み | `model.onnx`（名前は固定）。リポジトリには含めない |
| メタデータ | `metadata.json`（同じディレクトリ） |
| メタデータの必須項目 | `version`・`input_size`・`layout`（NHWC または NCHW）・`mean`・`std`・`labels` |
| ラベル | 各要素は `name` と `category`（`general`・`character`・`copyright`・`rating` のいずれか） |
| SHA-256 | 任意項目。指定された場合は、モデルファイルのハッシュを 64 桁の小文字 16 進数で照合する |
| 上限 | ラベルは最大 20000 件、ラベル名は最大 256 文字 |

モデルのハッシュは分割読込で計算し、大きなファイルでもメモリを使い切らないようにします。照合に失敗したモデルは使いません。

## 状態

`inspect_model_dir` は次の状態のいずれかを返します。`ready` 以外では Tagger を作りません。

| 状態 | 意味 | 利用者への対応 |
| --- | --- | --- |
| `ready` | 配置・メタデータ・照合が揃い、推論可能 | そのまま使う |
| `missing_model` | `model.onnx` が無い | モデルを配置する |
| `missing_metadata` | `metadata.json` が無い | メタデータを配置する |
| `invalid_metadata` | メタデータの形式・項目・値が不正 | メタデータを作り直す |
| `checksum_mismatch` | モデルの SHA-256 がメタデータと一致しない | モデルを配置し直す |
| `read_error` | モデルファイルを読み込めない（権限・ディスク障害など） | 権限と配置先を確認する（配置し直しではない） |

各状態には日本語の説明（`message`）を付けます。

## 実行プロバイダ（GPU・CPU）

- `select_providers(available, prefer_gpu)` が実行順を決める。
- `prefer_gpu` が真で、かつ `CUDAExecutionProvider` が利用可能な時だけ CUDA を先頭に置く。
- CPU（`CPUExecutionProvider`）は常に末尾に残し、CPU 単独でも動作できるようにする。
- CUDA が無い環境では CPU だけになる（フォールバック）。

## 閾値と結果の形式

- カテゴリごとの既定閾値は general 0.35、character 0.85、copyright 0.35、rating 0.0。各閾値は 0 以上 1 以下の有限数だけを受け付ける。
- `normalize_probabilities` は確率列とラベル表を照合し、カテゴリ別に全件を降順（同確率は名前の昇順）に並べる。
- `content_tags`・`character_tags`・`copyright_tags` は閾値以上のものを採用する。`rating` は閾値以上の候補のうち最大スコアのラベルを採用し、該当がなければ空文字にする。
- `caption` は採用した general タグをカンマ区切りにしたもの。
- 画像は EXIF の向きを補正してから RGB にする。透過画像（alpha・パレット透過）は白背景へ合成してから推論する。
- 確率数がラベル数と一致しない、または値が不正な場合は `ValueError` にする。

## 未達事項

完了条件のうち、この環境では確認できないものは次のタグで管理します。未確認のものを確認済みとは書きません。

| タグ | 内容 | 現状 |
| --- | --- | --- |
| `[blocked:REAL_ENV]` | 実環境（ComfyUI・A1111 など）での動作確認 | 未実施。クラウド環境では実環境に接続できない |
| `[blocked:GPU]` | CUDA 実機での推論確認と、GPU 使用時のメモリ記録 | 未実施。CUDA 実機が無い環境では確認できない |
| `[blocked:DECISION]` | 人が決める事項（モデルの配布元・ライセンス・SHA-256 の固定値の扱いなど） | 未決定。オーナーの判断待ち |

単体テスト（`tests/test_pixai_local_tagger.py`・`tests/test_pixai_tag_selection.py`）は、偽のプロバイダ一覧と偽のセッションで配置判定・GPU 優先順・結果形式を確認します。実モデルの推論精度は確認対象外です。
