# Modern Trainer Adapter（architecture から adapter 種別を決める）

[English](../en/modern_trainer_adapter/README.md)

## 要約

最新の画像生成 architecture（FLUX.2、Qwen-Image 2.1 など）を、SimpleTuner・AI Toolkit・sd-scripts のどの trainer adapter で学習するかを決める親ページです。LoRA Generator に architecture ごとの if 分岐を増やさず、trainer 差を adapter に閉じ込めます。第1段階として実装済みなのは、architecture 名から adapter 種別を決める純粋な対応表と判定だけです。実際の学習実行、GPU、実モデルの確認、trainer 固有の config 変換は後続の段階に残します。

- 関連Issue: [#358](https://github.com/tomiya7688/comfyUI_support_tools/issues/358)
- 関連: #31 LoRA学習、#55 LoRA Generator、#21 model family、#266 Qwen-Image

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | architecture 名から adapter 種別を決める対応表・判定・単体テスト | 本PR |
| 2 | TrainerAdapter 契約、trainer 版の probe、support matrix | 後続 |
| 3 | SimpleTuner / AI Toolkit / sd-scripts の各 adapter と config 変換 | 後続 |
| 4 | smoke test（config 検証・1〜8 step 学習・checkpoint・sample） | 後続 |
| 5 | recipe provenance、trainer 更新時の capability 再検査 | 後続 |

## 段階1の判定

- 入力: architecture 名（大文字小文字・空白・`.` `_` `-` の差を無視して照合する）と、任意の手動固定 adapter。
- 出力: 採用 adapter 種別、対応 adapter の優先順一覧、判定理由。
- 対応表に無い architecture は `unsupported` にし、自動選択しません。
- 手動固定された adapter が対応表に無い場合は、別 adapter へ黙って切り替えず `unsupported` にします。
- 既存の家族値（`ModelFamily` の `sd1.5` / `sdxl` / `flux` / `anima`）を流用し、新しい architecture だけを追加します。FLUX.2 は dev と klein を別行にし、同じ preset を流用しません。
- 対応表の並びは、学習に使う trainer を決める仮の根拠です。trainer の実測や実モデル確認は行っていません（未確認）。

## 設計方針

- 判定は純粋関数で行い、trainer 呼び出し・ファイル I/O・GPU 利用をしない。
- trainer 名だけでなく architecture 単位で対応を決める。
- 対応しない組み合わせを黙って別経路へ流さない。

## 関連

- 実装: `src/comfyui_support_tools/shared/modern_trainer/adapter_routing.py`
- テスト: `tests/test_modern_trainer_adapter_routing.py`
- 既存の家族判定: `src/comfyui_support_tools/shared/model_identity.py`
