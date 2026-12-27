# Anime / Illustration Txt2Img（family preset・prompt 変換・LoRA 互換ルーティング）

[English](../en/anime_txt2img/README.md)

## 要約

Anime / Illustration 生成を、general T2I モデルの単なる style preset ではなく、model family ごとの prompt 方針と LoRA 互換性を持つ独立した機能として扱います。段階1では、モデルを読み込まない**純粋ロジックとデータ**だけを実装します。対象は Animagine XL 4.0、Illustrious XL v2、NoobAI XL と、比較用の汎用自然文 family です。family の差分はコードへ散らさず、`family_presets.py` のデータとして保持します。実装は `src/comfyui_support_tools/shared/anime_txt2img/` にあり、Issue #350 に対応します。

> 数値（CFG・ステップ数・サンプラー）、品質タグ、rating タグ、ライセンス表記は**初期値であり未確認**です。各モデルカードでの確認は段階2以降の作業です。段階1の完了報告では「未確認」と扱います。

## 段階1の範囲

| 項目 | 段階1で実装 | 状態 |
| --- | --- | --- |
| family preset のデータモデル（`AnimeFamilyPreset`） | する | 実装済み |
| family 登録（`FAMILY_PRESETS`、ID の一覧と取得） | する | 実装済み |
| prompt 変換（タグ正規化、品質タグ配置、rating・自然文の除外、negative 合成） | する | 実装済み |
| LoRA 互換ルーティング（明示指定と必須LoRA、非互換への切り替え禁止） | する | 実装済み |
| 単体テスト | する | `tests/test_anime_txt2img_stage1.py` |

## 対象外（後段の段階で扱う）

- モデルの読み込み、GPU 推論、実画像での検証（未確認）。
- Pony 互換の prompt policy（Issue の候補のうち段階1では未登録）。
- 品質・ベンチマーク・速度を使う routing 優先順位（段階1の routing は明示指定、必須LoRA、候補の先頭の3規則だけ）。
- キャラ用途と背景用途で recommended が変わる規則（Character Generator #84、Landscape #56/#82 との接続）。
- benchmark（用途別セット、family 固有 prompt policy を考慮した比較）。
- user override の設定保存と UI 接続。UI への hard-code は行わない。
- Training / LoRA base の分離管理。
- 既存の Router（Issue #348 / PR #540）と presets（Issue #349）への変更。本段階では触れていません。

## データモデル: AnimeFamilyPreset

| フィールド | 意味 |
| --- | --- |
| `family_id` | 安定ID（例: `animagine_xl_4`）。LoRA 互換や明示指定の参照に使う |
| `display_name` / `lineage` | 表示名と系統の説明 |
| `native_resolution` | ネイティブ解像度（幅, 高さ） |
| `quality_tags` / `quality_position` | 品質タグと配置（`prefix` は先頭、`suffix` は末尾） |
| `negative_base_tags` | family 既定の negative タグ |
| `rating_tags` | 使える rating タグ。空なら rating 非対応 |
| `natural_language_supported` | 自然文 prompt を受け付けるか |
| `cfg_range` / `steps_range` | 推奨 CFG と推奨ステップ数の範囲（最小, 最大） |
| `recommended_sampler` | 推奨サンプラー名 |
| `license_text` | ライセンス表記（モデルカードで要確認） |
| `data_status` | 数値・タグの確認状態。段階1は `initial_unverified` |

不正な品質タグ位置、逆転した範囲、空の ID は `ValueError` にします。preset は `frozen` で、生成後に書き換えられません。

## prompt 変換: build_anime_prompt

入力 `PromptIntent`（タグ、自然文、rating、品質タグを付けるか、追加 negative）を、family preset に従って `PromptResult`（positive、negative、warnings）へ変換します。

1. タグは空白を整え小文字にし、空と重複を除く。並びは利用者の指定順を保つ。
2. rating が family で非対応なら警告して除外する。対応する一覧に無い値は `ValueError` にする。
3. 自然文が非対応 family なら警告して除外する。
4. 品質タグを preset の `quality_position` に従って先頭または末尾へ置く。rating は先頭に置く。
5. negative は family 既定の後ろに利用者の追加分を合成し、重複を除く。
6. positive と negative に同じタグがある場合は除去せず警告する。

モデル間で prompt を流用しないため、同じ入力でも family ごとに異なる文字列になります。

## LoRA 互換ルーティング: route_family

入力 `RoutingRequest`（明示指定の family、必須 LoRA の一覧、候補）から `RoutingDecision`（選んだ family、理由、除外された family）を返します。

1. 候補は未指定なら登録順の全 family。未登録の ID は `ValueError` にする。
2. 明示指定がある場合、その family が必須 LoRA と互換なら採用する。
3. 明示指定が非互換の場合は採用せず、**別 family へ切り替えず**に理由を返す（Acceptance「LoRA 指定時に非互換 family へ勝手に routing しない」）。
4. 明示指定が無い場合、必須 LoRA と互換な候補の先頭を採用する。
5. 互換な候補が無い場合は選ばず（`family_id` が None）、理由を返す。

## Acceptance の対応状況（Issue #350）

| 項目 | 段階1 |
| --- | --- |
| family ごとに適切な prompt policy へ変換できる | 達成（タグ系は品質タグ配置、汎用は自然文を扱う。数値は未確認） |
| LoRA 指定時に非互換 family へ勝手に routing しない | 達成（テストで確認） |
| general model と anime model を用途別に比較できる | 未了（benchmark は後段） |
| Character 用途と Background 用途で recommended が変わり得る | 未了（用途別規則は後段） |
| model family 更新時に UI hard-code 不要 | 達成の土台（データ登録のみで family を追加できる構造） |
| benchmark が family 固有 prompt policy を考慮する | 未了（後段） |

## 検証

- `tests/test_anime_txt2img_stage1.py` の単体テスト（データ検証、prompt 変換、routing）。
- モデルや GPU を使う確認は行っていないため、実画像の品質・タグの効き具合は**未確認**です。
