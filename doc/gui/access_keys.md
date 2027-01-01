# Alt系アクセスキー（Mnemonic）設計 (Issue #285)

## 要約

新GUIを、Alt + 文字キーによるアクセスキー（Mnemonic）操作へ対応させるための設計です。
段階1では、アクセスキーの割当・同一scope内の重複と予約キーとの衝突検出・表示用ラベル生成・キーからAction IDへの解決を、Tkに依存しない純粋関数として実装します。
Tkウィジェットへの配線（Alt押下時の表示、Menuへの適用、focus移動）は後続段階です。

## 段階1の範囲

- 対象: `src/comfyui_support_tools/applications/main_gui/ui/processing/access_key_processing.py`
- 含む: アクセスキーの正規化、衝突検出、キーからAction IDへの解決、表示ラベル（下線位置または「ラベル(キー)」形式）の生成
- 含まない（後続）: Tkへの配線、Alt押下時の表示、Menu / Panel / Dialogへの割当、focus管理、GUI実機確認

## 割当方針

- アクセスキーは英字1文字または数字1文字（大文字へ正規化して扱う）。`F10` などの機能キーや記号は対象外。
- 衝突判定は scope（例: `menu`, `panel`）ごとに行う。異なるscopeで同じ文字を使うことは許可する。
- 同一scopeで同じキーを2件以上の定義に割り当てた場合は `duplicate` として検出する。
- 予約キーは呼び出し側が `reserved` として渡す。既定は空集合で、OS慣習の確認は後続で行う。
- 定義は `AccessKeySpec`（scope, action_id, label, access_key, enabled）で持ち、表示名と操作の識別子（action_id）を分離する。UI言語が変わっても action_id は変えない。

## 表示方針

- ラベル内にキー文字があれば、その位置へ下線を引く（Tkの `underline` 相当の位置を返す）。
- 無ければ「ラベル(キー)」を付ける。例: `ファイル` + `F` → `ファイル(F)`。
- 「Alt押下中のみ表示」などの表示タイミングは後続のGUI段階で決める。

## 解決方針（#225 の Architecture に従う）

```text
Keyboard / Alt Event
 -> resolve_access_key(specs, scope, key)
 -> Action ID
 -> UI Commander（マウス操作と同じ経路）
 -> 実際のAction
```

- 無効化された定義（`enabled=False`）は解決しない。
- 同一scopeで複数の定義が一致した場合は `ValueError` とする（衝突検出で事前に拒否する前提）。

## 公開API

| 名前 | 役割 |
| --- | --- |
| `AccessKeySpec` | アクセスキー定義 |
| `normalize_access_key(value)` | 大文字1文字へ正規化し、不正なら `ValueError` |
| `find_access_key_conflicts(specs, reserved)` | duplicate / reserved の衝突一覧を返す |
| `resolve_access_key(specs, scope, access_key)` | Action IDを返す（解決できなければ None） |
| `display_access_key_label(label, access_key)` | 表示文字列と下線位置を返す |

## テスト

- `tests/test_access_key_processing.py`（Tk非依存の単体テスト）
- GUI実機でのAlt操作、日本語フォントでの表示確認は未確認（後続段階）。

## 未解決（後続）

- Menu（File / Edit / View / Tools / Help）への割当とAlt押下時の表示
- Library / Media Browser / Inspector / Job Queue へのfocus移動
- OS予約キーの確認（platform-specific conflict）
- disabled / hidden Actionの扱いをGUIへ反映する部分
