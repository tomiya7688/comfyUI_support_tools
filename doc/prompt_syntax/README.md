# Prompt構文のパーサー移行（親ページ）

[English](../../en/prompt_syntax/README.md)

## 要約

Prompt処理を、正規表現による文字列置換の積み重ねから、解析可能な内部表現（パーサーと内部ノード）へ段階的に移行する計画の親ページです。Issue [#4](https://github.com/tomiya7688/comfyUI_support_tools/issues/4) が対象です。第1段階として実装済みなのは、外部依存の無い純粋ロジック（内部ノード・パーサー・展開・構文エラーの位置付き検出）だけです。既存の呼び出し側（Random Image、Prompt生成、Brace/Wildcard Check、UI）は置き換えず、従来の経路を残します。

- パーサーと展開の詳細: [Prompt構文のパーサーと展開（純粋ロジック）](parser.md)

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 内部ノード、パーサー（通常タグ・`{a\|b}`・`__name__`・`<lora:...>`）、展開、構文エラーの位置付き検出 | 本PR |
| 2 | 既存呼び出し側（Random Image / Prompt生成 / Brace・Wildcard Check）を新パーサーへ接続し、互換モードで比較する | 後続 |
| 3 | Negative Prompt、Additional wildcard、Action wildcard の評価順を内部表現へ載せる | 後続 |
| 4 | 将来のコマンド・変数・関数構文の追加 | 後続 |
| 5 | UI（エラー位置の表示、Tag編集との統合） | 後続 |

## 設計方針

- 従来の文字列置換を置き換える前に、同じ入力で同じ展開結果になることを純粋ロジックのテストで確認する。
- 解析（文字列→ノード）と展開（ノード→文字列）を分け、解析結果は不変（frozen）にする。
- 乱数は選択関数へ閉じ込め、同じ選択列からは必ず同じ結果になるようにする。
- 構文の誤りは行・列付きで報告する。閉じていない `__` や `<lora:` は、従来どおり通常の文字として扱う。

## 範囲外（段階1でやらないこと）

- 既存の `expand_prompt_text`（`applications/wildcard_prompt_resolution`）や呼び出し側の置換。
- UI、Job Queue、設定の保存形式の変更。
- 生成モデル、GPU、実モデルを使う処理。
- コマンド・変数・関数構文の実装（ノード型への追加のみ後続で行う）。

## 関連

- 元Issue: [#4](https://github.com/tomiya7688/comfyUI_support_tools/issues/4)
- テスト: `tests/test_prompt_syntax.py`
