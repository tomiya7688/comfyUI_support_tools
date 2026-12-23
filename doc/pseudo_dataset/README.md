# 少数画像向け擬似データセット拡張（親ページ）

[English](../en/pseudo_dataset/README.md)

## 要約

1〜5枚程度の少数画像しかない場合に、補助生成で擬似データセットを作り、LoRA 学習へ接続するための親ページです。生成した擬似画像は無条件に採用せず、評価と除外を通したものだけを学習に使う方針です。第1段階として実装済みなのは、擬似サンプルの計画（ON/OFF・枚数上限・比率制御・決定的な順序と seed）と、元画像・擬似サンプルを出自付きで並べる組み立ての純粋ロジックだけです。画像生成、品質評価、除外、可視化、学習接続は後続に残します。

- 関連Issue: [#279](https://github.com/tomiya7688/comfyUI_support_tools/issues/279)（親: #274）
- 計画と組み立ての詳細: [擬似データ拡張の計画（純粋ロジック）](expansion_plan.md)

## 目的のパイプライン

```text
reference images
 -> segmentation / caption / target analysis
 -> controlled variation generation
 -> identity/style evaluation
 -> bad sample rejection
 -> pseudo dataset
 -> LoRA training
```

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 擬似サンプルの計画（ON/OFF・上限・比率）、決定的な組み立て、出自の記録 | 本PR |
| 2 | 生成バックエンドの抽象化、画像生成の呼び出し | 後続 |
| 3 | 評価（identity / target attribute / artifact / 多様性 / style）と不良サンプルの除外 | 後続 |
| 4 | one-shot / low-shot 学習への接続、original/synthetic 比率の学習側適用 | 後続 |
| 5 | 拡張結果の可視化、synthetic provenance の保存（manifest への永続化） | 後続 |

## 設計上の約束

- 画像生成、学習、GPU、通信を段階1では行いません。
- 同じ入力からは必ず同じ計画と seed を返します。
- 擬似サンプルは元画像と区別できるよう、出自（`original` / `synthetic`）と生成元を必ず持ちます。
- 既定は拡張OFFです。
