# Architecture boundary tests

These tests enforce that packaged applications/services communicate through APIs instead of sharing Python runtimes, virtual environments, modules, or internal script paths.

## Rules (ARCH001–ARCH006)

- ARCH001: runtime code imports another app's namespace directly.
- ARCH002: a runtime tab uses `sys.executable`.
- ARCH003: a PATH Python (`python`, `py`, and so on) is discovered or launched.
- ARCH004: `sys.executable` launches another app or script.
- ARCH005: a venv or runtime Python path (from `venv_python(...)` or a `python.exe` path expression) is passed to a launch call (`subprocess.*` or a function whose name indicates launching). Tracking is per function, in statement order; a reassignment inside an `if` or nested block never clears the taint. It follows assignments, lists or tuples, and wrapper calls such as `str(...)`. The return value of a helper that receives the path is followed when the helper's name does not indicate launching (for example `build_cmd(...)`); a helper whose name does indicate launching (for example `build_launch_command(...)`) is itself flagged instead. It does not cross modules.
- ARCH006: `sys.path` / `site.addsitedir` adds another environment's venv or site-packages path (a literal string containing a `venv`, `.venv`, or `site-packages` segment). Adding the app's own root (for example `Path(__file__)`) is allowed.

Existing violations that are not fixed yet are recorded in `tools/architecture/app_boundary_baseline.json` with a reason. Adding a new one fails the gate.

### ARCH005 known limits

ARCH005 is a static, name-based approximation that runs per scope. The following cases are known gaps and are not detected:

- Subprocess functions imported by name (for example `from subprocess import check_output`) are not resolved to `subprocess.*`.
- A path built across several assignments keeps the interpreter taint of the Python name but not its directory provenance, so a path such as `bin_dir / 'python'` split across assignments may be missed.
- A generator expression's body effects are not carried forward, even when a consuming call (for example `list(...)`) exhausts it immediately.
- `with_name(...)` and `with_suffix(...)` are not evaluated against the final filename of a path that is built inline, so an interpreter filename created that way may be missed.
- Mutations are tracked by name rather than by object identity. A loop that rebinds its iterable and then mutates the new container may be flagged (a possible false positive).
- Values returned from other functions and flows across modules are not followed.
- Only `contextlib.suppress(...)` is treated as suppressing an exception. Another context manager whose `__exit__` suppresses an exception is not known statically, so code after such a block is not reached by the exception path.
- In a chained assignment (`a = b[...] = value`), a later target's subscript or attribute expression is evaluated against the state from before the statement, so a name rebound by an earlier target in the same statement may be read with its old value.
- A path-producing call that wraps an argument (for example `' '.join([str(python), (python := 'other.py')])`) reconstructs the argument's taint from the final bindings, so an interpreter captured earlier in the argument may be missed.
- An exception-type expression that rebinds a name is evaluated, but the binding is not carried into the following `except` handlers when the exception does not match. An interpreter captured there may therefore be missed by a later handler.
- Only a direct string literal passed with `shell=True` is checked for a Python interpreter path in its first token. A command string held in a variable and then passed with `shell=True` is not classified, so `cmd = '/tmp/venv/bin/python other.py'; subprocess.Popen(cmd, shell=True)` may be missed. Checking every string constant would also flag ordinary message arguments, so this case is accepted as a known limit.
- A mutable container that is inserted into another container by a method call (for example `commands.append(command)`) is not linked to the container, so a later mutation of `command` may not reach a launch of `commands[0]`. Aliases created by assignment, subscript, attribute, and literal are tracked; a method-call insertion is not.

### ARCH003 (shell commands) and ARCH006 known limits

- A shell command string held in a variable, or built with an f-string, is not checked by `os.system`, `os.popen`, or `shell=True` for a Python command.
- `sys.path` changes made through a variable, through `sys.path += [...]`, or through a `.pth` file are not checked by ARCH006. ARCH006 only checks a literal string argument that contains a venv or site-packages segment.
- A `.py` file passed directly as the first element of a launch argument, without an interpreter, is not checked. This is accepted as a known limit.
- Reading or writing another app's internal directory through a path (for example `open("../other_app/config.json")`) is not detected. The checker does not know each app's root directory, and a check would flag the allowed `user_data` paths.

# アーキテクチャ境界テスト（日本語）

パッケージ済みのアプリやサービスが、Python実行環境・仮想環境・モジュール・内部のスクリプトパスを共有せず、APIで通信することを確認します。

## 規則（ARCH001〜ARCH006）

- ARCH001: 実行コードが別アプリの名前空間を直接 import する。
- ARCH002: 実行用のタブが `sys.executable` を使う。
- ARCH003: PATH の Python（`python`・`py` など）を探す、または起動する。
- ARCH004: `sys.executable` で別のアプリやスクリプトを起動する。
- ARCH005: venv または実行環境の Python のパス（`venv_python(...)` や `python.exe` のパスの式から得たもの）を、起動の呼び出し（`subprocess.*`、または起動を表す名前の関数）に渡す。関数ごとに、文の順に代入を追跡します。条件分岐や入れ子の中の代入は、危険を外しません。代入・リストやタプル・`str(...)` などの包む呼び出しを通ります。危険なパスを受け取った組み立て関数の戻り値も、名前が起動を表さない（例: `build_cmd(...)`）場合は追跡します。起動を表す名前の関数（例: `build_launch_command(...)`）は、その呼び出し自体を違反にします。モジュールをまたぐ追跡はしません。
- ARCH006: `sys.path`・`site.addsitedir` に、別環境の venv や site-packages のパス（`venv`・`.venv`・`site-packages` の区切り付きの語を含む文字列）を追加する。自アプリの場所（`Path(__file__)` など）を追加するのは許可する。

まだ解消していない既存の違反は、理由を付けて `tools/architecture/app_boundary_baseline.json` に記録します。新しい違反を追加すると、ゲートが失敗します。

### ARCH005 の既知の限界

ARCH005 は、関数の範囲ごとに名前で追う静的な近似です。次の場合は検出しません（既知の抜け）。

- 名前で取り込んだ subprocess の関数（例: `from subprocess import check_output`）を、`subprocess.*` として扱わない。
- 複数の代入に分けて組んだパスは、Python の名前の危険は引き継ぐが、ディレクトリの由来は引き継がない。そのため、代入に分けた `bin_dir / 'python'` を見逃すことがある。
- ジェネレータ式の本体の効果は、`list(...)` のように即座に消費する呼び出しがあっても後へ伝えない。
- 組み立てた式に対する `with_name(...)`・`with_suffix(...)` は、結果のファイル名を判定しない。そのため、その方法で作った実行ファイル名を見逃すことがある。
- 中身の変更は、オブジェクトではなく名前で追う。反復対象を付け替えてから新しい容器を変える繰り返しは、危険と判定することがある（誤検出の可能性）。
- 他の関数の戻り値と、モジュールをまたぐ流れは追わない。
- 例外を抑止する文脈マネージャは、`contextlib.suppress(...)` だけを扱う。他の文脈マネージャの `__exit__` が例外を抑止するかは静的には分からないため、抑止された後の経路は追わない。
- 連鎖代入（`a = b[...] = value`）では、後の対象の添字や属性の式を、文の前の状態で評価する。そのため、同じ文で先の対象が束縛し直した名前を、古い値のまま読むことがある。
- 引数を包むパスを作る呼び出し（例: `' '.join([str(python), (python := 'other.py')])`）では、引数の危険を最後の束縛から組み直す。そのため、引数の中で先に取った実行環境の Python を見逃すことがある。
- 例外の型の式で名前を付け替えても、例外が一致しない時はその束縛を後続の `except` へ引き継がない。そのため、後のハンドラで使う実行環境の Python を見逃すことがある。
- `shell=True` で渡す文字列リテラルだけ、先頭のトークンに Python の実行環境のパスがないかを確認する。変数に入れたコマンド文字列を `shell=True` で渡す場合は分類しない。そのため、`cmd = '/tmp/venv/bin/python other.py'; subprocess.Popen(cmd, shell=True)` を見逃すことがある。すべての文字列定数を確認すると通常のメッセージ引数も危険と判定するため、この場合は既知の限界として受け入れる。
- 可変の容器を、メソッド呼び出しで別の容器へ入れた時（例: `commands.append(command)`）は、その容器と結ばない。そのため、後から `command` を変えても `commands[0]` の起動に届かないことがある。代入・添字・属性・リテラルによる別名は追うが、メソッド呼び出しによる格納は追わない。

### ARCH003（シェル文字列）と ARCH006 の既知の限界

- 変数に入れたシェル文字列や f 文字列を、`os.system`・`os.popen`・`shell=True` で渡す場合、Python の起動は調べない。
- 変数を通した `sys.path` の変更、`sys.path += [...]`、`.pth` ファイルによる追加は ARCH006 で調べない。ARCH006 は、venv・site-packages の区切り付きの語を含む文字列の定数だけを調べる。
- インタープリタを付けずに `.py` ファイルを起動の引数の先頭に直接渡す場合は調べない。既知の限界として受け入れる。
- 別のアプリの内部ディレクトリを、パス（例: `open("../other_app/config.json")`）で読み書きする場合は検出しない。各アプリのルートを検査器が知らず、許可された `user_data` のパスも違反になるため。
