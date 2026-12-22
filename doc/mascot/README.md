# マスコット Asset（データモデルと保存）

[English](../en/mascot/README.md)

## 要約

おばけ・動物・キャラクターグッズなど、人物ではないマスコットを、形状・代表色・質感・表情・小道具・差分で定義し、表示名に依存しない安定IDで保存・再読込するための基盤です。登録ロジック（作成・更新・改名、参照画像からの代表色抽出）は、純粋関数（`shared/mascot_registration.py`）として提供します。登録 UI（tkinter）は後続の残作業で、この段階では画面部品を作りません。

人物向けの Character Registry（[#455](https://github.com/tomiya7688/comfyUI_support_tools/issues/455)）とは別の登録単位です。人物の体型・衣装・インナー・年齢は持たず、Character Registry の内容は変更しません。

## 対象と範囲

Issue #529 の Required 1 段階目「データモデルと Store」、2 段階目「代表色の抽出、prompt builder、採用項目の一覧」、および 4 段階目の登録ロジック（UI を除く）を対象にします。

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | データモデル（`MascotProfile` と関連型）と JSON 保存/読込 | 完了 |
| 2 | 代表色の抽出（決定的な量子化）、prompt builder、採用項目の一覧 | 完了 |
| 3 | Run Manifest に記録する設定辞書（生成パイプラインへの組み込みは未実装） | 完了（辞書まで） |
| 4 | 登録ロジック（作成・更新・改名、参照画像の登録と代表色の抽出。純粋関数） | この PR |
| 4 の残り | 登録 UI（tkinter。Store と登録関数を呼ぶだけ） | 未実装（残作業） |
| 5 | 学習への接続 | 未実装 |

## データモデル

`MascotProfile` は不変（frozen dataclass）です。作成時に `create_mascot_id()` で一度だけ生成した `mascot_id` を主キーにし、表示名を変えても `mascot_id` は変わりません。

| 項目 | 型 | 内容 |
| --- | --- | --- |
| `mascot_id` | str | 安定ID。小文字英数字と `-_` の1〜64文字 |
| `display_name` | str | 表示名。空不可 |
| `kind` | `MascotKind` | `ghost` / `animal` / `object` / `creature` / `other`（既定 `other`） |
| `form` | `MascotForm` | 輪郭・サイズ感（列挙）、手足の数、足の有無、自由記述 |
| `palette` | tuple of `PaletteColor` | 代表色。`#RRGGBB`（大文字）と割合（0より大きく1以下）。最大8色。未指定は空 |
| `material` | `MascotMaterial` | 質感（列挙）と自由記述 |
| `expression` | `MascotExpression` | 目・口の形（列挙）と自由記述 |
| `accessories` | tuple of `MascotAccessory` | 小道具。名前、位置、任意の参照画像ID |
| `variants` | tuple of `MascotVariant` | 色違い・季節違い・ポーズ違いの差分。ID、名前、上書き項目 |
| `reference_image_ids` | tuple of str | 参照画像ID（`sha256-<64桁>`）。画像はコピーしません |
| `negative_terms` | tuple of str | 避けたい要素 |
| `provenance` | `MascotProvenance` | 作成元（`manual` / `imported`）、作成・更新時刻（timezone 付き UTC） |

列挙値の許容範囲は、コードの定数（`FORM_OUTLINE_VALUES` など）が正本です。未指定は空文字で表します。

## 検証規則

次の入力は `ValueError` で拒否します。

- 空または空白だけの表示名、不正な `mascot_id`
- `#RRGGBB` 形式でない色コード、0以下・1超・有限でない割合、代表色の件数超過
- 重複する `variant_id`、不正な差分の名前やID
- 参照画像IDや小道具の参照IDの形式違い、空の小道具名
- timezone の無い時刻、未知の作成元、列挙外の値

## 保存形式

`MascotProfileStore` は呼び出し側が渡した保存 root だけを使います。既定の保存先は持ちません。`root` が未指定または空の場合は拒否します。

- ファイル名は `<mascot_id>.json`、内容は `schema_version: 1` の JSON です。
- 保存は同じディレクトリの一時ファイルへ書き、fsync したうえで `os.replace` で置換します。途中で失敗した場合は既存ファイルを残し、一時ファイルを消します。
- 読込時は、未知の `schema_version`、壊れた JSON、ファイル名と `mascot_id` の不一致を明示的なエラーにします。root 外を指すパスと symlink は拒否します。
- 欠損項目は既定値で読みます（`palette` は空、`kind` は `other`、`provenance.source` は `manual`、その他の列は空）。作成・更新時刻は既定値で補わず、欠損はエラーにします。

## 代表色の抽出（段階2）

`extract_palette`（`shared/mascot_palette.py`）は、画素列から代表色を決定的に抽出する純粋関数です。

- 透明画素（alpha が `ignore_alpha_below`、既定 128 未満）を除外します。
- 各チャンネルを `quantize_bits`（既定 4bit）に量子化し、ビンの中心値を `#RRGGBB`（大文字）にします。量子化は、下位ビットを捨てたビン番号に、ビン幅の半分を足した値です（4bit の場合は、ビン番号 × 16 + 8）。
- 頻度は、有効画素に占める割合で表します。並べ方は、頻度の降順、同数は色コードの昇順です。入力の順番に依存しません。
- 上位 `max_colors` 色だけを返します。`max_colors` は 1 以上 `MAX_PALETTE_COLORS`（8）以下で、範囲外は `ValueError` です。
- 有効画素が 0 件（空入力や全透明）の場合は空タプルを返します。

`extract_palette_from_image`（`shared/mascot_palette_image.py`）は、Pillow で画像を開いて RGBA の画素列にし、`extract_palette` へ渡すだけの薄いアダプタです。Pillow は関数の中で読み込みます。存在しないパスは `FileNotFoundError` です。パスは `resolve()` で絶対化してから確認します。

## プロンプト展開（段階2）

`build_mascot_prompt(profile, variant_id=None, *, include_palette=True, max_palette_colors=3)`（`shared/mascot_prompt_builder.py`）は、`MascotPromptResult`（`prompt`、`negative_prompt`、`adopted`）を返す純粋関数です。処理順序は次の通り固定です。

1. `kind`
2. `form`（outline、size_impression、limb_count、has_feet、description の順）
3. `palette`（割合の降順、同割合は色コードの昇順で上位 `max_palette_colors` 色を `#RRGGBB` で採用）
4. `material`（finish、description の順）
5. `expression`（eyes、mouth、description の順）
6. 小道具（登録順。名前順にはしない）
7. 注記（variant の season、pose）

- 列挙値は、英語の固定語彙へ変換します（例: `cel_shaded` → `cel shading`）。対応表にない値は、自由記述としてそのまま扱います。
- `variant_id` を指定すると、その差分の代表色・質感・表情を上書きとして使います。差分の season と pose は注記に加えます。存在しない `variant_id` は `ValueError` です。
- 人物向けの語（body、outfit、underwear、age など）を含む自由記述は、タグに採用しません（採用一覧にも残しません）。
- `negative_prompt` は `negative_terms` を登録順のまま `, ` で連結します。この項目は人物語の除外対象にしていません。
- 同じ入力には、同じ `prompt`、`negative_prompt`、`adopted` を返します。
- 生成パラメータ（サイズ、steps など）は扱いません。#442 の Generation Parameter Resolver が担当します。

## 採用項目の記録

`adopted` は、プロンプトに採用した項目を採用順に並べた `AdoptedItem`（`contracts/mascot_prompt.py`）の一覧です。

| フィールド | 内容 |
| --- | --- |
| `field` | 項目名（例: `kind`、`form.outline`、`palette`、`material`、`expression.eyes`、`accessory:<name>`） |
| `value` | プロンプトに入れた値（変換後の語。代表色は `#RRGGBB`） |
| `source` | `profile`（マスコット本体）または `variant:<variant_id>`（差分による上書きと注記） |

## 人物向け項目を含まない理由

体型・衣装・インナー・年齢は、マスコットには意味がないため、スキーマに持たせません。テスト `test_profile_has_no_person_specific_fields` で、フィールド名にこれらの語が含まれないことを確認します。

## 段階3: Run Manifest への記録

`mascot_settings_for_manifest(mascot_id, variant_id, prompt_result)`（`shared/mascot_run_record.py`）は、マスコット生成の設定を `RunManifest.settings`（`contracts/run_manifest.py`）へ入れる辞書を返す純粋関数です。入力は変更しません。

| キー | 内容 |
| --- | --- |
| `mascot_id` | マスコットID（空または空白のみは `ValueError`） |
| `variant_id` | 差分ID（未指定は `None` のまま残す） |
| `mascot_prompt` | 展開したプロンプト（`prompt`） |
| `mascot_negative_prompt` | ネガティブプロンプト（`negative_prompt`） |
| `mascot_expansion` | 採用項目の一覧。採用順を保ち、`field`・`text`・`source` を持つ |

- 返す辞書はJSONに変換できる値だけで構成します。人物向けのキーは含みません。
- 生成パイプラインへの組み込み（呼び出し側での記録）は、この単位では行いません。組み込みには #442 の Generation Parameter Resolver が必要です。

## 段階4: 登録ロジック（純粋関数）

登録の処理は `shared/mascot_registration.py` にまとめます。ファイルへの保存は呼び出し側が `MascotProfileStore` で行い、この関数は入出力を持ちません（時刻は引数で受けます）。

- `register_mascot_profile(existing, *, now, display_name, kind, form, material, expression, accessories, variants, negative_terms)`
  - `existing` が `None` の場合は新規作成です。`mascot_id` を一度だけ生成し、作成元は `manual`、作成時刻と更新時刻を `now` にします。表示名は必須です。
  - `existing` がある場合は更新です。`mascot_id`、作成元、作成時刻、代表色は変えず、指定された項目だけ置き換えます（省略は既存値のまま）。更新時刻は `now` になります。
  - 改名は表示名の更新として扱います。`mascot_id` は変わりません。
  - `now` が作成時刻より前の場合、または timezone の無い時刻の場合は `ValueError` です。
  - 引数に代表色と人物向けの項目はありません。代表色は次の参照画像の登録でのみ決まります。
- `register_reference_image(profile, image_path, *, now, replace_palette, max_colors)`
  - 画像のバイト列の SHA-256 から参照画像ID（`sha256-<64桁>`、`CharacterReferenceImage` と同じ形式）を作り、`reference_image_ids` に追加します。画像はコピーしません。
  - 代表色は、まだ代表色が無い時、または `replace_palette=True` の時だけ、この画像から `extract_palette_from_image` で抽出した値にします。2枚目以降の画像では既存の代表色を保ちます（複数画像の色を混ぜる規則は、この段階では定めません）。
  - 同じ画像を再登録した場合、`replace_palette=False` なら入力と同じ内容を返します。
  - 存在しないパスは `FileNotFoundError`、空の内容、または画像として読めない内容は `ValueError` です。
- `reference_image_id_for_bytes(data)`: バイト列から参照画像IDを作る純粋関数です。空のバイト列は `ValueError` です。

どの関数も、同じ入力と同じ `now` に対して同じ結果を返します（`register_reference_image` は画像の内容だけに依存します）。

### 残作業（この段階の対象外）

- 登録 UI（tkinter）: 種別・形状・質感・表情・小道具を選択肢と自由記述で入力する画面。処理は持たず、`MascotProfileStore` と上記の登録関数を呼ぶだけにします（EXT003 準拠）。画面から代表色を手入力する欄は作りません。
- 登録の保存の組み立て（登録関数 → `MascotProfileStore.save`）の呼び出し側。
- 既存の代表色の再抽出の操作（`replace_palette=True` を UI から呼ぶ）。

## 未確認事項

- 実機での生成・表示は未確認です（生成は GPU 環境で行います。クラウドでは確認しません）。
- 代表色の抽出は、同じ入力に対する決定性と上限をテストで確認しています。実画像で見た目が妥当かは未確認です（生成と合わせて GPU 環境で確認します）。
