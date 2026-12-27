# Touka Interactive Guidance ヒント（第1段階：純粋ロジック）

[English](../en/touka/guidance_hints.md)

## 要約

Touka の Interactive Guidance（Issue #344）のうち、点・線・カテゴリのヒントを検証して不変データとして保持し、ヒントから画素ごとの重み付きガイド配列を作る純粋関数だけを提供します。GUI、画像の読み書き、モデル推論は含みません。ヒントは hard truth ではなく、後段で使う重み付きの prior として扱います。

## 対象と範囲

| 項目 | 本段階の扱い |
| --- | --- |
| 点ヒント（表面・隠れた物体・背景・輪郭） | 実装済み（`PointHint`） |
| 線ヒント（表面・隠れた領域・除外・輪郭、Bresenhamで画素化） | 実装済み（`LineHint`） |
| カテゴリヒント（暫定の許可名） | 実装済み（`CategoryHint`、ガイドにはカテゴリ名として通すのみ） |
| ヒントからの画素ごとのガイド配列 | 実装済み（`build_guidance_map`、`GuidanceMap`） |
| 色サンプル点、既知の素材・色域・対称性などの Semantic ヒント | 範囲外（後続） |
| Observation Analyzer・候補生成・候補スコアリングへの統合 | 範囲外（後続） |
| 矛盾検出（ヒントと観測の不一致の警告） | 範囲外（後続） |
| GUI（点・スクリブル入力、Undo、カテゴリ選択、低confidence時の提案） | 範囲外（後続） |
| ヒントの履歴保存・ベンチマーク比較 | 範囲外（後続） |

実装ファイル: `src/comfyui_support_tools/shared/touka_guidance_hints.py`。テスト: `tests/test_touka_guidance_hints.py`。

## データ契約

- `PointHint(x, y, kind, weight=1.0)`: 1画素の座標。`kind` は `surface` / `hidden` / `background` / `edge` のいずれか。
- `LineHint(points, kind, weight=1.0)`: `(x, y)` の点列（1点以上）。隣り合う点を整数の直線で結ぶ。`kind` は `surface` / `hidden` / `exclude` / `contour` のいずれか。
- `CategoryHint(name)`: `clothing` / `hair` / `face` / `body` / `accessory` / `object` / `other` のいずれか（暫定）。
- `GuidanceHints(points, lines, category)`: 上記をまとめた不変の入力。
- `weight` は 0 より大きく 1 以下の数値です。NaN、無限大、bool は拒否します。
- 全フィールドは生成後に変更できません（frozen）。

## ガイド配列

`build_guidance_map(width, height, hints)` は `GuidanceMap` を返します。各チャンネルは行優先の `tuple[float, ...]`（長さは幅×高さ）で、値は 0 以上 1 以下です。

| 種類 | 出力チャンネル |
| --- | --- |
| 点: surface / hidden | object |
| 点: background | background |
| 点: edge | contour |
| 線: surface / hidden | object |
| 線: exclude | background |
| 線: contour | contour |

- 1画素に複数のヒントが当たる場合は、各チャンネルで重みの最大値を採ります。最大値で合成するため、ヒントの並び順に結果が依存しません。
- 点や線に当たらない画素は 0 です。全ヒントが空なら全画素 0 となり、完全自動と同じ入力条件になります。
- 反対の種類（object と background）が同じ画素に当たる矛盾は、本段階では検出せず両方の値を保持します。矛盾検出は後続で扱います。

## 検証

- 座標が `0 <= x < width`、`0 <= y < height` の範囲外なら `ValueError` で拒否します。全ヒントの座標を描画前に確認するため、一部だけ描かれた結果は残りません。
- 種類・カテゴリ名・重み・座標の型を、生成時（`__post_init__`）に検証します。

## 決定性と副作用

- 同じ画像寸法と同じヒントからは、常に同じ `GuidanceMap` を返します。乱数、時刻、外部状態に依存しません。
- 入力のヒントは変更しません。画像・ファイル・モデルには一切触れません。

## テスト

`tests/test_touka_guidance_hints.py` で次を確認します。

- 範囲外の点・線の点が拒否されること。
- 同じ入力で同じ結果になること。
- ヒントの並び順を変えても結果が同じであること。
- 空のヒントで全画素 0 になること。
- 種類ごとに正しいチャンネルへ描かれること。
- 線が隣り合う点の間を画素で連結すること。
- 不正な種類・重み（NaN を含む）・空の線・bool座標・未知のカテゴリが拒否されること。
- ヒントとガイドが生成後に変更できないこと。

## 後続

- Observation Analyzer と候補生成への統合、候補ranking/shape の変化の評価（Issue #344 の Acceptance）。
- 矛盾検出、低confidence時のヒント提案、GUI 入力。
- 関連: #14 Touka基本推論、#65 Shape/Appearance refinement、#81 Multi-Method Ensemble、#16 Auto compute / confidence。
