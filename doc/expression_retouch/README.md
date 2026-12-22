# Expression Retouch（表情差分編集）

[English](../en/expression_retouch/README.md)

## 要約

既存画像に対して、顔・髪・衣装・構図・背景を維持したまま、表情だけを局所的に変える機能の親ページです。全画面の img2img ではなく、目・眉・口など必要な領域だけを編集します。本ページは全体像と段階の区切りを示します。第1段階として実装済みなのは、表情プリセット・強度・自然文変換・編集領域の決定・backend の能力選択・候補の採点と Top-N 選択の純粋ロジックだけです。顔検出、マスク生成、画像生成、画像評価、UI は後続の段階に残します。

- 関連Issue: [#353](https://github.com/tomiya7688/comfyUI_support_tools/issues/353)
- 純粋ロジックの詳細: [第1段階: 純粋ロジック](pure_logic.md)

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 表情プリセット・強度・自然文変換、編集領域と選択グループ、編集計画、backend 能力選択、候補の強さ計画、最終スコアと足切り・Top-N | 本PR |
| 2 | 顔検出、landmark、顔部位の segmentation、マスク生成と手動マスク微調整 | 後続 |
| 3 | backend 実行（masked inpaint、low-denoise img2img、指示編集）と composite | 後続 |
| 4 | 表情・同一性・非対象変化・画質の評価器（上記の数値を実際に算出） | 後続 |
| 5 | ExpressionEditResult、metadata/history、preview UI、candidate grid | 後続 |
| 6 | Workflow Preset 連携、batch expression sheet、UI の詳細設定 | 後続 |

## 設計方針

- 表情は中立（neutral）からの補間で表す。強度 0 は中立、強度 1 はプリセットそのものになる。
- 編集は必要最小限の領域に限る。選択された領域の外の変化は中立へ戻し、戻した項目名を計画に残す。
- backend は単一に固定せず、能力宣言（anime/photo、マスク、参照画像、解像度）で選ぶ。
- 候補は一発生成にせず、保守的・標準・強めの段で作り、採点して上位を選ぶ。
- 画像・モデル・GUI を呼ばない。同じ入力から必ず同じ結果を返す。

## 関連

- 実装: `src/comfyui_support_tools/shared/expression_retouch/`
- テスト: `tests/test_expression_retouch.py`
- 他機能への接続: #83（VTuber Character Creator）。本機能は一般画像のレタッチとして独立させる。
