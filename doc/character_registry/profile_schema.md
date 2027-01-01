# Character Registry プロファイルschema

[English](profile-schema.en.md)

## この作業で追加した型

- CharacterReferenceImage は内容SHA-256から作るIDと元画像の絶対pathを保持します。参照onlyのため画像をprofile保存先へコピーせず、同じ内容の画像は同じIDになります。画像分類は `unknown`、`mixed_custom`、`outfit` のいずれかで、`outfit` のときだけoutfit IDを持ちます。`selected_for_training` はユーザーが明示的に学習候補へ含めたかを保持し、既定値は `false` です。
- `CharacterProfile` は表示名に依存しないstable `character_id`、identity候補、確認済み/除外trait、複数の衣装profile、参照画像ID、source provenance、UTC timestampsを保持します。
- `CharacterOutfitProfile` は外衣、衣服、アクセサリー、innerwear、visibility rule、手動で割り当てた参照画像ID、推定confidence、手動確認状態を保持します。
- `create_character_id()` はランダムな不透明IDを一度だけ生成します。表示名を変えても、既存IDを再生成しないでください。

既存JSONで画像分類fieldがない場合は `unknown`、`selected_for_training` fieldがない場合は `false` として読み込みます。Profileは衣装割当先が存在することと、割当画像IDが該当衣装の `source_image_ids` に含まれることを検証します。

両型はimmutable dataclassです。空の表示名、無効なID、重複outfit ID、不存在のdefault outfit参照、timezoneのない時刻を拒否します。confidenceは有限の0.0〜1.0の値に限ります。

## 保存形式

`CharacterProfileStore` は呼び出し側から明示されたstorage rootだけを使い、`<character_id>.json`としてschema version 1のJSONをatomicに保存/読込します。保存rootの既定pathやユーザーデータの探索はしません。アプリ設定から決めたpathを呼び出し側が渡します。JSONは未知version、壊れた型、root外path、profile fileのsymlinkを拒否します。

## 衣装の適用計画（純粋ロジック）

衣装差分の適用は `plan_outfit_application()` が決定的に計算します。判定カテゴリは `upper_body_clothing`、`lower_body_clothing`、`footwear`、`headwear`、`outerwear`、`innerwear`、`accessory` の固定順です。入力辞書の並びには依存しません。

- 呼び出し側が明示したカテゴリ（ユーザーの別衣装指定など）の登録特徴は `suppress` になります。他のカテゴリは影響を受けません。
- `innerwear` の特徴は常時promptへ入れず、`visibility` として隠し属性の判定へ渡します。
- 適用対象の重複は先頭の1件だけ残します。抑制されたカテゴリの特徴は、後続の適用対象を隠しません。
- 未知のカテゴリ、空文字、tuple以外の入力は拒否します。
- 登録時の検証（重複outfit ID、不存在のdefault outfit）は既存のProfile契約が行います。

どのフィールドがどのカテゴリに対応するかは呼び出し側が決めます。`garment_traits` は上半身と下半身の区別を持たないため、この計画では自動で振り分けません。

## 現在の境界

Profileの契約とJSON保存/読込、選択済み画像のreference-only保存、参照画像ごとの学習候補選択状態、衣装の適用計画（純粋ロジック）は利用できます。選択状態は保存されますが、trainerへの引き渡しや実際の学習処理は未接続です。画像のcopy/圧縮、画像内容の自動解析、Character Library UIでの保存済みprofile編集、prompt注入、既存呼び出し元からの適用計画の利用はまだ行いません。タグ候補を確定traitへ自動昇格させず、確認状態を呼び出し側が明示する設計です。
