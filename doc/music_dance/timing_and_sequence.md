# 拍格子と振付セグメント列（純粋ロジック）

[English](../en/music_dance/timing_and_sequence.md)

## 要約

BPM・拍子・先頭拍の時刻から拍と小節の開始時刻を求め、fps のフレーム番号へ変換します。さらに、区間（intro・verse・chorus など）の列を拍格子に配置し、同じラベルの区間に同じ動きを再利用させた振付セグメント列を決めます。生成モデルや音声解析を呼ばず、同じ入力からは必ず同じ結果を返します。実装は `shared/music_dance/timing.py` と `shared/music_dance/choreography_plan.py` です。

## 時刻からフレームへの変換

- 拍 `n` の開始時刻は `先頭拍時刻 + n × 60 / bpm` 秒。
- 小節 `m` の開始時刻は、先頭拍から `m × 拍子` 拍目の時刻。
- フレーム番号は `floor(時刻 × fps + 1/2)`。0.5 フレームは次のフレームへ切り上げる。
- 時刻は Fraction で計算し、`bpm` や先頭拍時刻が float のときは表記（repr）経由で有理数にする。

## 入力

| 型 | フィールド | 範囲・意味 |
| --- | --- | --- |
| `BeatGrid` | `bpm` | 30 以上 300 以下。有限の数値 |
| `BeatGrid` | `beats_per_bar` | 1 以上 12 以下。既定 4 |
| `BeatGrid` | `first_beat_seconds` | 0 以上。既定 0.0 |
| `SectionSpec` | `label` | 空でない文字列（intro, verse, chorus など） |
| `SectionSpec` | `bar_count` | 1 以上 256 以下 |
| 引数 | `fps` | 1 以上 120 以下の整数 |
| 引数 | `movement_palette` | 1 つ以上の、重複しない空でない文字列の列 |

不正な型、範囲外の値、重複した動き名は `ValueError` にします。

## 振付セグメント列の決め方

1. 区間を曲順に並べ、先頭の小節から各区間の小節数だけ進める。
2. 区間の開始フレームは開始小節の時刻、終了フレームは終了小節の時刻から求める。終了フレームは次の区間の開始フレームと一致し、隙間や重なりを作らない。
3. 初出のラベルは、出現順にパレットを循環して動きを割り当てる（新しいラベルの数を `k` とすると、パレットの `k mod 件数` 番目）。
4. 同じラベルの再出現は、最初の出現と同じ動きを使い、`reuses_motif` を真にする。
5. フレーム数が 0 になるセグメントがあれば `ValueError` にし、fps または bpm の見直しを求める。

## 出力

- `ChoreographySequence`: `fps`、`total_frames`（最後の区間の終了フレーム）、`segments`（曲順のセグメント列）。`movement_by_label()` で区間ラベルと動きの対応を返す。
- `ChoreographySegment`: `section_label`、`occurrence`（同ラベルの何回目の出現か）、`movement`、`start_frame`、`end_frame`（含まない）、`reuses_motif`。`frame_count` プロパティで長さを返す。

## 例

- 120 bpm・4/4・24 fps で、intro 4 小節、verse 8 小節、chorus 8 小節、verse 8 小節、chorus 8 小節、outro 4 小節の曲は、総フレーム数 1920（40 小節 × 48 フレーム）になる。
- 同じ曲で、パレットが `A, B, C` のとき、動きは intro=A、verse=B、chorus=C、outro=A の順に割り当てられ、2 回目の verse と chorus はそれぞれ B と C を再利用する。

## 範囲外

- 音声読込、BPM・拍・区間の自動解析（音声ライブラリ接続）。
- 生成 backend の呼び出し、モーションの中身（骨の回転・位置）、MMD リターゲット。
- 接触・IK 補正、VMD 書き出し、PMX プレビュー、評価、区間単位の再生成。
- 実曲や実 VMD での確認は行わない（未確認）。

## 関連

- 親ページ: [Music to MMD Dance](README.md)
- テスト: `tests/test_music_dance_stage1.py`
