# 音楽制作

[English](../en/creative/audio.md)

状態: 設計提案。最終確認: 2026-12-31。

## [#806](https://github.com/tomiya7688/comfyUI_support_tools/issues/806) [P1/CREATOR] AI Music & Audio Studio: 音楽・BGM・効果音の統合制作基盤

### Goal / Design / Acceptance
作者方針: 音楽生成/BGM/効果音/簡単なリズムミニゲーム用素材/楽曲を制作し他の創作機能と連携する。独立GUI/CLI、AIなしでも基本編集可能。#778 #789 #787 #435 #440 #441 #748 #792 #800 #801 #802 #776 #777 と連携。既存OSS音声編集/DSP/MIDI/再生基盤を比較し再利用、ライセンス/配布/性能をADRに記録。AudioProject/Track/Clip/Asset/TempoMap/Markerの公開schema、非破壊編集、波形、trim/fade/gain/mix、undo、autosave、WAV/FLAC/OGG/MP3/MIDIは対応能力とcodec条件を確認。AI providerは任意adapter、モデル/商用利用条件/外部送信/費用を確認。初期はWAV素材2本の配置・編集・書出し→生成候補承認→各子機能。sample rate/bit depth/channel/時間単位を明示、原本保護、欠損・取消・クリッピング・再読込・AIなし起動を検証。DAW全面再実装は初期対象外。

現時点でモデル・OSS・外部APIの最新仕様、実機性能、利用条件は未検証。実装前に調査する。

### Foundation / 作者方針追記
#812 OSSベース自製DAW、#813 OSSベース自製楽譜制作、#814 フリーソフト連携を音楽制作の基盤として位置付ける。#806の初期DAW全面再実装対象外は段階的な実装範囲の制限であり、自製DAWの長期目標を否定しない。共通音楽データ契約・素材ID・tempo mapを共有し、独立起動を維持する。

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

共通方針: #815。

## [#807](https://github.com/tomiya7688/comfyUI_support_tools/issues/807) [P2/AUDIO] BGM & Adaptive Music Generator: 場面別BGM・ループ・ゲーム用差分

### Goal / Design / Acceptance
Music Studioの子機能。場面/感情/ジャンル/楽器/BPM/拍子/尺/強度/loopを指定、候補比較、intro/loop/outro、通常/戦闘/危機等の差分、可能なモデルではstem出力。小説/絵コンテ/ゲームsceneからbriefを生成し作者承認。ループ境界sample位置、クリックノイズ、音量、同期、尺を検証。ゲームengine向け素材と公開manifestを出力。AIモデルの対応・ライセンスは事前確認。

現時点でモデル・OSS・外部APIの最新仕様、実機性能、利用条件は未検証。実装前に調査する。

## [#808](https://github.com/tomiya7688/comfyUI_support_tools/issues/808) [P2/AUDIO] Sound Effect Studio: 効果音・環境音・UI音の生成と加工

### Goal / Design / Acceptance
Music Studioの子機能。足音/環境/魔法/攻撃/UI/通知/判定音等を文章・映像・イベントrefから生成または合成。長さ/強度/材質/距離/variation、trim/fade/normalize/loop、batch、素材タグ。ゲーム・動画・絵コンテのevent IDと紐付け。短音の頭切れ、無音、clip、loop、重複、原本保持を検証。音源利用許諾を記録。

現時点でモデル・OSS・外部APIの最新仕様、実機性能、利用条件は未検証。実装前に調査する。

## [#809](https://github.com/tomiya7688/comfyUI_support_tools/issues/809) [P2/AUDIO] Song & Composition Studio: 楽曲生成・作曲・編曲・歌声連携

### Goal / Design / Acceptance
Music Studioの子機能。歌詞/テーマ/構成/コード/メロディ/BPM/拍子/調/楽器、歌あり/インスト、部分再生成、MIDIピアノロール/コード編集、可能ならstem、仮歌とYour Singer #792連携。小説の主題歌/キャラソン/ゲームMV向け。歌詞と曲の版を分離し作者確定部分をロック。MIDIと音声の違いを明示、声の同意・音源/モデル利用条件・商用条件確認。MIDI往復、拍同期、候補承認/undo、歌声未導入時のインスト出力を検証。

現時点でモデル・OSS・外部APIの最新仕様、実機性能、利用条件は未検証。実装前に調査する。

## [#810](https://github.com/tomiya7688/comfyUI_support_tools/issues/810) [P2/GAME-AUDIO] Rhythm Mini-game Kit: 楽曲・ビートマップ・譜面・判定音・試遊

### Goal / Design / Acceptance
Music Studioと#776 #777 #795連携。短いリズムミニゲーム用の楽曲/ループ/判定音を制作し、beat/onset解析またはtempo mapから譜面候補を生成。手動ノーツ追加/移動/削除、レーン/タップ/長押し、難易度、offset、判定窓、入力遅延調整、簡易試遊。chart schemaはsong ref/timebase/BPM変化/note ID/type/lane/time/duration、公開JSONと素材pack。Pygame/Godot等のサンプルadapterは公式仕様確認後。音声clock基準、フレーム依存回避、停止/seek/再開、BPM変化、譜面範囲/重複、同期、export/importを検証。大型音ゲー開発は対象外。

現時点でモデル・OSS・外部APIの最新仕様、実機性能、利用条件は未検証。実装前に調査する。

## [#811](https://github.com/tomiya7688/comfyUI_support_tools/issues/811) [P1/INTEGRATION] Creative Audio Bridge: 全創作支援機能と音楽・効果音の連携

### Goal / Design / Acceptance
Music Studioの横断契約。小説/キャラ/世界観/TRPG/絵コンテ/動画/ゲーム/漫画/3D/MMDからscene・emotion・event・duration・themeをAudioBriefへ投影。#376 MMD振付、#792 Your Singer、#783 外部音声動画、#800/#801動画素材、#802絵コンテ、#776/#777ゲームと連携。AudioAsset ref、版、loop/cue/tempo、権利、生成履歴を#787/#435へ保存。素材差替は安定IDとrevisionで追跡し既存確定版を無断変更しない。外部DAWは標準WAV/MIDI/stem等から開始し公開仕様を検証。最初は絵コンテ3カット→BGM/SE候補→承認→動画manifestとゲーム素材packへ出力。未導入/欠損/尺変更/同期/取消/権利不明を試験。

現時点でモデル・OSS・外部APIの最新仕様、実機性能、利用条件は未検証。実装前に調査する。

### Foundation / 作者方針追記
#812 OSSベース自製DAW、#813 OSSベース自製楽譜制作、#814 フリーソフト連携を音楽制作の基盤として位置付ける。#806の初期DAW全面再実装対象外は段階的な実装範囲の制限であり、自製DAWの長期目標を否定しない。共通音楽データ契約・素材ID・tempo mapを共有し、独立起動を維持する。

## [#812](https://github.com/tomiya7688/comfyUI_support_tools/issues/812) [P1/AUDIO-CORE] OSS-based DAW Studio: 自製DTM・マルチトラック音楽制作基盤

### Goal / Design / Acceptance
作者方針: #806 #807 #808 #809 #810 #811 の基盤としてOSSベースの自製DAWを整備。独立GUI/CLI、AIなしで作曲・録音/編集・再生・書出し可能。Ardour/LMMS/Audacity/Tracktion Engine/JUCE/FluidSynth等を候補として現行ライセンス・API・保守・配布条件を比較。GPL/AGPL等の組込と外部プロセス連携を区別し、MIT維持を前提に適合性を確認、ライセンス変更は作者判断。最低2候補のprototypeとADR。AudioProject/Track/Clip/TempoMap/MIDI/Automation/PluginStateを#806/#787と共通化。波形・ピアノロール・ステップシーケンサ・録音・ミキサー・gain/pan/mute/solo・EQ/effect・automation・loop・undo・autosave・offline render。プラグインVST3/LV2/CLAP等は仕様/ライセンス/隔離/クラッシュ対策を確認後。リアルタイムaudio threadでblocking/AI/networkを行わない。AIは候補clip/stem/MIDIとして承認適用。初期は2 audio track+MIDI track、tempo変更、mix/export、保存再読込、undo、AIなし起動。latency/dropout/同期/clip/デバイス切断/クラッシュ/大projectを実測。外部DAW必須化しない。

候補OSSの現行ライセンス・実装適合性・実機連携は未検証。採用決定ではない。

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

共通方針: #815。

## [#813](https://github.com/tomiya7688/comfyUI_support_tools/issues/813) [P1/MUSIC-CORE] OSS-based Score Studio: 自製楽譜制作・編集・作曲支援

### Goal / Design / Acceptance
作者方針: #806 #809 #810 #811 と連携する独立楽譜制作GUI/CLI。MuseScore Studio/LilyPond/Verovio/music21等を候補として編集/組版/解析/再生の責務別に比較、ライセンスと配布条件確認、prototype/ADR。ScoreDocument/Part/Staff/Measure/Voice/Note/Rest/Tie/Tempo/Key/TimeSignature等の公開契約、MusicXMLを交換候補、MIDIは演奏情報であり楽譜完全往復を保証しない。五線譜、音符/休符、和音、連符、タイ/スラー、強弱、歌詞、コード、移調、複数パート、再生、印刷/PDF/SVG/MusicXML/MIDI。AIによるメロディ/伴奏/編曲/採譜候補は作者承認・部分ロック・undo。DAWとの同期はtempo/beat/event IDを共通化し、演奏表現と記譜情報を分離、量子化は明示。初期は2パート8小節手動入力→再生→MusicXML/PDF→再読込。日本語歌詞、拍子変更、連符、複声、移調、欠損、取消、AIなし動作、変換損失を検証。

候補OSSの現行ライセンス・実装適合性・実機連携は未検証。採用決定ではない。

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

共通方針: #815。

## [#814](https://github.com/tomiya7688/comfyUI_support_tools/issues/814) [P2/INTEGRATION] Free Music Software Bridge: DAW・楽譜・音声編集・歌声ソフト連携

### Goal / Design / Acceptance
自製DAW/Score Studioと#783 #792 #806 #811 #794 #789を接続。Ardour/LMMS/Audacity/REAPER（無償OSSではないため任意有償候補）/MuseScore Studio/LilyPond/OpenUtau等を分類し、無料利用条件とOSSライセンスを区別。公式公開CLI/API/標準ファイルを利用し内部実装/固定配置/他アプリ環境に依存しない。WAV/FLAC/stems/MIDI/MusicXML/tempo map/marker/歌詞等を交換し、ネイティブproject対応は公開仕様と版互換検証後。外部ソフト検出/版/能力/起動/結果検証、原本非上書き、未導入でも本体正常。DAW↔楽譜↔歌声↔動画/ゲームの素材IDと版を#787で管理。#794に各ソフトのAI仕様キット（版/OS/CLI/形式/制限/ライセンス/例）。初期は無料利用可能なDAW1件・楽譜ソフト1件で実往復、tempo/拍子/音声同期/歌詞/変換損失/欠損/取消を試験。

候補OSSの現行ライセンス・実装適合性・実機連携は未検証。採用決定ではない。

### Author policy / 作者ライセンス方針
外部連携先はGPL/AGPL/独自/有償等のライセンス種別で除外しない。公開API/CLI/標準ファイル等の独立境界を優先し、利用規約・配布条件・結合著作物該当性を確認する。自製系に組み込むコード・必須依存はMIT/Apache-2.0/BSD等、商用非商用利用・改変・再配布・将来の独自ライセンス/クローズド化を妨げない寛容な条件を原則とする。単に商用利用可だけでは不十分。GPL/AGPL等の強いcopyleftは原則組込対象外、例外は作者承認と法的確認。LGPL/MPL等も具体的義務と将来の自由度を評価し自動承認しない。モデル・重み・素材・音源・フォント・codec・SDKは個別条件を確認。SPDX/SBOM、NOTICE/著作権表示、特許条項、推移依存、寄稿者権利を記録。既公開版の許諾は遡及撤回せず、第三者コードの条件も維持する。将来版の再ライセンスは必要な権利を保有する範囲のみ。現時点のMITを変更する指示ではない。

共通方針: #815。

