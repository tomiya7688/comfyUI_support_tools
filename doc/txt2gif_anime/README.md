# Txt2GIF Anime（テキストから短尺ループアニメGIFを生成する）

[English](../en/txt2gif_anime/README.md)

## 要約

テキストから、0.5〜数秒の短いループアニメGIFを生成する機能の親ページです。長尺の動画生成（txt2mov）とは別に、同じ構図を反復する少フレームのループ素材を対象にします。本ページは全体像と段階の区切りを示します。第1段階として実装済みなのは、フレーム計画（枚数・フレームレート・ループ長・遅延・時間配分）の純粋ロジックだけです。生成モデル呼び出し、GIF書き出し、UI は後続の段階に残します。

- 関連Issue: [#347](https://github.com/tomiya7688/comfyUI_support_tools/issues/347)
- フレーム計画の詳細: [フレーム計画（純粋ロジック）](frame_plan.md)

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | フレーム計画（枚数・fps・ループ長・遅延・時間配分）の純粋ロジック | 本PR |
| 2 | MotionIntent 解析、canonical still 生成、motion preset registry | 後続 |
| 3 | limited-motion / AnimateDiff loop などの backend 接続 | 後続 |
| 4 | loop evaluator、anime consistency evaluator | 後続 |
| 5 | GIF encoder（palette / dither / file size）、preview、candidate Top-N | 後続 |
| 6 | Job Queue / Workflow Preset 連携、UI、CLI/API | 後続 |

## 設計方針

- txt2mov backend を必須にしない。
- 同じ瞬間・構図を反復し、動かす箇所を少数の region に限る。
- 入出力は immutable dataclass にし、検証と決定的な計算を行う。
- GIF の遅延は 1/100 秒の整数で決める。
- 生成・書き出しの副作用を、計画ロジックに含めない。

## 関連

- Issue #347 の完了条件のうち、本段階で満たすのは「フレーム計画の純粋ロジック」と単体テストです。残りの項目は後続段階で扱います。
- 実装: `src/comfyui_support_tools/shared/gif_anime/frame_plan.py`
- テスト: `tests/test_gif_anime_frame_plan.py`
