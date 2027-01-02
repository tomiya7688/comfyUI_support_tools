# Processor 登録簿（Post Process）の設計

[English](../en/processor_registry/README.md)

## 要約

Post Process の処理器（Processor）を名前で登録する Registry と、その上で段階列を実行する純粋ロジックの設計です。判定系（合否を返し、ペイロードを変えない）と変換系（新しいペイロードを返す）を同じ `Processor` 型と同じ `run_pipeline` で扱います。標準 Processor もユーザー定義 Processor も同じ窓口で登録・取得し、Core は特定の標準 Processor を直接参照しません。未登録の処理名は標準へフォールバックせず、エラーにします。

対象の実装は次のとおりです。

- `src/comfyui_support_tools/shared/postprocess_processor_registry.py`（Registry・Processor・段階実行）
- `src/comfyui_support_tools/shared/postprocess_standard_processors.py`（標準 Processor の宣言）
- `tests/test_postprocess_processor_registry.py`（上記の契約を確認するテスト）

画像ピクセルの読み書き、ファイル I/O、外部ライブラリの呼び出しは行いません。

## 目的

- 判定と変換を別の仕組みにせず、段階列の中で自由に並べられるようにする。
- 標準 Processor を後から外しても、Core とユーザー定義 Processor だけで段階実行が成立するようにする。
- 外部依存（検出モデル・画像処理ライブラリ）の有無を、健全性確認（`health_check`）として Registry に報告する。

## 構成

| 要素 | 役割 |
| --- | --- |
| `ProcessPayload` | 段階間で渡す不変の値。寸法（`Size`）、タグ、上流の特徴量（`features`）、メタデータを持つ。ピクセルは持たない。 |
| `Processor` | 処理器の宣言。名前、種別（`judge` / `transform`）、設定スキーマ、`apply`、能力、`health_check` を持つ。標準とユーザー定義で同じ型。 |
| `ProcessorRegistry` | 名前で登録・取得・削除し、一覧（`names`）と健全性（`statuses`）を返す。 |
| `StepSpec` | 段階列の1段（処理名、設定、`stop_on_fail`）。処理の実体は持たず、名前で解決する。 |
| `run_pipeline` | 段階列を Registry 経由で順に実行する。 |

## 判定系と変換系の同一 API

判定系と変換系は、同じ `Processor` 型と同じ `apply` の形（`(payload, 検証済み設定) -> StepOutcome`）を使います。種別ごとの約束は `run_pipeline` が確認します。

| 種別 | 返すもの | 約束 |
| --- | --- | --- |
| 判定系（`judge`） | `verdict`（bool）と理由 | ペイロードを変えてはならない。変えた場合は `ProcessorError`。 |
| 変換系（`transform`） | 新しいペイロードと理由 | `verdict` を返してはならない（`None`）。返した場合は `ProcessorError`。 |

判定系が `False` を返し、その段の `stop_on_fail` が真の場合、段階列はその段で止まり、`stopped_at` に処理名を記録します。

## 標準 Processor の削除後も Core が成立すること

- Core（`postprocess_processor_registry.py`）は、標準 Processor のモジュールを import しません。テストで、この import が無いことを確認します。
- 標準 Processor は `register_standard_processors` で Registry に登録する通常の Processor です。Registry から `unregister` で外しても、Core の動作は変わりません。
- 外した処理名を指定すると `UnknownProcessorError` になります。標準の同名処理へ代替しません。
- 標準を全て外し、ユーザー定義 Processor だけの段階列も実行できることを確認しています。

## ユーザー定義との混在

ユーザー定義 Processor は、標準と同じ `Processor` 型で `register` します。1つの段階列に標準とユーザー定義を混在させられます。

- 同名の処理は登録できません（`ProcessorError`）。標準の名前を上書きするための例外経路は設けません。
- 設定は `settings_schema` の型名（`int` / `float` / `str` / `str_list`）に照らして検証します。未知・欠落・型違いは `ProcessorError` にします。

## 未登録・利用不可の扱い

| 状況 | 扱い | 例外 |
| --- | --- | --- |
| 未登録の処理名を指定した | 標準へフォールバックせず、エラーにする | `UnknownProcessorError` |
| 登録済みだが `health_check` が理由を返した | 実行を拒否し、理由を含める。`statuses` では `healthy=False` と理由を報告する | `UnavailableProcessorError` |
| 設定が契約に合わない | 実行前に拒否する | `ProcessorError` |
| 種別と結果が合わない | 実行を拒否する | `ProcessorError` |

## 標準 Processor の一覧（実装済み）

| 処理名 | 種別 | 設定 | 内容 |
| --- | --- | --- | --- |
| `tag_condition` | 判定 | `required_tags`（str_list） | 必要なタグが全て付いているか |
| `face_count` | 判定 | `min_count`, `max_count`（int） | 上流の `face_count` が範囲内か |
| `quality` | 判定 | `min_score`（float） | 上流の `quality_score` が下限以上か（失敗検出の閾値判定） |
| `similarity` | 判定 | `min_similarity`（float） | 上流の `similarity` が下限以上か |
| `resize_fit` | 変換 | `box_width`, `box_height`（int） | 縦横比を保って箱に収まる寸法にする |
| `crop_cover` | 変換 | `width`, `height`（int） | 目標寸法を覆うように切り抜く |
| `letterbox` | 変換 | `canvas_width`, `canvas_height`（int） | キャンバスに収まるよう余白を付けた寸法にする |
| `metadata_inject` | 変換 | `key`, `value`（str） | メタデータに鍵と値を付与する |

判定系の `quality` と `similarity` は、上流が `features` に入れた数値を見るだけです。スコアの算出は行いません。

## 未実装分（タグ付き一覧）

次の機能は、標準 Processor として未実装です。実装は決定待ちのため、Registry には登録しません。

| 機能 | タグ | 未実装の理由 |
| --- | --- | --- |
| 色補正 | `pending: library-decision` | 画像処理ライブラリの選定が未決。 |
| ぼかし | `pending: library-decision` | 画像処理ライブラリの選定が未決。 |
| 背景 alpha（背景透過） | `pending: library-decision` | 画像処理ライブラリの選定が未決。 |
| 検出器（顔数・失敗検出・類似度の算出） | `pending: detection-model` | 検出モデルの選定が未決。判定系は上流の特徴量だけを見る。 |

これらが決まった後は、同じ `Processor` 型で `register_standard_processors` に追加します。Core の変更は不要です。

## 検証

- `tests/test_postprocess_processor_registry.py` で、判定系と変換系が同じ `run_pipeline` で動くこと、標準の削除後も Core が成立すること、ユーザー定義との混在、`stop_on_fail`、設定検証、種別違反の拒否、利用不可の報告、重複・不正な宣言の拒否、Core が標準を import しないことを確認します。
