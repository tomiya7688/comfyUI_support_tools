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
- 未対応: 東華エンハンサーのプレビュー範囲の処理部分と手動ROI選択（OpenCV・Tkの画面操作を含むため別作業）。
- `FeatureOption` の解決関数は用意済みですが、まだGUI/CLIの処理には接続していません。

## 注意

- 処理開始時にスナップショットを取るため、実行中にTk変数を変えても実行中の処理には反映されません。
- Tk変数の初期値は従来のまま変えません。設定ファイル由来の既定値（出力先など）は契約の既定値では空文字にしています。
- GUIでの動作確認（ボタン、プリセットの保存と読込、実行）はCI・サンドボックスでは行えません。移行したタブは実機で確認してください。
