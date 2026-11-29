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
