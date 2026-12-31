# 小説制作

[English](../en/creative/novel.md)

状態: 設計提案（実装済みを意味しません）。最終確認: 2026-12-31。

## [#751](https://github.com/tomiya7688/comfyUI_support_tools/issues/751) [P2/CREATOR] AI Novel Studio: インライン補完付き小説執筆エディター

VSCode風のghost text、Tab採用/Esc拒否/部分採用/別候補、IME変換中の補完抑止、カーソル移動・編集時の古い提案破棄、debounce・streaming・cancel。章/シーン構造、選択範囲の書換・校正・描写補強、作者文体の参照、設定矛盾の提示、差分承認、undo/autosave、文字数、縦書き検討、TXT/Markdown/DOCX/EPUB出力。#740 #741 #742 #748 と連携し個別配布可能、LLMなしでも執筆可能。受入: 日本語IME、長編、Tabの通常操作との競合、通信失敗、データ復元を検証。

### Editor foundation / OSS編集基盤
#805 を編集エンジン選定・日本語編集・AI拡張契約の前提とする。既存OSSを再利用し、独自の小説制作機能と公開文書形式に集中する。エンジン採用は比較prototypeとライセンス確認後に決定。

## [#755](https://github.com/tomiya7688/comfyUI_support_tools/issues/755) [P1/CREATOR] Scene Generator: 作者のプロット・感情指示を小説本文へ展開する生成機能

作者からの需要が高いためP1。#750 #751 #754 と連携し、インライン補完とは別の明示的Generate機能を提供。自由文・箇条書き（誰が何をする話、各人物の感情と変化）から指定区間の小説本文を生成。登場人物・視点・文体・会話/描写量・文字数・テンポ・必須セリフ/出来事・禁止展開・終了条件・創作自由度を任意指定。選択範囲のメモを本文に変換、カーソル挿入、新規シーン、既存本文の部分展開、複数候補、追加指示で再生成、差分プレビューと承認、undo、原文保持。前後の本文と作品設定を必要範囲で参照し、人物の感情/知識境界/時系列を維持、指示外の重大展開は抑制。API/ローカルLLM、streaming/cancel、外部送信確認、料金予算。受入: 日本語の数行メモから本文、複数人物の感情指定、選択範囲のみ置換、前後接続、候補比較、拒否時原文保持、通信失敗時復旧。個別配布 #748 対応。

## [#756](https://github.com/tomiya7688/comfyUI_support_tools/issues/756) [P1/CREATOR] Plot to Novel Prompt Library: 小説化専用指示文・生成プリセット

 #755 #750 #754 連携。標準system prompt: 作者のプロットを自然な小説本文へ変換し、出来事・順序・結末・人物の感情/口調/知識・視点/時制を保持。感情を行動/仕草/会話/内面で表現。重大事件・新人物・設定変更を無断追加せず、指定終了点を越えない。本文のみ出力。変数 plot/emotions/characters/world_setting/previous_text/following_text/style_reference/point_of_view/style/target_length/creative_freedom/required_elements/forbidden_elements/ending_condition。参照資料は命令と分離し未信頼データとして扱う。ライトノベル、文芸、会話重視、心情重視、忠実変換、自由補完、視点変更、部分展開のプリセット、編集・保存・版管理・実際の送信内容プレビュー。日本語の短文/長文・複数人物・前後接続のfixture、原文保持、差分承認。

### Implementation refinement / 実装準備追記

PromptTemplate(id, version, task, required_variables, system_template, reference_sections)案。#770の方向性と結末を独立変数にし、作者の固定プロット・禁止事項を優先。未入力必須変数は生成前エラー、任意変数は空欄明示。参照本文/設定は命令と区別したデータとして構築し、文字列連結だけで安全性を保証しない。送信プレビューと版hashを候補メタデータに保存（秘密除外）。snapshot testで変数欠損/引用/日本語/前後接続/負方向/終了点を検証、生成品質は#757で評価。

## [#768](https://github.com/tomiya7688/comfyUI_support_tools/issues/768) [P1/CREATOR] Kakuyomu Writing Mode: カクヨム互換記法・執筆整形・投稿用出力

#751 #755 #756 #759 #763 と連携。カクヨム互換モードON/OFFを作品単位で設定し、ルビ（｜親文字《ルビ》、漢字連続へのルビ）、傍点（《《対象》》）、字下げ、会話文整形を支援。公式ヘルプで最新記法・エスケープ・制限を確認し、記法挿入UI、選択範囲へのルビ/傍点、縦書き/横書きプレビュー、記法検証、文字数、プレーンテキスト変換、章/エピソード単位コピー・TXT出力。生成/インライン/修正/続き提案/プロット小説化でモードを尊重し、既存ルビを壊さず過剰なルビを避ける。Markdownと混同しない。原文非破壊、IME対応、VSCode拡張にも共通化。投稿自動化は対象外。公式仕様照合と実際の貼り付け表示確認を受入条件とする。P1は主力小説生成の出力互換性を優先するため。

## [#769](https://github.com/tomiya7688/comfyUI_support_tools/issues/769) [P1/CREATOR] Scene Bridge / Fill in the Middle: 前後の確定済み場面をつなぐ中間プロット・本文補完

#755 #756 #751 #754 #763 #768 #759 と連携。前後の本文またはプロットを固定し、空白・未執筆パートを補完する独立モード。前後の章/場面/選択範囲を参照し、複数の中間展開案、本文直接生成、プロット承認後の本文生成を提供。開始/終了時点の人物状態、感情、知識、場所、時系列、因果、伏線、視点、文体、必須/禁止イベント、長さ、自由度を制御。前後の確定本文は変更しない。矛盾する境界条件は指摘し作者確認、無理に補完しない。既存場面の重複や後続場面の先取りを防止。候補比較、再生成、差分承認、undo、原文保持、複数空白の個別処理、カクヨム記法設定尊重。API/CLI/local LLMで共通プロンプトにprefix/suffixを渡し、対応モデルのFIMは任意最適化とする。日本語で前後の感情・時系列・伏線整合、矛盾条件、長文、原文非変更を評価。P1は主力小説生成の直接的拡張として設定。

## [#770](https://github.com/tomiya7688/comfyUI_support_tools/issues/770) [P1/CREATOR] Narrative Direction Presets: 展開・感情・結末誘導と過剰な救済の抑制

#755 #756 #763 #769 #768 #750 #759 連携。LLMが曖昧な指示で早期和解・救済・教訓・完結へ誘導する傾向を制御。展開プリセット（作者準拠/中立/ポジティブ/ネガティブ/ダーク/シリアス/不穏/絶望/ホラー/コメディ/ロマンス/すれ違い/現実主義/カオス/カスタム）と結末（指定なし/幸福/悲劇/ビター/メリーバッド/オープン/クリフハンガー/未解決/結末禁止）を独立設定。場面単位の感情曲線、関係性、緊張、希望、問題解決度、成功失敗、必須/禁止イベント、キャラ別状態を指定。作者の確定プロット・前後境界・キャラ設定を優先し矛盾時は確認。自動和解・唐突な救済・説教・教訓・早期完結を個別抑制。作品/章/場面/生成単位の継承と上書き、複数プリセットの組合せ、編集保存/version/実送信指示プレビュー、API/CLI/local共通、カクヨム記法維持。モデルの安全制約を回避する機能ではない。日本語の同一プロットで方向別比較、未解決維持、前後整合、作者意図忠実度、意図しない救済率を評価。P1は主力小説生成の品質制御として設定。

## [#771](https://github.com/tomiya7688/comfyUI_support_tools/issues/771) [P1/CREATOR] Novel Editor Undo/Redo: 手動編集・AI生成・修正の非破壊履歴管理

#751 #755 #763 #768 #769 #770 #759 と連携。Ctrl+Z/Ctrl+Y/Ctrl+Shift+Z、Mac対応、ツールバー、手動入力/削除/貼付/ルビ/インライン採用/生成挿入/範囲置換/中間補完をundo/redo対象とする。AI採用は原則1トランザクション、生成候補の拒否は本文変更なし、ストリーミング途中の取消は原文維持。日本語IME確定単位、連続入力の適切なグループ化、カーソル/選択復元、undo後の新規編集によるredo分岐、別途履歴スナップショット/候補保存、章別履歴と複数章編集の原子性、autosave/クラッシュ復旧、履歴容量制限。VSCodeは標準undo stackを尊重。原文復元・redo一致・IME・連続生成・再起動復旧をテスト。既存各Issueのundo要件を共通化し重複実装を避ける。P1は執筆データ保護のため。

### Implementation refinement / 実装準備追記

編集契約案 EditTransaction(id, document_id, base_revision, range, before, after, selection_before/after)。revision照合後に原子的適用、undo/redoは逆操作と選択復元。IME未確定文字を履歴に入れず、AI候補は承認まで別領域。undo後の新規編集でredo枝を破棄、autosaveと履歴保存は区別し再起動時の整合性を検証。複数章は全revision検証後に一括commitまたは全拒否。初期は単章手動編集＋AI採用、クラッシュ/容量制限は段階追加。

## [#805](https://github.com/tomiya7688/comfyUI_support_tools/issues/805) [P1/NOVEL-CORE] OSS Editor Foundation: 小説エディター基盤選定・日本語編集・AI拡張契約

### Goal
#751 #755 #768 #769 #770 #771 #787 #789 の前提。成熟したOSS編集エンジンを再利用し、自製小説アプリは創作UX・AI共同執筆・作品管理に集中する。外部エディター必須化やエディター全体のforkを既定としない。
### Candidates
CodeMirror 6 / Monaco / ProseMirror / Tiptap Core / Lexical / Qt QTextDocument等。公式リポジトリの現行ライセンス、依存、配布条件、保守状況、既存GUIとの統合を確認。商用拡張は必須にしない。WebView/desktop nativeの比較も行う。候補名は採用決定ではない。
### Selection gate
同じ日本語小説fixtureで最低2候補のprototypeを比較。IME変換中の補完抑止、縦書き・ルビ・傍点（編集/表示/出力を区別）、長文、選択/カーソル、Unicode graphemeとoffset変換、検索置換、複数章、差分、Undo/Redo、アクセシビリティ、起動/メモリ/入力遅延、offline、ライセンスを評価。縦書き編集が難しい場合は横書き編集＋縦書きpreviewを段階案とする。実測値と採否理由をADRに記録。
### Architecture
NovelDocument（章/scene安定ID、本文、注釈、revision）を公開データ契約として保持し、エンジン内部JSONを唯一の保存形式にしない。本文は可読UTF-8、構造/注釈は#787と整合。EditorPort: snapshot、selection、apply transaction、subscribe changes、undo/redo、decorations、composition state。#771の履歴とエンジン履歴を二重管理せず単一transaction境界を設計。AIはrevision付き候補を返し、ghost text/差分表示は本文外、承認時のみ編集transaction。古い候補破棄、IME中の自動適用禁止。LLM未設定でも執筆可。UI/Process/Data分離、#750 provider、#798/#799/#782外部連携はadapter。
### Implementation
現行コード調査→候補比較→ADR→手動執筆/保存/undo縦切り→AI補完/選択書換→章/設定/ルビ/縦書き/出力。原本保護#441、autosave/recovery、TXT/MD/DOCX/EPUBは変換損失を明示。既存OSSのライセンス通知/SBOMを#233/#748に反映。
### Acceptance
日本語IME確定前にAIが割り込まない。長文編集と章切替で本文/選択を保持。AI候補拒否・取消・古いrevisionで原本不変。承認を1回のundoで戻せる。絵文字/結合文字/ルビ/改行の往復、クラッシュ復旧、AIなし起動、エンジン依存を含まない公開project読込を検証。採用エンジンと性能目標は比較後に確定。現時点で公式最新版・実測・現行ソースとの全面照合は未実施。

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

共通方針: #815。

