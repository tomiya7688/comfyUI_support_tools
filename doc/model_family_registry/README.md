# モデル家族判定の署名ルール・registry（純粋ロジック）

[English](../../en/model_family_registry/README.md)

## 要約

Issue #443（Model Family Evidence Registry）の第1段階として、tensor名とshapeの署名を「登録されるデータ」として表し、与えられた `tensor名→shape` の対応だけから家族を判定する純粋ロジックを提供します。ファイル・torch・safetensorsを読まず、既存の判定関数（`shared/tensor_model_signals.py`）も変更しません。既存の呼び出し元の移行は後続の段階で行います。

## 背景

`shared/tensor_model_signals.py` は SD1.5 / SDXL / FLUX / Anima 等の tensor 名・shape を判定関数へ直接書いています。新しい家族や変種を追加するたびに、共通関数の条件分岐と固定値を編集する必要があります。本段階では、判定の材料を「版付きの宣言データ」へ分け、登録だけで家族を追加できる土台を作ります。

## 既存の関連実装との関係

- `shared/model_family_registry.py`（#522で導入済み）は、detector（`ModelFamilyDetector`）の契約と、証拠の強さ・由来・競合解決を提供します。モデル種別・パス・metadata・tensor shape を含む `ModelEvidenceInput` を入力にします。
- 本段階の `shared/family_signature_rules.py` は、その下位にある「tensor名・shapeの照合」だけを担う純粋データ層です。将来、`SignatureRuleRegistry` を1つの detector としてラップし、`model_family_registry` の `ModelFamilyDetectorRegistry` へ登録する想定です（後続の段階）。
- 両者は判定の入口を変えず、既存の `classify_model` の判定結果も変えません。

## 構成

| 要素 | 役割 |
| --- | --- |
| `SignatureClause` | tensor名の正規表現（全体一致）と期待shape（各次元は正の整数、または `ANY_DIM`）の組 |
| `SignatureRule` | `rule_id`・`family`・`version`・clause の列・適用種別（`kinds`）・説明を持つ不変データ |
| `match_rule(rule, shapes)` | ルールの全clauseに一致するtensor名を探し、`RuleMatch`（由来）を返す |
| `resolve_rule_matches(matches)` | 一致一覧を1つの家族判定結果（`FamilyRuleResult`）へ解決する |
| `SignatureRuleRegistry` | ルールを登録順に保持し、種別に応じて照合・解決する |

## 判定規則

1. ルールは全 clause が成立した時だけ一致します。clause は「いずれかの tensor 名が正規表現とshapeの両方を満たす」時に成立します。
2. 一致したtensor名が複数ある場合は、昇順で最小の名前を記録します（結果は入力だけで決まります）。
3. shape の値が list/tuple でない・空・bool を含む・0以下の次元を含む場合は、そのtensorは一致の候補にしません。
4. 適用種別（`kinds`）に含まれないルールは照合しません。`kinds=None` は全種別に適用します。
5. 解決は次の順です。
   - 一致が無ければ `unknown`（未登録の変種・変換済み・量子化済みの安全なfallback）。
   - 家族が2種類以上なら競合として `unknown`。理由に競合したルールを列挙します。
   - 家族が `unknown` だけのルールなら「認識したが非対応」として `unknown` を返します。
   - 単一の家族なら、その家族と一致したルールの `rule_id`・版を理由に含めて返します。

## 不変条件・検証

- `SignatureClause` は生成時に正規表現とshape形式を検証し、不正なら `ValueError` にします。
- `SignatureRule` は `rule_id`・`family` が空でないこと、`version` が1以上の整数であること、clause が空でないことを検証します。clause が空のルールは何にでも一致するため拒否します。
- `SignatureRuleRegistry.register` は `rule_id` の重複を拒否します。
- 入力の mapping は変更しません。同じ入力には常に同じ結果を返します。

## 拡張（新 family の追加）

新しい家族は、`SignatureRule` を作って `register` するだけで追加できます。判定関数の編集は不要です。テストでは、モジュールを編集せずに fixture の家族を登録し、既存の家族と競合・無関係に判定できることを確認します。

## 本段階で含めないもの

- 標準ルール（SD1.5 / SDXL / FLUX / Anima の署名）は登録しません。既存の判定を再現する標準ルールの定義は、後続の段階で既存の判定との回帰テストと合わせて行います。
- 実モデルのファイル読込・safetensors の解析・torch の利用はしません。
- GPU・実モデルを使った確認は行いません（未確認）。

## 残作業（移行手順）

1. 既存の `tensor_model_signals.py` の判定（SD/SDXL の UNet cross-attention、FLUX、Anima、transformer prefix）を `SignatureRule` の標準データへ写し、既存判定と同じ結果になる回帰テストを先に作る。
2. `SignatureRuleRegistry` を `model_family_registry` の detector としてラップし、`model_identity.py` の `classify_model` から登録して使う。判定文言と解決順序は従来どおり維持する。
3. 既存の `tensor_model_signals.py` の固定値・条件分岐を段階的に削除する（呼び出し元が全て移行してから）。
4. 量子化・変換済みの変種、architecture version、adapter target modules、text encoder 互換性を、新しい `SignatureRule` のデータとして順に追加する。
5. 正例・near-match の負例・曖昧例・競合の fixture を、家族ごとに必須にする。

## テスト

- `tests/test_family_signature_rules.py`: clause・rule の生成時検証、正例・near-match の負例・曖昧例の照合、未対応変種の unknown 化、競合の unknown 化、種別適用、重複 rule_id の拒否、fixture のみによる新 family の登録。
