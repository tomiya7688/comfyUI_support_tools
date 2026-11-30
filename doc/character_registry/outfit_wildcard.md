# 服装ワイルドカードの抽出

このページは、タグ付け結果から服装タグだけを取り出し、画像生成用の服装ワイルドカードを作る処理の設計です。

## 要約

- 入力は、1行1画像のカンマ区切りタグのテキストです。
- 既存の `classify_character_tag` で `outfit` に分類されたタグだけを残します。
- 同じ行の重複は除き、同じ服装の組み合わせ（順序違いを含む）は1つにまとめます。
- 出力は1行1服装のテキストです。人物・文脈のタグは含めません。
- 第1段階は既存のタグ付け結果だけが対象です。動画からのフレーム抽出は第2段階です（Issue #474）。

## 実装

- `scripts/backend/outfit_wildcard.py`: `parse_tag_line`、`extract_outfit_tags`、`build_outfit_wildcard`。Tkinter に依存しません。
- 分類は Character Registry の公開API `classify_caption_tag`（`applications/character_registry/api.py`）を使います。内部の processing を直接 import しません。分類語を増やすと、抽出結果も変わります。

## 未実装

- 動画からのフレーム抽出とタグ付け（第2段階）。
- GUI からの実行。

## 表現力（色・柄・素材）

- 服の種類と同じ行にある色・柄・素材を残します。例: `white`、`denim`、`skirt`。
- 服の種類が無い行の色は、どの服の色か分からないため残しません。
- 目の色など、人物の特徴に使われる語（`blue eyes`）は、服装として残しません。
- 並び順は「色 → 柄 → 素材 → 服の種類」です。例: 「白いデニムのスカート」の順になります。
- 出典（調査）: [Prompt2Fashion](https://arxiv.org/abs/2409.06442)（属性から文を作る方法）、[DeepFashion-MultiModal の属性の分け方](https://arxiv.org/pdf/1807.11674)（形状属性と素材属性に分ける）。
- 修飾語は語彙と完全に一致するものだけを残します（`white background` や `red lips` は残しません）。アンダースコアとハイフンは空白として扱います（`polka_dot` は柄として残ります）。
- 制限: 同じ行に複数の服がある時、色がどの服に掛かるかは判定しません。

## 第2段階: 動画からのフレーム抽出

- `scripts/backend/outfit_video_frames.py` は、動画から服装を取り出すための純粋な部分を持ちます。
  - `sample_frame_times`: 動画の長さから、等間隔（各区間の中央）の抽出時刻を決めます。乱数は使いません。
  - `frame_extract_command`: 指定時刻の1枚をPNGで書き出すffmpegの引数列を返します。実行はしません。
  - `collect_outfit_wildcard`: フレームごとのタグ付け結果をまとめ、服装ワイルドカードにします。
- タグ付けは呼び出し側が行い、その結果を `collect_outfit_wildcard` に渡します。
- 未実装: ffmpegの実行、タグ付けモデルの呼び出し、GUIからの実行。

## 第2段階の流れ（実行とタグ付けの統合）

- `scripts/backend/outfit_video_pipeline.py` は、長さの確認（ffprobe）→ 抽出時刻 → フレーム抽出（ffmpeg）→ タグ付け → 服装ワイルドカードの順に行います。
- コマンド実行（`run`）とタグ付け（`tag_image`）は引数で渡します。そのためテストは偽物で行え、実際のffmpegやタグ付けモデルがなくても動きます。
- 実装済み: 実行時に使う `run` の実体（`scripts/backend/outfit_video_runner.py` の `run_command`。失敗は `CommandError`）。タグ付けは部位ごとの判定（`outfit_part_regions`）と実写判定（`fashionclip_scorer`）を差し込めます。
- 実装済み: GUIからの実行（メインGUIの「服装ワイルドカード」タブ）。Tkを使うのは `scripts/tabs/outfit_wildcard.py` だけで、処理は `scripts/backend/outfit_video_job.py`（Tk非依存）に置く。

## 第3段階: 人物ごとの全身の服装（実装済み・純粋ロジック）

- `scripts/backend/outfit_composition.py` は、同じ人物のフレームを集め、部位ごとに安定した服を選んで全身の服装を1行にまとめます。
- 人物の区切り: identityタグ（髪色・目色など）の組み合わせが一致するフレームを同じ人物とみなします。顔や外見の埋め込みによる判定は、後から差し込める形にしています。
- 部位: 服の種類を top（上）・bottom（下）・outer（アウター）・footwear（靴）・other（語彙に無い服）に分けます。
- 安定性: 最低2フレーム、かつ人物のフレームの25%以上に出た服と修飾語だけを使います。タグ付けの揺れで1枚だけに出た服は捨てます。
- 組み立て: 部位ごとに最も多い服を選び、その服と同じフレームに安定して出た色・柄・素材を付けます。並びは色→柄→素材→服の種類です。
- 既知の制限:
  - 服装が途中で変わった場合は区別せず、最も多く出た組み合わせを使います（変化ごとの分割は未実装）。
  - `sneakers` や `cardigan` など、分類表で服として扱われていない服は拾えません（分類表の拡張は別作業）。
  - 同じ人物の判定はidentityタグだけに依存するため、同じ髪色・目色の別人は同一人物とみなされます。
- 未実装: 実写向けの服の判定（人体パーシングと服の判定モデル）、フレームを密に抽出する既定値、GUIからの実行。

## 第3段階の補足: 実写の服の判定（FashionCLIP）

- `scripts/backend/outfit_photo_classifier.py` は、判定結果（服と色のラベルごとの確率）を服装タグ行へ変えます。閾値（既定0.3）以上のラベルを採用し、服の語は分類表で服と分類される語へ寄せます（例: sneakers → shoes、jeans → pants）。
- `scripts/backend/fashionclip_scorer.py` は FashionCLIP（`patrickjohncyh/fashion-clip`）でゼロショット判定します。torch と transformers は使う時に読み込みます。CPUで1枚あたり約0.2秒です（サンプル画像での計測）。
- 判定モデルは引数で渡すため、テストは偽物の判定結果で行えます。
- 人物の識別タグ（髪色など）は判定結果に含まれないため、WDなどの別のタグ付けと組み合わせて使います。
- 既知の制限:
  - 服と色は画像全体で判定します。人体パーシングによる部位ごとの切り抜きは未実装です（服の混同が残る可能性があります）。
  - 分類表にない服（cardigan、blazer、sneakers など）は、近い服のタグに寄せるため、細かい違いは失われます。
  - 精度は未評価です。評価用の実写データ（REQ-001）を使って閾値を決めます。

## 第3段階の補足: 部位ごとの実写判定（人体パーシング）

- `scripts/backend/outfit_part_regions.py` は、人体パーシングの部位（上の服・ワンピース・パンツ・スカート・靴）を服の領域（上・下・靴）にまとめ、領域ごとに判定して1行にします。背景や顔など服でない部位は判定しません。
- `scripts/backend/segformer_parsing.py` は SegFormer の人体パーシングで部位ごとの矩形を求めます。モデルはユーザーが指定したローカルのフォルダから読みます。
- ライセンス上の注意: 既定の候補 `mattmdjaga/segformer_b2_clothes` のライセンスは `other`（NVIDIA SegFormer のライセンスと ATR データセットに従う）で、非商用の条件を含む可能性があります。重みはリポジトリに含めず、利用の可否は確認が必要です。
- 動作確認（サンプル写真）: 上の服とパンツの領域は取れました。ただし、パンツの領域が `coat` と判定される誤りがあり、領域ごとの判定の精度は評価データで確かめる必要があります。

## 第2段階の更新: 枚数の既定値と全身の組み立て

- `run_outfit_video_pipeline` は枚数を省略できます。省略時は長さと1秒あたりの枚数（既定1）から決め、上限（既定60）で止めます（`dense_frame_count`）。
- 出力は `build_composed_wildcard` による人物ごとの全身の服装です。タグ行には人物の識別タグ（髪色など）を含める必要があります。
- サンプル動画（5秒）での確認: ffmpeg・ffprobe・SegFormer・FashionCLIPを実際に動かし、9.2秒で `orange, jacket` が出ました。識別タグは検証用の固定値で、精度は未評価です。

## 第2段階の更新: 人物の識別タグ（WD）を既定の経路につなぐ

- `scripts/backend/outfit_frame_tags.py` は、WDの判定から識別タグ（髪色・目色など）だけを取り出し、服装のタグ行の前に1行にまとめます。
- `scripts/backend/wd_tagger.py` は WD タガーをONNX Runtimeで動かします。モデルと語彙はユーザーが指定したローカルのフォルダから読み、重みはリポジトリに含めません。
- 動作確認（サンプル動画・5秒）: WD（識別タグ `brown_hair`・`brown_eyes`）、SegFormer、FashionCLIP、ffmpegを実際に動かし、40秒で `orange, jacket` が出ました。精度は未評価です。

## 第2段階の更新: GUIからの実行

- メインGUIの「服装ワイルドカード」タブで、動画（1行1件）、出力ファイル、作業フォルダ、WDとSegFormerのフォルダ、FashionCLIP、1秒あたりの枚数・上限・閾値を指定して実行します。
- 処理は `scripts/backend/outfit_video_job.py`（Tk非依存）で行います。複数の動画の結果は、順序を無視して重複を除き、1つの出力ファイルに書きます。
- 確認（サンプル動画・Xvfb上のタブから実行）: 実モデルで `orange, jacket` が出力ファイルに書かれました（読み込みを含めて108秒）。
