# 処理設定契約（GUI状態との分離）— #2

[English](../en/settings_contract.md)

## 要約

各タブのGUI状態（Tk変数）と、処理に渡す設定値を分けます。処理に渡す設定は、Tkinterを使わない不変の設定オブジェクト（frozen dataclass）として `shared/contracts/<タブ>_settings.py` に置きます。タブは `settings()` でTk変数から設定オブジェクトを作り、`run()` は開始時にそのスナップショットを使います。プリセットの保存キーと順序は従来と同じに保ちます。

## 構成

| 部品 | 場所 | 役割 |
| --- | --- | --- |
| 設定契約 | `shared/contracts/<タブ>_settings.py` | frozen dataclass。`from_preset(values, current)` と `to_preset()` を持つ |
| 生成系の機能設定 | `shared/contracts/feature_settings.py` | 安定した機能ID（例: `generation.random_image`）と値の組 |
| 実行単位のオプション | `shared/contracts/feature_option.py` | `FeatureOption` と解決順序（実行ごと > アプリ > 全体 > 既定値OFF） |
| プリセット保存 | `scripts/widgets/preset_store.py` | `schema_version` を先頭キーに書く。無版の旧プリセットも読む |
| 純粋処理 | `scripts/backend/` | Tkinter・I/Oを持たない処理。タブから呼ぶ |

## 規則

- `from_preset` は、欠けたキーと型の合わないキーを `current` の値のまま残します。
- `to_preset` は従来の保存キーと型をそのまま返します。キー名の変更は行いません。
- プリセットの `schema_version` は現在 `1` です。未来の版と不正な値（真偽値、整数でない値、0以下）は読込を拒否します。
- プリセット名は保存と読込で同じ正規化を使い、保存先の外へ出る名前は拒否します。
- タブはTk変数を入力欄の表示にだけ使い、処理の判断には設定オブジェクトを使います。
- 検証・コマンド組立・結果の解析は `scripts/backend/` の純粋関数にします（例: `touka_run_plan.py`、`touka_reference_suggestion.py`、`touka_ranking.py`）。

## 対応状況

- 処理設定契約を持つタブ: 静的仕様、重複行削除、タグ削除、ZIPPER、タグ置換、タグ分割、タグ→プロンプト、ワイルドカード検査、ブレース検査、YouTube取得、WebP変換、Ollamaプロンプト、FFmpeg修復、フレーム抽出、動画→テキスト、テキスト結合、フラットファイルコピー、動画再エンコード、ドキュメント監査、ランダム行抽出、本文プロンプト、フォルダタグ、東華エンハンサー（設定・検証・コマンド組立まで）、ランダム画像、ランダム画像(img2img)、プロンプト生成、起動（start_webui）。
- 起動設定契約あり: `start_webui`（起動引数の解析と起動コマンドの組立は `scripts/backend/start_webui_launch.py`。プロセス起動と停止は従来どおりbackend側）。
- 東華エンハンサーの自動対象検出は、範囲と対象物プリセットの判定を `touka_auto_object.py` へ移しました。OpenCVの読込と検出は従来どおりタブ側です。
- 東華エンハンサーのプレビュー範囲の計算（初期値、確定値、代表区間、スコア、ROIの画素範囲）は `touka_preview_range.py` へ移しました。動画の読込、Tkダイアログ、表示はタブ側です。
- 東華エンハンサーの動画探索は `find_input_video` に一本化しました。
- 東華エンハンサーの手動ROI選択は、ドラッグ矩形から比率ROIを作る計算を `touka_preview_range.py`（`roi_from_drag`）へ移しました。画面の描画と入力はタブ側です。
- 未対応: 実機でのGUI確認（サンドボックスでは不可）。
- ランダム画像の3つの任意機能（NudeNetモザイク、プロンプト補正、失敗画像の隔離）は、`scripts/backend/random_image_options.py` の `resolve_random_image_options` で解決します。解決順は実行単位の上書き（`feature_overrides`）、アプリ単位の上書き（`application_overrides`）、保存済みの値（既存のフラットなpresetキー）、既定値（すべてオフ）です。生成器は設定を適用する時にこの結果を使います。保存済みのキーは変えていません。
- まだ接続していないもの: hires fixは別の経路で処理されるため対象外です。GUI・CLI側から実行単位の上書きを渡す経路は未実装で、現時点では上書きを設定する呼び出し元はありません。上書きを設定するGUI・CLIの経路と、CLIの `--enable-*` 露出は今後の作業です。
- ランダム画像のプロンプト補正チェックは、起動時に生成器の設定値を読むようになりました。

## 注意

- 処理開始時にスナップショットを取るため、実行中にTk変数を変えても実行中の処理には反映されません。
- Tk変数の初期値は従来のまま変えません。設定ファイル由来の既定値（出力先など）は契約の既定値では空文字にしています。
- GUIでの動作確認（ボタン、プリセットの保存と読込、実行）はCI・サンドボックスでは行えません。移行したタブは実機で確認してください。
