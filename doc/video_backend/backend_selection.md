# 動画バックエンドの方式選択と解決（純粋ロジック）

[English](../en/video_backend/backend_selection.md)

## 要約

動画処理を Built-in libav / Bundled FFmpeg CLI / External FFmpeg CLI の3方式で差し替えるための、方式選択と解決の純粋ロジックです。候補の列挙、優先順位、利用可否の判定結果の型、解決を扱います。ファイル探索、外部プロセス起動、libav の読み込みは行わず、ファイルの存在確認は注入された関数で行います。実装は `shared/video_backend/backend_selection.py` です。親Issueは #228 で、本ページは第1段階の範囲です。

## 方式と優先順位

| 方式 | 値 | 優先順位（auto時） |
| --- | --- | --- |
| Built-in libav | `built_in_libav` | 1 |
| Bundled FFmpeg CLI | `bundled_cli` | 2 |
| External FFmpeg CLI（ユーザー指定） | `external_cli` | 3 |

利用者が選ぶ方式は `auto` または個別の方式です。`auto` は優先順位どおりに候補を試し、最初に要求機能を満たしたものを採用します。個別指定は他の方式へフォールバックせず、利用できなければ失敗します（指定を黙って別方式へ変えないため）。

## 機能（capability）

`probe`（メタデータ取得）、`frame_extract`（単一フレーム抽出）、`reencode`（再エンコード）、`remux_repair`（remux・修復）。Built-in は第1段階では probe と frame_extract を想定し、対象外の機能は CLI へ回します。

## 処理の流れ

1. `enumerate_backend_candidates` が、同梱ディレクトリと外部指定パスから、優先順位どおりの候補を作る（ファイルには触れない）。
2. 呼び出し側が種類ごとの判定 `Availability` を作る。
   - CLI は `evaluate_cli_candidate` が注入された `exists` で ffmpeg / ffprobe の存在を確かめる。
   - Built-in は `evaluate_builtin_candidate` が読み込み成否を変換する。
3. `resolve_backend` が方式と要求機能に従って採用先を決める。判定の無い種類は「未評価」として不採用にする。
4. `BackendResolution.require_kind()` は採用先の種類を返す。無ければ `BackendUnavailableError` を送出し、各候補の不採用理由を一覧にする。

## 第1段階の範囲と後続

- 範囲: 候補の列挙、優先順位、利用可否の判定結果の型、解決、単体テスト。
- 後続: 実際のファイル探索と存在確認の配線、ffmpeg/ffprobe のバージョン・health・capabilities の取得、libav の実読み込み、VideoCapability と各 Backend 実装、代表機能（Screenshot from Movie、Video Reencoder、FFmpeg Repair、Touka）の移行、GUI からの直接 ffmpeg 探索の除去、設定 UI、PyInstaller onedir 同梱、ライセンス情報の管理。

## 関連

- 親Issue: #228 FFmpeg 依存を Built-in libav + Bundled CLI + External CLI の 3 方式へ再設計する
- #227 外部アプリ依存機能の Built-in 実装と External Adapter 方式への移行
- #439 Video Frame Analysis Normalization（判定結果の共通 contract は後続で接続）
