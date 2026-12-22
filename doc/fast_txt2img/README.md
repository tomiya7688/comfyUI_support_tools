# Fast / Low-VRAM Txt2Img（高速・低VRAMの Txt2Img）

[English](../en/fast_txt2img/README.md)

## 要約

8〜16GB級GPU や高速プレビュー向けに、品質を捨てずに生成速度・VRAM・反復速度を優先する Txt2Img のプリセットを扱う機能の親ページです。第1段階として実装済みなのは、プリセットの静的データ、用途とVRAM予算からの自動選択規則、VRAM区分の判定だけの純粋ロジックです。モデル読み込み、GPU 推論、workflow 接続、GUI、ベンチマーク計測は後続の段階に残します。

- 関連Issue: [#349](https://github.com/tomiya7688/comfyUI_support_tools/issues/349)
- 関連: Txt2Img Capability Router（#348、PR #540）。本段階は router を変更せず、独立したモジュールとして置きます。

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | プリセットの data model、VRAM区分、用途・VRAM予算・優先度による選択規則（純粋ロジック） | 本PR |
| 2 | FLUX.2 [klein] 4B の workflow / backend 接続（蒸留版の4-step 推論） | 後続 |
| 3 | Sana 系の workflow / backend 接続（4-bit 経路を含む） | 後続 |
| 4 | resource profile の実測（GPU VRAM・RAM・CUDA/backend・量子化対応・導入状態の検出） | 後続 |
| 5 | Draft -> HQ handoff（Top-K の候補を高品質モデルへ送る） | 後続 |
| 6 | batch candidate mode、cheap evaluator 連携 | 後続 |
| 7 | 速度・VRAM のベンチマークと履歴化（first image latency、images/min、peak VRAM など） | 後続 |
| 8 | fallback（互換の加速 workflow への退避）、Preset Library 登録、GUI で速度/品質を選ぶ UI | 後続 |

## 設計方針

- 候補は静的データ（immutable dataclass）として持ち、モデルを読み込まない。
- 量子化版は品質が同じだと仮定せず、variant ごとに計測対象とする（`benchmark_status` は既定で未計測）。
- 選択は決定的に行う。速度優先は steps と VRAM の小さい候補、品質優先は品質評価の高い候補を、予算内から選ぶ。
- Fast 用途で高品質モデルを無理に offload し続ける設計にしない。候補が無い時は `no_fit` と理由を返し、退避方法は後続段階で決める。
- VRAM 区分は Issue の区分（<=8GB、8〜12GB、12〜16GB、>16GB）に合わせ、上限ちょうどは下の区分に含める。

## プリセット選択の規則

1. 用途（即時プレビュー、プロンプト反復、バッチ下書き、大解像度下書き）に対応する候補を抽出する。
2. VRAM 予算（GB）以内の必要VRAMを持つ候補に絞る。
3. 優先度で並べ、先頭を選ぶ。
   - `speed`: steps の少ない順、次に必要VRAMの小さい順、最後に ID 順。
   - `quality`: 品質評価の高い順、次に steps、必要VRAM、ID の順。
4. 候補が無ければ `no_fit` を返し、理由に不足の内容を入れる。

## 初期カタログの扱い

初期カタログ（`FAST_PRESET_CATALOG`）は、FLUX.2 [klein] 4B 蒸留版（bf16 / fp8）と Sana 系（Sana-Sprint、Sana-1.5、4-bit）の設計上の候補です。必要VRAM・steps・品質評価は **設計上の目安であり、実測ではありません**。公式の推奨値や実機での計測は後続段階で確認します。

## 未確認事項

- 実モデルの推論、VRAM 使用量、速度、画質の実測は未確認です。
- 量子化版（fp8 / 4-bit）の品質が bf16 と同等かは未確認です。
- Sana-Sprint の steps の推奨値は未確認です。

## 関連

- 実装: `src/comfyui_support_tools/shared/fast_txt2img/presets.py`
- テスト: `tests/test_fast_txt2img_presets.py`
- Issue #349 の完了条件のうち、本段階で満たすのは「用途とVRAM予算から候補を自動選択する規則」の純粋ロジックと単体テストです。Acceptance の残り（HQ への引き継ぎ、履歴化、速度/品質の UI 選択、HQ を無理に offload しない実装）は後続段階です。
