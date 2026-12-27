# subprocess系タブの共通CPU制限（純粋ロジック）— #33

[English](../en/cpu_limit/README.md)

## 要約

subprocessを使う各タブのCPU制限が、設定の形式・検証・既定値・適用計画で食い違わないように共通化する設計の親ページです。第1段階として実装済みなのは、設定データ型（`CpuLimitSettings`）、コア数文字列の検証（`parse_cpu_cores`）、適用計画への変換（`build_affinity_plan`）の純粋ロジックだけです。UI、実際のプロセス起動、OS呼び出し（`SetProcessAffinityMask` など）、既存タブの差し替えは後続の段階に残します。

- 関連Issue: [#33](https://github.com/tomiya7688/comfyUI_support_tools/issues/33)

## 設定形式（段階1で決めた内容）

- 指定は「使用するCPU論理数（コア数）」の1つだけにします。CPU使用率は既存のどのタブも使っておらず、今回は採用しません。
- 保存キーは既存タブ（動画再エンコード、FFmpeg修復、YouTube取得、東華エンハンサーなど）と同じ `cpu_cores` です。既存のプリセットをそのまま読めます。
- 空欄は無制限です。既存の動作と同じです。
- 数値は ASCII の数字だけを受け付けます。0以下、符号、小数、全角数字、下線を含む入力は不正として扱います。既存の `core_count` は0を1へ丸めていましたが、この段階では不正入力として拒否します。
- 論理CPU数を超える指定は論理CPU数へ丸めます（既存と同じ）。さらに単一のprocessor groupで表せる64を上限とします。
- 適用計画は `none` / `apply` / `unsupported` / `invalid` の4状態で返します。`apply` 以外では制限を適用しません。非対応OSと不正入力は、制限を黙って無視せず、状態と説明で呼び出し側へ返します。

## 構成

| 部品 | 場所 | 役割 |
| --- | --- | --- |
| 設定契約 | `shared/contracts/cpu_limit_settings.py` | frozen dataclass `CpuLimitSettings`。`from_preset(values, current)` と `to_preset()` を持つ |
| 純粋ロジック | `shared/cpu_limit/affinity_plan.py` | `parse_cpu_cores`、`AffinityPlan`、`build_affinity_plan`。OS名と論理CPU数は引数で受け取る |

- 論理CPU数とOS名を関数内で読まないため、テストはどの環境でも同じ結果になります。
- 純粋ロジックは Tkinter・プロセス起動・OS呼び出しを持ちません。

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | 設定データ型、コア数の検証、適用計画（affinity mask）の純粋ロジック | 本PR |
| 2 | 共通CPU制限GUI widget（`cpu_cores` 入力欄）を作り、タブから設定契約を使う | 後続 |
| 3 | OS依存のaffinity適用（Windows の `SetProcessAffinityMask`）を適用計画から呼ぶ薄いadapterを作る | 後続 |
| 4 | 各subprocess系タブへ段階的に適用し、preset / last settings へ保存する | 後続 |

## 範囲外（段階1で扱わないこと）

- UI（widget、タブへの配置、表示）。
- 実際のプロセス起動と、起動後の `SetProcessAffinityMask` などOS依存の呼び出し。
- 既存タブ（`scripts/tabs/*.py`、`scripts/backend/process_cpu_limiter.py`）の差し替え。既存の `ProcessCpuLimiter` は変更していません。
- 既存タブのプリセット保存への接続。
- CPU使用率による制限。

## 関連

- 実装: `src/comfyui_support_tools/shared/contracts/cpu_limit_settings.py`、`src/comfyui_support_tools/shared/cpu_limit/affinity_plan.py`
- テスト: `tests/test_cpu_limit_affinity_plan.py`
- 処理設定契約: [処理設定契約（GUI状態との分離）](../gui/settings_contract.md)
