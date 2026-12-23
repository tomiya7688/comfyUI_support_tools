# 7-Zip 実行ファイル解決（純粋ロジック）

[English](../en/zipper/seven_zip_resolution.md)

## 要約

Zipper が使う 7-Zip 実行ファイルの候補パスを組み立て、解決順序に従って利用する候補を決める純粋ロジックです。ファイルの存在確認は呼び出し側が関数として注入し、このモジュール自身はファイルシステム・subprocess・GUI に触れません。実装は `shared/zipper/seven_zip_resolver.py` です。

## 候補の組み立て: build_candidates

| 引数 | 意味 |
| --- | --- |
| `custom_path` | ユーザーが指定した実行ファイル。前後の空白を除き、空なら候補にしない |
| `bundled_path` | 同梱版のパス。None なら候補にしない |
| `legacy_system_path` | 既存インストールのパス。方針で許可された場合だけ候補にする |
| `policy` | `SevenZipResolutionPolicy` |

候補の順序は、指定パス・同梱版・既存インストールの順に固定します。

同梱版のパスは `bundled_executable_path(app_dir)` が組み立てます。`app_dir` の直下に `tools/7zip/7z.exe` を連結し、Windows 形式で返します。空白と日本語を保ちます。配布物内の正確な配置と、`7zr.exe` を採用するかどうかは後続段階で確定します。

## 方針: SevenZipResolutionPolicy

| フィールド | 既定値 | 意味 |
| --- | --- | --- |
| `fallback_to_bundled_on_invalid_custom` | false | 指定パスが無効でも同梱版へ進むかどうか。false の場合は停止する |
| `allow_legacy_system_fallback` | false | 移行期間のみ既存インストールを候補に含めるかどうか |

## 解決: resolve_seven_zip

`resolve_seven_zip(candidates, is_available, policy)` は候補を先頭から順に `is_available(path)` で検証します。利用可能な候補が見つかった時点で止めます。

| 状態 | 条件 | 選択候補 | 通知文 |
| --- | --- | --- | --- |
| `resolved` | 利用可能な候補がある | その候補 | 指定パスが無効で別候補へ進んだ場合だけ、無効だった指定パスを含める。それ以外は空 |
| `invalid_custom` | 指定パスが無効で、方針が同梱版への進行を許さない | なし | 無効だった指定パスを含める。同梱版は検証しない |
| `unavailable` | 候補が尽きた | なし | 利用可能な実行ファイルがない旨。指定パスも無効だった場合は、そのパスを含める |

検証結果は `SevenZipCandidateCheck`（候補と利用可否）の順序付きタプルとして `SevenZipResolution.checks` に残します。

## 範囲外

- 同梱バイナリの配置、ダウンロード、置換。
- 外部プロセスの起動、version の取得（version/path/status の表示用データは後続で追加する）。
- Zipper UI、Global Settings からの指定パス設定。UI から直接パスを探索しない。
- PyInstaller onedir への同梱、THIRD_PARTY_NOTICES と license 文書の追加。
- ユーザー指定 7-Zip の自動更新、ネットワークからの取得。
- 他の archive backend の統一。

## 関連

- 親ページ: [Zipper（7-Zip 同梱と実行ファイル解決）](README.md)
- テスト: `tests/test_zipper_seven_zip_resolver.py`
