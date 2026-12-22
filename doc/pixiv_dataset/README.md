# Pixiv Dataset Downloader（ユーザー自身がアクセス可能な作品をdataset化する）

[English](../en/pixiv_dataset/README.md)

## 要約

ユーザー自身がアクセス可能なPixiv作品を、ローカルのdatasetとして整理するための親ページです。作品metadata・出典情報（provenance）・権限フラグ・保存先の計画・完全一致による重複グループ化を、外部通信を伴わない純粋ロジックとして実装しました。PixivPy3による認証・検索・ダウンロード、UI、Job Queue連携は後続段階に残します。権限（学習・再配布）は推測せず、既定を `unknown` として保持します。

- 関連Issue: [#368](https://github.com/tomiya7688/comfyUI_support_tools/issues/368)
- 関連: #356 Dataset Curator / Caption Planner、#55 LoRA Generator、#225 UPD

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 作品metadata・provenance・権限フラグのモデル、保存先とファイル名の計画、sha256完全一致の重複グループ化（純粋ロジック） | 本PR |
| 2 | PixivSourceAdapter（PixivPy3）、認証・health check、refresh token の安全な保存 | 後続 |
| 3 | tag / creator / bookmark / ranking の取得、ugoira の原データ・変換結果の扱い | 後続 |
| 4 | ダウンロード本体、rate limit・retry・backoff・resume、Job Queue 連携 | 後続 |
| 5 | near-duplicate（知覚ハッシュ・埋め込み類似度）、local quality filter | 後続 |
| 6 | QueryPreset 保存、#356 Dataset Curator への handoff、UI、CLI | 後続 |

## 段階1の成果物

- 作品metadata（`PixivWorkMetadata`）: 作品ID・投稿者・種別・ページ数・タグ（原文）・日時・閲覧制限などを保持し、数字のID・既知の種別・ページ数の範囲を検証します。認証情報は含めません。
- 出典情報（`SourceProvenance`）: 作品ID・投稿者・参照URL・学習/再配布の許諾状態を保持します。許諾状態は `unknown` / `allowed` / `disallowed` / `user-reviewed` のいずれかで、既定は `unknown` です。
- 保存先の計画（`plan_work_layout`）: `works/<work_id>/images/<work_id>_p<NNNN>.<ext>` のように、作品IDとページ番号だけでパスを決めます。タイトルや投稿者名はパスに入れません。
- 重複グループ化（`group_exact_duplicates`）: 呼び出し側が与えた (キー, sha256) の組から、同一内容の画像グループを返します。自動削除は行わず、#356 へ渡す情報として扱います。

## 設計方針

- 外部通信・PixivPy3 呼び出し・実ファイルの書き込みを、本段階のロジックに含めません。
- 権限は推測で `allowed` にせず、不明は `unknown` として保持します。自動再配布は対象外です。
- 出力順は入力順に依存させず、決定的に並べます。
- Pixiv 固有のAPI処理は後続段階の Adapter に閉じ込め、UI と Dataset Curator は API 詳細に依存させない方針です。

## 未確認・後続へ残した項目

- ugoira の保存形式（原データとフレーム・変換結果の分離）は段階3で決めます。本段階の保存先計画は画像ページのみを対象にします。
- near-duplicate 検出、rate limit、retry、resume、QueryPreset、Job Queue 連携、UI、CLI は未実装です。
- 実Pixivへの接続・実画像のダウンロードによる確認は未確認です。本段階のテストはネットワークと実ファイルを使いません。

## 実装とテスト

- 実装: `src/comfyui_support_tools/shared/pixiv_dataset/`（`models.py` / `layout.py` / `dedupe.py`）
- テスト: `tests/test_pixiv_dataset_planner.py`
