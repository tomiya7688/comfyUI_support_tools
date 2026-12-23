# フレーム計画（純粋ロジック）

[English](../en/txt2gif_anime/frame_plan.md)

## 要約

目標のループ長・fps・ループ方式から、生成する静止フレームの枚数、再生順、各フレームの遅延（1/100秒の整数）を決める純粋ロジックです。生成モデルや GIF 書き出しを呼ばず、同じ入力からは必ず同じ計画を返します。実装は `shared/gif_anime/frame_plan.py` です。

## 入力: GifPlanRequest

| フィールド | 型 | 既定値 | 範囲・意味 |
| --- | --- | --- | --- |
| `duration_seconds` | float | なし | 0.5 以上 10.0 以下。ループの目標長（秒） |
| `fps` | int | なし | 1 以上 25 以下。1秒あたりの表示フレーム数 |
| `loop_mode` | str | `true_cycle` | `true_cycle` または `ping_pong` |
| `gif_loop_count` | int | 0 | 0 以上 65535 以下。0 は無限ループ |

不正な型、範囲外の値、未知のループ方式は `ValueError` にします。

## 出力: GifFramePlan

| フィールド | 意味 |
| --- | --- |
| `fps` | 目標のフレームレート |
| `loop_mode` | ループ方式 |
| `base_frame_count` | 生成が必要な静止フレームの枚数 |
| `frame_indices` | 再生順に並べた、生成済みフレームの番号 |
| `frame_delays_cs` | 再生順の各フレームの遅延（1/100秒の整数） |
| `gif_loop_count` | GIF のループ回数 |

プロパティとして `display_frame_count`（表示フレーム数）と `loop_length_cs`（ループ長、1/100秒）を持ちます。

## 計算規則

1. 表示フレーム数 `L` は `目標長 × fps` を四捨五入（0.5 は切り上げ）して求める。`L` は 2 以上 96 以下でなければならない。
2. `true_cycle` は生成枚数 `L` で、再生順は `0 .. L-1` とする。
3. `ping_pong` は端のフレームを共有する往復にする。生成枚数は `k = round(L / 2) + 1`、再生順は `0 .. k-1` の後に `k-2 .. 1` を続ける。表示フレーム数は `2k - 2` になり、偶数になる。このため、ループ長は目標から 1 フレーム程度ずれることがある。
4. 遅延は、表示フレーム数 `T` に対して `total = round(T × 100 / fps)` センチ秒を求め、フレーム境界 `floor(i × total / T + 0.5)` の差分を各フレームの遅延にする。差分の合計は必ず `total` になり、誤差は累積しない。
5. fps の上限 25 は、遅延が 4 センチ秒以上になり、ブラウザで最小遅延として扱われる値を避けるためである。

## 例

- 1.0 秒・12 fps の `true_cycle`: 12 枚、遅延はすべて 8 か 9 センチ秒、合計 100。
- 0.5 秒・7 fps の `true_cycle`: 4 枚、遅延は `(14, 15, 14, 14)`、合計 57。
- 1.0 秒・8 fps の `ping_pong`: 生成 5 枚、再生順は `0,1,2,3,4,3,2,1`。

## 範囲外

- 生成モデル呼び出し、canonical still、motion planning、backend 選択。
- GIF の palette・dither・書き出し、preview、candidate 評価。
- keyframe cycle、crossfade による loop 構成（backend と評価器が必要なため後続）。
- UI、Job Queue、Workflow Preset 連携。

## 関連

- 親ページ: [Txt2GIF Anime](README.md)
- テスト: `tests/test_gif_anime_frame_plan.py`
