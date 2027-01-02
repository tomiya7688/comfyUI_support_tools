# 共通設計・製品方針

[English](../en/creative/foundation.md)

状態: 設計提案（実装済みを意味しません）。最終確認: 2026-12-31。関連Issue: [#748](https://github.com/tomiya7688/comfyUI_support_tools/issues/748)、[#778](https://github.com/tomiya7688/comfyUI_support_tools/issues/778)、[#779](https://github.com/tomiya7688/comfyUI_support_tools/issues/779)、[#780](https://github.com/tomiya7688/comfyUI_support_tools/issues/780)、[#787](https://github.com/tomiya7688/comfyUI_support_tools/issues/787)、[#788](https://github.com/tomiya7688/comfyUI_support_tools/issues/788)、[#789](https://github.com/tomiya7688/comfyUI_support_tools/issues/789)、[#794](https://github.com/tomiya7688/comfyUI_support_tools/issues/794)、[#815](https://github.com/tomiya7688/comfyUI_support_tools/issues/815)。

## #748 [P1/DIST] Standalone Distribution: 統合アプリと機能別独立アプリの正式配布

統合版を維持しつつ機能別アプリを独立配布する。現行entrypoint/packaging/CIを棚卸しし、共通coreと機能モジュールを共有、アプリ別manifest・依存関係・起動点・設定/データ互換・バージョン・更新経路を定義。TRPG (#743–#747) と設定編集 (#740–#742) をGPU/ComfyUI/LLM不要の軽量配布候補とし、画像生成等は任意連携。全機能の配布可否を一覧化し段階移行。既存配布を壊さず、OS別ビルド・署名/attestation (#429)・SBOM・ライセンス・クリーン環境起動・統合版とのデータ往復をCIで検証。インストーラ/portable/CLIは対応可能な機能ごとに選択。

### Implementation refinement / 実装準備追記

配布inventoryにapp_id/entrypoints GUI・CLI/runtime deps/optional capabilities/platform/build target/licenseを記録。共通ライブラリは版固定して各配布物へ含め、他アプリのインストールを要求しない。初期は既存の軽量機能1件で独立GUI/CLIと統合版のデータ往復を実証。GPU機能は別依存群。CIはclean build→単独起動→CLI JSON smoke→未導入統合GUI→署名gate #429。更新失敗時の旧版維持、設定移行のバックアップ、配布物別SBOM。実際の対象OS/現行build構成を先に調査。

## #778 [P1/INTEGRATION] Creative Integration Core: 外部制作ソフト共通SDK・API・アダプター基盤

#748 #750 #758 #760 #759 #773 #776 #777 #62 #227 #309 と連携。既存API/CLI/外部アプリ実装を棚卸しし重複回避。GUI/CLI/MCP/SDKで共通の型付きcapability registry、入力出力schema、ジョブID、進捗、キャンセル、成果物、権限、エラー、バージョン、機能検出を共有。Python/TypeScript SDKとローカルAPI候補。localhost既定、認証、パス制限、外部送信承認、GPU予算、原本保護、契約テスト、サンプル、個別配布。

### Implementation refinement / 実装準備追記

契約案: CapabilityDescriptor(id, contract_version, input_schema, output_schema, execution_mode, permissions, availability)、Invocation(request_id, capability_id, arguments, project_ref)、Result(request_id, status, artifacts, error)。既存#317/#221/#435/#440/#441を先に照合し型を再利用。独立アプリは自身の契約を公開し統合側adapterが変換する。registryはdescriptor/factoryのみ、内部importなし。最初の縦切りは既存の非破壊ファイル処理1機能とfake外部CLIをGUI/CLIから同じ契約で呼ぶ。版不一致、欠損、timeout、不正JSON、権限拒否、差替を契約試験。SDK/HTTPはこの契約確定後。

## #779 [P1/CLI] Creative Tools CLI: 全機能の段階的CLI公開

#748 #435 #440 #441 #750 #776 と共通基盤連携。画像/小説/漫画/キャラ/世界観/3D/TRPG/動画音声/ファイル処理/モデル管理を段階公開。help、機能一覧、JSON入出力、stdin、終了コード、非対話、進捗stderr、ジョブ状態/取消、dry-run、設定、秘密情報保護、原本非上書き、明示的な外部送信・ダウンロード・変更承認。GUIと同一処理、CI/個別配布、OS別テスト。

### Implementation refinement / 実装準備追記

#317をCLI入口の正本とし二重CLI基盤を作らない。個別アプリのCLIは独立起動可能。統合CLIはcapability discoveryとadapter dispatch。JSONモードはstdout単一JSON、stderrログ、stdinは明示指定時のみ、非TTYで対話しない。終了コード案0成功/2入力不正/3利用不可/4実行失敗/5取消/6権限拒否（既存互換を優先して確定）。dry-runは書込・外部送信なし。パス空白/日本語、壊れたJSON、未導入、取消、GUI同等出力をテスト。

## #780 [P1/MCP] Creative Tools MCP Server: 創作機能のMCP公開とエージェント連携

#750 #758 #760 #776 #777 と共通基盤/CLI連携。MCP tools/resources/promptsを用途別に公開、stdioを初期候補、必要に応じ公式仕様準拠HTTP。機能一覧、schema、ジョブ状態/取消、成果物URI、キャラ/世界観の読み取り、生成/編集を段階対応。読み取りと書き込み権限分離、許可ディレクトリ、外部送信/費用/ダウンロード/破壊的操作の承認、任意シェル実行禁止、秘密情報保護、非信頼データを命令扱いしない。Codex/Claude/Gemini/Qwen等の対応クライアントで公式仕様確認と実接続テスト。CLI/GUIとの契約一致。

### Implementation refinement / 実装準備追記

初期縦切りはstdioでcapability一覧、読み取り専用1機能、非破壊生成1機能、job status/cancel。#778のschemaからtool定義を生成し独自domain処理なし。resourcesは許可ルート内の公開成果物のみ、URIを正規化しsymlink/ルート外を拒否。外部送信や費用は事前承認の範囲を照合、非対話で承認不能なら拒否。プロトコル版・SDKは実装時公式確認。fake clientで初期化/list/call/error/cancel、実クライアントで接続確認。

## #787 [P1/PROJECT] Creative Project Format: 独自拡張子・公開スキーマ・可読プロジェクト共通基盤

#754 #455 #740 #748 #778 #779 #780 と連携。既存保存形式を棚卸しし移行互換を確保。仮拡張子 .cstproj/.cstnovel/.cstchar/.cstworld/.cstplot/.cstchat/.csttrpg/.cstimage/.cstmanga/.cst3d/.cstvn/.cstgame/.cstvideo/.cstpreset/.cstworkflow。UTF-8 JSON manifest、format/type/schema_version/project_id、相対パス、安定ID、本文TXT/MD、設定JSON/TOML、一覧CSV、標準画像/3D形式。公開JSON Schema・仕様・サンプル、未知フィールド保持、バージョン移行、外部編集検知、原子的保存/バックアップ/復旧、秘密情報除外、パストラバーサル対策、Git差分容易性、GUI/CLI/MCP/個別アプリ共通。拡張子は衝突調査後確定。

## #788 [P2/PROJECT] Project Workspace & Portable Exchange: プロジェクト管理・関連付け・可搬パッケージ

#754 #748 #778 と連携。新規/開く/最近使った/複製/テンプレート/サブプロジェクト/素材参照/検索/不足検査、拡張子別アイコンとOSファイル関連付け、統合/個別アプリ起動、相対パスで移動可能なフォルダ型を基本にZIP交換パッケージも検討。外部編集の差分検知、参照切れ修復、Git互換、履歴とキャッシュ分離、秘密/巨大モデル除外、エクスポート範囲確認、ZIP展開安全性、OS別往復テスト。

## #789 [P1/ARCH] Loose Coupling & Standalone App Independence: 統合GUIと個別アプリの依存分離

作者指定の基本設計。#748 #778 #779 #780 #787 #788 #62 #227 と連携。現行コードの起動経路・import・固定パス・依存関係・Nuno等外部/個別アプリ参照を棚卸しし、実際の問題を再現して段階修正する。各個別アプリは独立GUI/CLI、独立起動・配布・設定・依存関係を持ち、統合GUIなしで利用可能。統合GUIは個別アプリが一切ない状態でも起動し、未導入/移動/異常終了/非互換は該当機能のみ利用不可とする。CLIを基本の連携境界とし、公開された型付きJSON契約・capability/version discovery・終了コード・ジョブ状態/取消・成果物参照を用いる。PATH/登録済みパス/明示選択等で検出し固定配置を要求しない。個別GUIは別ウィンドウ・別プロセスでよい。埋め込みは任意で必須にしない。個別アプリ同士の内部importや起動時の必須依存を避け、共通ライブラリは明示的にバージョン管理された任意の共有契約とする。MCP/SDKはCLIと同一機能契約を利用し、GUI依存なし。公開プロジェクト形式でデータ交換。起動時に重い依存やGPUを要求しない。無断インストール禁止。受入: 全個別アプリなしで統合GUI起動、Nunoなし、Novelなし、任意パス/移動、個別GUI/CLI単独起動、片方のクラッシュ/更新/削除、非互換CLI、空環境で個別配布のCIスモークテスト。既存の実装状況は未監査であり問題箇所を断定しない。

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

共通方針: #815。

## #794 [P1/INTEGRATION] AI Software Knowledge Kit: 外部ソフト向け仕様解説・Agent Skills共通基盤

作者要望。#778 #779 #780 #789 #776 と連携。外部ソフトの仕様探索を毎回繰り返さないため、SKILL.md、manifest.json、用途別Markdown、API/CLI契約、環境構築、操作例、エラー対処、テスト、sources.jsonを公開可読形式で整備。ソフト/版/OS/用途別索引、必要部分のみ読み込み、公式資料URL・取得日・対応版・ライセンス・検証状態・更新差分を記録。公式文書の無断転載を避け独自解説と許諾済み例を用いる。インストール済み版検出、非互換/未確認の明示、古い仕様時の公式資料再確認。Codex/Claude Code/Gemini CLI/Qwen Code等へ公式対応形式で渡す、MCP resources/CLI検索、オフライン利用、独立配布、外部アプリ必須依存なし。サンプルの実行検証、版違いテスト、探索回数/トークン/成功率比較。

## #815 [P1/POLICY] 自製アプリの寛容ライセンス依存方針と外部連携のライセンス分離

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

### Acceptance
#233 #252 #429 #748 #789 #803 #805 #806 #812 #813 #814 と整合。依存採用前に組込/外部連携/同梱/素材の区分、SPDX、義務、将来の製品化制約を記録し、未確認は採用保留。CIで依存inventory差分を検査。法的判断が不明な場合は作者確認。

