# Manga Creator（漫画の半自動生成）

[English](../en/manga_creator/README.md)

## 要約

Manga Creator は、物語から複数ページの漫画を段階的に作る上位 Application です（Issue #354）。画像を一発で生成するのではなく、編集可能な中間表現（ページ割り・コマ・セリフ）を正本として保存し、コマ単位で生成・修正・再生成する方針です。

本ドキュメントは **段階1（純粋ロジック）** の設計を書きます。段階1では、画像モデル・GUI・ファイル保存を使わず、ページ割りの検証、読み順、セリフの並びだけを実装しました。

## 段階の分割

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | コマ・ページ割り・セリフの値モデル、ページ割りの検証、読み順（コマ順・セリフ順） | 実装済み（[ページ割りと読み順](page_layout.md)） |
| 2 | 物語の分解（story → scene → page → panel）、Character / Location Bible | 未着手 |
| 3 | Section Memory、PanelSpec（構図・pose・表情・カメラ）の計画 | 未着手 |
| 4 | 画像生成 backend の接続、キャラクター一貫性、per-panel routing | 未着手（GPU・モデルを使うため段階外で実機確認が必要） |
| 5 | 吹き出し配置、日本語組版、ページ合成、編集可能なレタリング | 未着手 |
| 6 | 評価、局所再生成（repair）、Best-of-N、途中保存・再開、Job Queue・Workflow Preset 連携 | 未着手 |

## 段階1の範囲

- `PanelRect`: 1コマの矩形（正規化座標 0〜1）。範囲外、幅・高さ0以下、非有限値を拒否する。
- `PageLayout`: 1ページ分のコマ割り。読み方向（`rtl` / `ltr`）、コマID の重複、面積を持つ重なりを拒否する。
- `DialogueLine`: セリフ1件。フキダシ種別（normal, thought, shout, whisper, narration, caption, off_panel, electronic）と発話順を持つ。
- `reading_order(layout)`: コマの読み順を返す。縦方向に重なるコマを段にまとめ、段の上から下へ、段の中は読み方向へ並べる。
- `order_dialogue_lines(layout, lines)`: セリフを「コマの読み順」→「発話順」→「line_id」で並べる。未知のコマ参照と line_id の重複は拒否する。

実装は `src/comfyui_support_tools/shared/manga_creator/`、テストは `tests/test_manga_creator_layout.py` にあります。

## 段階1で扱わない項目（Issue #354 の Acceptance との対応）

- 物語からの複数ページ・コマの計画作成: 未（段階2以降）。段階1はモデルと検証だけを持つ。
- Character Bible の再利用、同一キャラの維持: 未（段階2以降）。
- コマ割りの編集 UI、ドラッグ＆ドロップ: 未（GUI は段階外）。
- 吹き出し文字の画像生成からの分離（配置と描画）: 未。段階1はセリフを文字データとして持つところまで。
- 日本語レタリング（縦書き、禁則処理、フォント）: 未。
- 問題コマだけの再生成、表情だけの局所修復: 未（生成 backend が必要）。
- 途中保存・再開: 未。段階1は保存形式を定めない。
- 4コマ・webtoon 等の拡張: 段階1は読み方向と段の概念だけ持つ。4コマの専用 layout 規則は未。

以下は確認していません（未確認）。実画像・実モデルを使う項目はすべて未確認です。

## 関連

- [ページ割りと読み順（段階1の詳細）](page_layout.md)
- [Txt2GIF Anime フレーム計画](../txt2gif_anime/frame_plan.md)（同様に純粋ロジックから始めた先例）
