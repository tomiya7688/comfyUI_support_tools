# 関節時系列の後処理（純粋ロジック）

[English](../en/video_mmd_motion/joint_series.md)

## 要約

1つの関節について、フレームごとの観測値（位置と信頼度）の時系列を、信頼度による除外、短い欠損の線形補間、移動平均による平滑化の順に後処理する純粋ロジックです。姿勢推定モデルや動画読み込みを呼ばず、同じ入力からは必ず同じ結果を返します。実装は `shared/video_motion/joint_series.py` です。

## 入力: JointSeries と JointObservation

| 型 | フィールド | 意味 |
| --- | --- | --- |
| `JointObservation` | `position` | 関節位置 `(x, y, z)` の有限な実数3つ。検出できなかったフレームは `None` |
| `JointObservation` | `confidence` | 信頼度。0.0 以上 1.0 以下 |
| `JointSeries` | `name` | 関節の名前。空文字は不可 |
| `JointSeries` | `observations` | フレーム順の `JointObservation` の列 |

## 設定: CleanOptions

| フィールド | 既定値 | 範囲・意味 |
| --- | --- | --- |
| `min_confidence` | 0.5 | 0.0 以上 1.0 以下。これ未満の観測値は欠損扱いにする。等しい値は採用する |
| `max_gap_frames` | 5 | 0 以上 300 以下。両端に値がある欠損区間の長さがこれ以下なら補間する。0 なら補間しない |
| `smoothing_radius` | 2 | 0 以上 30 以下。移動平均の片側の窓幅（フレーム数）。0 なら平滑化しない |

範囲外や型の不正（bool を含む）は `ValueError` にします。

## 出力: CleanedJointSeries

| 型 | フィールド | 意味 |
| --- | --- | --- |
| `CleanedJointSeries` | `name` | 関節の名前 |
| `CleanedJointSeries` | `frames` | フレーム順の `CleanedJointFrame` の tuple |
| `CleanedJointFrame` | `position` | 後処理後の位置。欠損のままなら `None` |
| `CleanedJointFrame` | `source` | 由来。`observed`（観測値）、`interpolated`（補間値）、`missing`（欠損） |

`count_source(source)` で由来ごとのフレーム数を返します。

## 計算規則

1. 信頼度除外: 位置があり、信頼度が `min_confidence` 以上の観測値は `observed` として残す。それ以外は欠損（`missing`）にする。
2. 短い欠損の補間: 連続する欠損区間のうち、前後の両端に値があり、長さが `max_gap_frames` 以下のものだけを線形補間し、由来を `interpolated` にする。先頭・末尾の欠損や、長い欠損は補間せず `missing` のまま残す（外挿しない）。
3. 平滑化: 値のあるフレーム（観測値と補間値）ごとに、片側 `smoothing_radius` の窓内で値のあるフレームの平均を取る。平均は軸ごとに `math.fsum` で計算し、欠損フレームは数えず、欠損のままにする。
4. 入力の `JointSeries` は変更しない。同じ入力と設定からは同じ結果になる。

## 例

- `min_confidence=0.5` のとき、信頼度 0.4 の観測値は欠損になり、0.5 の観測値は残る。
- x が `0, 欠損, 欠損, 欠損, 4` で `max_gap_frames=3` なら、中間の3フレームは `1, 2, 3` に補間される。
- x が `0, 0, 9, 0, 0` で `smoothing_radius=1` なら、平滑化後は `0, 3, 3, 3, 0` になる。

## 範囲外

- 姿勢推定モデル、人物追跡、動画の読み込み。
- カメラ運動と床基準の分離、root trajectory。
- 足接地補正、motion cleanup（急加速・関節角の逸脱の検出）。
- keyframe 削減、MMD retarget、VMD 書き出し。
- 座標系・単位の規定（入力と同じ座標系をそのまま使う）。

## 関連

- 親ページ: [Video to MMD Motion](README.md)
- テスト: `tests/test_video_motion_joint_series.py`
