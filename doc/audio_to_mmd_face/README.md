# Audio to MMD Face（音声からMMD表情・口パクを生成）

[English](../en/audio_to_mmd_face/README.md)

## 要約

音声・歌声から、MMDの口形モーフ（あいうえお）、表情、まばたき、視線、頭部motionを生成し、body VMDと合成できるFacial VMDを出力する機能の親ページです。段階的に実装します。第1段階は、音素と音量の時系列から口形モーフの重み曲線を作る純粋ロジック（決定的な計算、フレーム番号への量子化、範囲検証）だけです。音声の読み込み、音素推定モデル、VMD書き出し、実PMXでの確認は後続段階で扱います。

- 関連Issue: [#379](https://github.com/tomiya7688/comfyUI_support_tools/issues/379)
- 口形モーフ曲線の詳細: [口形モーフ曲線（純粋ロジック）](mouth_curve.md)

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 口形モーフ曲線の純粋ロジック（音素・音量→あいうえおの重み、フレーム量子化、範囲検証） | 今回のPR |
| 2 | 音声の読み込み、音素・タイミング推定（推定モデルの接続） | 後続 |
| 3 | 表情・まばたき・視線・頭部motionの生成 | 後続 |
| 4 | PMX calibration、body VMDへの非破壊merge、VMD書き出し | 後続 |
| 5 | preview、lip-sync評価、UI/CLI | 後続 |

## 設計方針

- 生成の決定的な部分（曲線化・量子化・検証）を、推定モデルや外部I/Oから分離して純粋ロジックにする。
- 入力・出力は不変のdataclassにし、範囲外や不正な並びは `ValueError` にする。
- 時刻からフレーム番号への量子化は、浮動小数の誤差で半フレーム境界が崩れないよう Decimal の四捨五入（0.5は切り上げ）で行う。
- 音声・GPU・実VMDを使う確認は、本段階では行わない。実機確認は未確認とする。

## 関連

- 実装: `src/comfyui_support_tools/shared/audio_face/mouth_curve.py`
- テスト: `tests/test_audio_face_mouth_curve.py`
