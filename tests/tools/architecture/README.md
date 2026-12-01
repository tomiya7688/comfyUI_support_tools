# Architecture boundary tests

These tests enforce that packaged applications/services communicate through APIs instead of sharing Python runtimes, virtual environments, modules, or internal script paths.

## Rules (ARCH001–ARCH005)

- ARCH001: runtime code imports another app's namespace directly.
- ARCH002: a runtime tab uses `sys.executable`.
- ARCH003: a PATH Python (`python`, `py`, and so on) is discovered or launched.
- ARCH004: `sys.executable` launches another app or script.
- ARCH005: a venv or runtime Python path (from `venv_python(...)` or a `python.exe` path expression) is passed to a launch call (`subprocess.*` or a function whose name indicates launching). Tracking is per function, in statement order; a reassignment inside an `if` or nested block never clears the taint. It follows assignments, lists or tuples, and wrapper calls such as `str(...)`; it does not follow the return value of other functions, and does not cross modules.

Existing violations that are not fixed yet are recorded in `tools/architecture/app_boundary_baseline.json` with a reason. Adding a new one fails the gate.

# アーキテクチャ境界テスト（日本語）

パッケージ済みのアプリやサービスが、Python実行環境・仮想環境・モジュール・内部のスクリプトパスを共有せず、APIで通信することを確認します。

## 規則（ARCH001〜ARCH005）

- ARCH001: 実行コードが別アプリの名前空間を直接 import する。
- ARCH002: 実行用のタブが `sys.executable` を使う。
- ARCH003: PATH の Python（`python`・`py` など）を探す、または起動する。
- ARCH004: `sys.executable` で別のアプリやスクリプトを起動する。
- ARCH005: venv または実行環境の Python のパス（`venv_python(...)` や `python.exe` のパスの式から得たもの）を、起動の呼び出し（`subprocess.*`、または起動を表す名前の関数）に渡す。関数ごとに、文の順に代入を追跡します。条件分岐や入れ子の中の代入は、危険を外しません。代入・リストやタプル・`str(...)` などの包む呼び出しを通ります。他の関数の戻り値は追跡せず、モジュールをまたぐ追跡もしません。

まだ解消していない既存の違反は、理由を付けて `tools/architecture/app_boundary_baseline.json` に記録します。新しい違反を追加すると、ゲートが失敗します。
