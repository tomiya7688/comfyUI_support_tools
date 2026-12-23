# Video to MMD Motion（動画からMMDモーションへ）

[English](../en/video_mmd_motion/README.md)

## 要約

人物動画から全身モーションを復元し、MMD のスケルトンへ retarget して VMD として出力する機能の親ページです。動画読み込み、人物追跡、姿勢推定、MMD 変換、VMD 書き出しまでの全体像と段階の境界を示します。現段階（第1段階）では、関節位置の時系列に対する決定的な後処理（信頼度による除外、短い欠損の補間、移動平均による平滑化）だけを純粋ロジックとして実装しています。実装は `shared/video_motion/joint_series.py` です。

- 関連 Issue: [#378](https://github.com/tomiya7688/comfyUI_support_tools/issues/378)
- 関節時系列の後処理: [関節時系列の後処理（純粋ロジック）](joint_series.md)

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 関節時系列の後処理（信頼度除外・欠損補間・平滑化）の純粋ロジック | 本PR |
| 2 | 動画読み込み、人物追跡、2D/3D 姿勢推定（GVHMR 等）の backend 接続 | 後続 |
| 3 | カメラ・床基準の分離、足接地補正、motion cleanup | 後続 |
| 4 | MMD retarget、IK・捩れ補正、keyframe 削減、VMD 書き出し | 後続 |
| 5 | PMX preview、手動修正 UI | 後続 |

## 未確認事項

- 実際の動画・GPU・姿勢推定モデルでの動作は、第1段階では確認していません。実機確認は未確認です。
- 第1段階の関数は座標系や単位を規定しません。入力と同じ座標系をそのまま使います。

## 関連

- 関連 Issue: #1 開発ロードマップ、#228 Video Capability、#263 Character Animation、#376 Music to MMD Dance（reference motion の入力先）
