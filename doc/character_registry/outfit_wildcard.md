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
- 分類は `character_tag_taxonomy.classify_character_tag` を使います。分類語を増やすと、抽出結果も変わります。

## 未実装

- 動画からのフレーム抽出とタグ付け（第2段階）。
- GUI からの実行。
