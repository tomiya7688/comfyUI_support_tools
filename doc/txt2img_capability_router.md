# Txt2Img Capability Router 設計

[English](en/txt2img_capability_router.md) | [ドキュメント目次](README.md)

## 要約

Txt2Img Capability Router は、用途・利用可能VRAM・ライセンス条件・LoRA家系から、能力表（生成手法の宣言の並び）の中で使う生成手法を決定的に選ぶ純粋ロジックです。
本設計（Issue #348）の段階では、モデルの読込や生成の呼び出しは行いません。入力と出力だけを定義し、同じ入力からは常に同じ結果を返します。

- 実装: `src/comfyui_support_tools/shared/txt2img_capability_router.py`
- テスト: `tests/test_txt2img_capability_router.py`

## 背景と範囲

Txt2Img は「選んだ checkpoint へ prompt を投げる」だけの機能でした。用途ごとに最適なモデル家系は異なるため、1つの既定モデルを全用途へ強制しません。
まず「どの条件で、どの手法を候補にするか」を純粋ロジックとして固定し、実モデルの接続は後続に残します。

### 対象

- 能力宣言（`GenerationCapability`）: 手法ごとの用途・必要VRAM・商用利用可否・対応LoRA家系・状態・priority・ライセンス名
- 生成要求（`GenerationIntent`）: 用途・利用可能VRAM・商用必須・必須LoRA家系・手動指定
- 選択関数 `route_txt2img`: 条件判定、候補順、代替候補、除外理由の生成
- 手動指定（override）と、理由つきの「候補なし」結果

### 対象外（後続）

- 実モデルの読込・ComfyUI workflow の呼び出し・生成の実行
- 能力表の本番データ（各手法の実測VRAM・ライセンス確認）。本設計のテストは fixture のみを使う
- Prompt policy の切り替え、Cross-family Best-of-N、用途別 evaluator、benchmark 結果による recommended の自動更新
- 1つの手法を全用途で既定扱いすること（対象外）

## 要件

- 同じ prompt でも用途を変えると候補が変わる。
- 利用可能VRAMを超える手法は自動選択しない。
- 用途に対応する手法を、状態と priority に従って優先できる。
- 必須LoRA家系に対応しない手法は自動選択しない。
- 商用必須のとき、商用利用が許可されない手法は自動選択しない。
- 利用者が手動で手法を指定でき、その結果が自動結果より優先される。
- 条件を満たす候補が無い時は、例外にせず除外理由つきの結果を返す。

## 設計

### データモデル

| 型 | 役割 | 主な項目 |
| --- | --- | --- |
| `GenerationCapability` | 手法の能力宣言（不変） | `method_id`, `family`, `use_cases`, `min_vram_gb`, `commercial_use_allowed`, `lora_families`, `lifecycle`, `priority`, `license_name` |
| `GenerationIntent` | 生成要求（不変） | `use_case`, `available_vram_gb`, `commercial_required`, `required_lora_family`, `manual_method_id` |
| `RouteResult` | 選択結果（不変） | `selected_method_id`, `source`, `fallback_method_ids`, `rejected`, `reason` |

- `lifecycle` は `recommended` / `supported` / `experimental` / `legacy` / `discovered` / `unavailable` のいずれか。
- `discovered`（未検証）と `unavailable`（利用不可）は自動選択の対象外です。手動指定では選べます（未達条件は理由に残ります）。
- 能力宣言の不正（識別子が空、用途が空、必要VRAMが負、未知の状態）と、要求の不正（用途が空、利用可能VRAMが負）は `ValueError` にします。

### 選択規則

1. 能力表を識別子で整理する。同じ識別子が2件以上あれば `ValueError`。
2. 手動指定（`manual_method_id`）がある場合:
   - 能力表にあればその手法を採用する（`source = manual`）。代替候補は持たない。
   - 条件（用途・VRAM・商用・LoRA・状態）に未達があれば、理由（reason）に未達条件を書く。
   - 能力表に無ければ `source = none` と理由を返す。
3. 手動指定が無い場合、各手法を次の条件で判定する。
   - 状態が `discovered` / `unavailable` でない。
   - `use_case` が `use_cases` に含まれる。
   - `min_vram_gb <= available_vram_gb`。
   - `commercial_required` のとき `commercial_use_allowed` が真。
   - `required_lora_family` があれば `lora_families` に含まれる。
4. 全条件を満たす手法を候補とし、次の順に並べる（ソートキー）。
   - 状態の順位: `recommended` → `supported` → `experimental` → `legacy`
   - `priority` の昇順（小さいほど先）
   - `method_id` の昇順（同点時の最終規則）
5. 先頭を選び（`source = auto`）、残りを `fallback_method_ids` の順で代替候補にする。
6. 候補が無い時は `source = none`、`selected_method_id = None` とし、各手法の除外理由（`rejected`、識別子の昇順）と説明を返す。能力表が空の時も同様に理由を返す。

同じ能力表の並び順を変えても結果は変わります（テストで確認）。

### 結果の読み方

- `source`: `auto`（自動で選んだ）、`manual`（手動指定）、`none`（選べなかった）
- `rejected`: 除外された手法と、満たさなかった条件を `; ` で連結した文字列
- `reason`: 利用者へ表示する説明文

## 検証

- 単体テスト `tests/test_txt2img_capability_router.py` で次を確認する。
  - 同じ資源条件でも用途により候補が変わる。
  - 低VRAMで大規模手法を選ばない。
  - タイポグラフィ・アニメ・LoRA家系の指定で該当手法を優先・限定できる。
  - 商用必須で非商用手法を除外する。
  - 同点時の順序、代替候補の順序、状態の優先順位。
  - 候補なし・能力表が空・手動指定の不一致が例外でなく理由つきで返る。
  - 重複・不正な宣言が `ValueError` になる。
- 実モデルでの生成品質・VRAM実測は本段階では未確認です。能力表の値（VRAM、ライセンス）は後続で実測と照合します。

## 関連

- #21 ComfyUI default flow / model family
- #266 Qwen-Image（能力表への登録は後続）
- #267 Workflow Preset Library
- #252 ライセンス manifest（ライセンス判定の入力元。後続で接続）
- #20 / #243 評価（用途別 evaluator は後続）
