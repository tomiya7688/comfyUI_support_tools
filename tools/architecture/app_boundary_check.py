from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path


FORBIDDEN_IMPORT_PREFIXES = ("nuno", "modules", "webui")
PYTHON_COMMANDS = {"python", "python3", "py", "python.exe", "pythonw.exe"}
# sys.path へ追加する呼び出し（ARCH006）と、シェル文字列で起動する呼び出し（os.system・os.popen）
SYS_PATH_CALLS = frozenset(
    {"sys.path.insert", "sys.path.append", "sys.path.extend", "site.addsitedir"}
)
SHELL_CALLS = frozenset({"os.system", "os.popen"})
# シェル文字列の区切り（&& || ; | &）。区切りの後ろのコマンドも起動として見るために使う
_SHELL_SEPARATOR = re.compile(r"&&|\|\||;|\||&")
# venv・site-packages の目印。区切り（/ か \）や先頭・末尾で挟まれた語だけを数える
VENV_PATH_MARKER = re.compile(r"(^|[\\/])(\.?venv|site-packages)([\\/]|$)", re.IGNORECASE)
# venv や実行環境の Python を指すパスの目印（パスの部品として現れる時だけ数える）
PYTHON_EXECUTABLE_NAMES = frozenset({"python.exe", "pythonw.exe"})
# 「bin」「Scripts」の直下にある Python 本体の名前（python・python3・python3.11・pythonw など）
PYTHON_BINARY_DIRS = frozenset({"bin", "Scripts"})
PYTHON_BINARY_NAME = re.compile(r"^python(3(\.\d+)?)?w?$")
# 値をそのまま包むだけの呼び出し。ここを通る経路の値は、起動の引数まで追跡する
WRAPPER_CALLS = {"str", "Path", "os.fspath", "repr"}
# パスを作る（または包む）呼び出しの名前。真偽値を返す is_file() などは含めない
PATH_PRODUCING_CALLS = frozenset(
    {
        "Path",
        "join",
        "str",
        "fspath",
        "repr",
        "resolve",
        "joinpath",
        "with_name",
        "with_suffix",
        "absolute",
        "expanduser",
        "as_posix",
    }
)
# 受け手のファイル名や拡張子を入れ替える呼び出し（受け手の危険を引き継がない）
FILENAME_REPLACING_CALLS = frozenset({"with_name", "with_suffix"})
# ディレクトリを指す属性（その下の名前は、実行ファイルの名前ではない）
DIRECTORY_ATTRIBUTES = frozenset({"parent", "parents"})
# 拡張子を返す属性（python.suffix は実行ファイルのパスではなく、その中の名前も起動される値にならない）
NON_EXECUTABLE_ATTRIBUTES = frozenset({"suffix", "suffixes"})
# 真偽値や数を返す呼び出し（その中のパスは、起動される値にならない）
NON_PATH_VALUE_CALLS = frozenset({"bool", "isinstance", "issubclass", "hasattr", "callable", "len"})
# 真偽値を返すファイル判定（os.path.isfile(python) など）。起動引数の中にあっても、判定の対象は起動される値にならない
PATH_PREDICATE_CALLS = frozenset(
    {"isfile", "isdir", "exists", "is_file", "is_dir", "islink", "ismount", "isabs"}
)
# 値を入れる容器の操作（x.append(venv) など）。受け手の名前に危険を加える
CONTAINER_MUTATORS = frozenset({"append", "extend", "insert", "add", "update", "setdefault"})


# {
# 責務: [ Violation: app境界違反1件を保持する ]
# フィールド: [ path: 違反fileのrepository相対path, line: 行番号, rule: 規則ID, message: 違反内容 ]
# }
@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    rule: str
    message: str


# {
# 責務: [ _name: 呼出し先のAST nodeをdotted nameへ変換する ]
# 処理: [ 1: Attributeの属性名を末尾から集める, 2: 先頭がNameならその名前を加える, 3: 連結して返す ]
# 引数: [ node: AST node ]
# 戻り値: [ name: dotted name ]
# }
def _name(node: ast.AST) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


# {
#   責務: [is_venv_python_source: 値が venv や実行環境の Python のパスを作っているかを判定する]
#   処理: [1: runtime_python.venv_python の呼び出しなら真, 2: パスを組み立てる式（連結や呼び出し）の中に Python 実行ファイルの目印があれば真]
#   引数: [value: 代入の右辺の式]
#   戻り値: [bool: Python 実行環境のパスなら真]
#   補足: [文字列の定数だけの値（メッセージなど）は、パスとみなさない]
# }
def is_venv_python_source(value: ast.AST) -> bool:
    if isinstance(value, ast.Call) and _name(value.func).split(".")[-1] == "venv_python":
        return True
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return is_python_path_text([value.value])
    # パスを作る呼び出しだけを見る。is_file() のような真偽値を返す呼び出しは、パスではないので数えない
    if isinstance(value, ast.Call) and _name(value.func).split(".")[-1] not in PATH_PRODUCING_CALLS:
        return False
    if not isinstance(value, (ast.BinOp, ast.Call, ast.JoinedStr)):
        return False
    # 文字列の部品を書かれた順に「/」でつなぎ、'bin' / 'python' や f"{root}/bin/python" のように分けた組み立ても同じ目印で見る
    return is_python_path_text([sub.value for sub in _path_constants(value)])


# {
#   責務: [_string_value: 文字列の定数と、その連結から、1つの文字列の値を求める]
#   処理: [1: 文字列の定数ならその値, 2: 足し算（+）の両側がどちらも文字列なら連結した値, 3: それ以外は None]
#   引数: [node: 調べる式]
#   戻り値: [str | None: 文字列の値（求められない時は None）]
# }
def _string_value(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _string_value(node.left)
        right = _string_value(node.right)
        if left is not None and right is not None:
            return left + right
    return None


# {
#   責務: [_path_constants: パスを作る式の中の文字列の部品を、書かれた順に集める]
#   処理: [1: 式の中を見る, 2: 文字列の定数を集める, 3: パスを作らない呼び出し（is_file() など）の中と、ディレクトリを指す属性（.parent など）の中は見ない, 4: 書かれた順に並べて返す]
#   引数: [node: 調べる式]
#   戻り値: [list[ast.Constant]: 文字列の定数（書かれた順）]
#   補足: [真偽値を返す呼び出しの受け手にあるパスは、パスの部品として数えない。ディレクトリの中の部品は、起動される実行ファイルの名前ではない]
# }
def _path_constants(node: ast.AST) -> list[ast.Constant]:
    found: list[ast.Constant] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, ast.Attribute) and current.attr in (
            DIRECTORY_ATTRIBUTES | NON_EXECUTABLE_ATTRIBUTES
        ):
            # ディレクトリを指す属性（python.parent）や拡張子の属性（python.suffix）の中の部品は、起動する実行ファイルの名前として数えない
            continue
        if isinstance(current, ast.BinOp) and _string_value(current) is not None:
            # 文字列の連結（'python' + '.exe'）は、1つの文字列の部品として扱う
            text_value = _string_value(current)
            found.append(
                ast.Constant(value=text_value, lineno=current.lineno, col_offset=current.col_offset)
            )
            continue
        if isinstance(current, (ast.Compare, ast.UnaryOp)) and (
            isinstance(current, ast.Compare) or isinstance(current.op, ast.Not)
        ):
            # 比較や not の結果は真偽値なので、中のパスの部品は起動される値の部品にならない
            continue
        if (
            isinstance(current, ast.Call)
            and _name(current.func).split(".")[-1] in NON_PATH_VALUE_CALLS
        ):
            continue
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            found.append(current)
        elif isinstance(current, ast.Call) and _is_safe_replacement(current):
            # 安全な名前への入れ替え（with_name('Touka.exe')）で捨てられる受け手の名前は、部品として数えない（引数だけ見る）
            stack.extend(_call_arguments(current))
        elif isinstance(current, ast.Call) and (
            _name(current.func).split(".")[-1] not in PATH_PRODUCING_CALLS
        ):
            continue
        else:
            stack.extend(ast.iter_child_nodes(current))
    return sorted(found, key=lambda sub: (sub.lineno, sub.col_offset))


# {
#   責務: [is_python_path_text: 文字列の部品をつないだものが、venv や実行環境の Python のパスかを判定する]
#   処理: [1: Windows の区切り（\）を / に直す, 2: 部品を「/」でつないで区切りごとに分ける, 3: python.exe という部品、または bin/python・Scripts/python の並びがあれば真]
#   引数: [parts: 書かれた順の文字列の部品]
#   戻り値: [bool: Python 実行環境のパスなら真]
#   補足: [部品単位で見るので、python-helper や python.exe.config、文中の python.exe は数えない]
# }
def is_python_path_text(parts: list[str]) -> bool:
    joined = "/".join(part.replace("\\", "/") for part in parts)
    components = [component for component in joined.split("/") if component]
    # Windows の実行ファイル名は大文字小文字を区別しないので、小文字にして比べる
    if any(component.lower() in PYTHON_EXECUTABLE_NAMES for component in components):
        return True
    return any(
        first in PYTHON_BINARY_DIRS and PYTHON_BINARY_NAME.match(second) is not None
        for first, second in zip(components, components[1:])
    )


# {
#   責務: [scope_statements: 関数（またはモジュール）の中の節を、内側の関数・クラスに入らずに集める]
#   処理: [1: 直下の節を積む, 2: 内側の関数・クラス・lambda は中身に入らない, 3: それ以外の節は子も順に見る]
#   引数: [scope: 関数定義またはモジュールの構文ノード]
#   戻り値: [Iterator[ast.AST]: その範囲の節]
# }
# {
#   責務: [_LoopFrame: 繰り返しの中で、break と continue で抜けた時点の危険な名前を集める]
#   フィールド: [breaks: break で抜けた時点の危険な名前（無ければ None）, continues: continue で次の周回へ渡る危険な名前（無ければ None）]
# }
@dataclass
class _LoopFrame:
    breaks: frozenset[str] | None = None
    continues: frozenset[str] | None = None


# {
#   責務: [_Flow: 1つの範囲（モジュール・関数・クラス）の解析中の状態を持つ]
#   フィールド: [flagged: 危険な値を渡す起動の呼び出し（id から呼び出しへ）, loops: 解析中の繰り返しの枠（内側が末尾）, tries: 解析中の try の文ごとに、途中で入った危険な名前の集合, aliases: 同じ容器を指しうる名前の集まり, mutated: 危険な値で中身を変えられた容器の名前（名前の付け替えは含まない）]
# }
@dataclass
class _Flow:
    flagged: dict[int, ast.Call] = field(default_factory=dict)
    loops: list[_LoopFrame] = field(default_factory=list)
    tries: list[set[str]] = field(default_factory=list)
    aliases: dict[str, frozenset[str]] = field(default_factory=dict)
    mutated: set[str] = field(default_factory=set)
    postponed: bool = False
    function_scope: bool = False


# {
#   責務: [_join: 2つの流れの危険な名前を合わせる（片方が到達しない時は、もう片方をそのまま使う）]
#   処理: [1: どちらかが None（到達しない）ならもう片方を返す, 2: 両方あれば和集合を返す]
#   引数: [left: 一方の流れの危険な名前（到達しない時は None）, right: もう一方の流れの危険な名前]
#   戻り値: [frozenset[str] | None: 合わせた危険な名前（両方到達しない時は None）]
#   補足: [分岐や繰り返しの合流は、どちらかの経路で危険なら危険として残す（保守的に数える）]
# }
def _join(left: frozenset[str] | None, right: frozenset[str] | None) -> frozenset[str] | None:
    if left is None:
        return right
    if right is None:
        return left
    return left | right


# {
#   責務: [_root_name: 添字や属性への代入先から、元になる名前を求める]
#   処理: [1: 添字（x[0]）と属性（x.a）を、元の名前までたどる, 2: 名前にたどり着けばその名前を返す]
#   引数: [target: 代入先の式]
#   戻り値: [str | None: 元の名前（名前でなければ None）]
# }
def _root_name(target: ast.AST) -> str | None:
    node = target
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


# {
#   責務: [_target_leaves: 代入の左辺から、値を入れる個々の対象（名前・添字・属性）を集める]
#   処理: [1: 組・リストは要素ごとに再帰する, 2: 展開（*）は中身を見る, 3: それ以外はそのまま対象にする]
#   引数: [target: 代入の左辺の式]
#   戻り値: [list[ast.AST]: 値を入れる対象の一覧]
# }
def _target_leaves(target: ast.AST) -> list[ast.AST]:
    if isinstance(target, (ast.Tuple, ast.List)):
        return [leaf for element in target.elts for leaf in _target_leaves(element)]
    if isinstance(target, ast.Starred):
        return _target_leaves(target.value)
    return [target]


# {
#   責務: [_assigned_values: 代入の左辺と右辺を対応させ、対象ごとに値が危険かを求める]
#   処理: [1: 左辺と右辺が同じ長さの組なら要素ごとに対応させる, 2: それ以外は右辺全体の危険を左辺のすべての対象に与える]
#   引数: [target: 左辺, value: 右辺, state: 代入の前の危険な名前の集合]
#   戻り値: [list[tuple[ast.AST, bool]]: 対象と、その値が危険かの組]
#   補足: [同時の代入（a, b = b, a）は、右辺をすべて代入の前の状態で評価する]
# }
def _assigned_values(
    target: ast.AST, value: ast.AST, state: frozenset[str]
) -> list[tuple[ast.AST, bool]]:
    if (
        isinstance(target, (ast.Tuple, ast.List))
        and isinstance(value, (ast.Tuple, ast.List))
        and len(target.elts) == len(value.elts)
    ):
        pairs: list[tuple[ast.AST, bool]] = []
        current = state
        for element, element_value in zip(target.elts, value.elts):
            # 要素は左から順に評価される。その要素の判定は、要素自身の代入式を反映する前の状態で行い、次の要素へは反映後の状態を渡す
            pairs.extend(_assigned_values(element, element_value, current))
            current = _state_after_bindings(element_value, current)
        return pairs
    # 並び・内包表記は、評価した時点の危険で判定する（後の要素や後の for 節の再束縛の影響を受けない）
    if isinstance(
        value,
        (
            ast.List,
            ast.Tuple,
            ast.Set,
            ast.Dict,
            ast.BinOp,
            ast.BoolOp,
            ast.IfExp,
            ast.JoinedStr,
            ast.Subscript,
            *COMPREHENSION_NODES,
        ),
    ):
        _, tainted = _scan_value(value, state, _Flow(aliases={}))
    else:
        # 右辺の中の代入式（:=）を反映した後の状態で、右辺の危険を判定する
        tainted = _value_tainted(value, _state_after_bindings(value, state))
    return [(leaf, tainted) for leaf in _target_leaves(target)]


# {
#   責務: [_state_after_bindings: 式の中の代入式（:=）の反映だけを、書かれた順に求める]
#   処理: [1: 評価の順に式を調べる（_scan を使う）, 2: 起動の記録は捨てる（作業用の解析範囲で行う）, 3: 反映後の集合を返す]
#   引数: [node: 調べる式, state: 式の前の危険な名前の集合]
#   戻り値: [frozenset[str]: 式を調べた後の危険な名前の集合]
#   補足: [タプルの要素ごとに、前の要素の代入式の結果を次の要素の判定へ渡すためのもの]
# }
def _state_after_bindings(node: ast.AST, state: frozenset[str]) -> frozenset[str]:
    return _scan(node, state, _Flow(aliases={}))


# {
#   責務: [_apply_target: 1つの対象へ、その値が危険かを反映する]
#   処理: [1: 名前は、危険なら加え、安全なら外す, 2: 添字や属性への代入は、元の名前（容器）が危険な時だけ加える（外さない）]
#   引数: [state: 危険な名前の集合（書き換える）, target: 対象, tainted: 値が危険か]
#   戻り値: [None]
#   補足: [容器の要素を安全な値にしても、容器の危険は残す（要素ごとには追わない）]
# }
def _apply_target(state: set[str], target: ast.AST, tainted: bool) -> None:
    if isinstance(target, ast.Name):
        if tainted:
            state.add(target.id)
        else:
            state.discard(target.id)
        return
    root = _root_name(target)
    if tainted and root is not None:
        state.add(root)


# {
#   責務: [_bind: 代入の左辺（for の対象や with の as）へ、値が危険かを反映した新しい状態を作る]
#   処理: [1: 状態を複製する, 2: 左辺の対象ごとに _apply_target で反映する, 3: 結果を凍結した集合で返す]
#   引数: [state: 代入の前の危険な名前の集合, target: 左辺の式, tainted: 値が危険か]
#   戻り値: [frozenset[str]: 反映後の危険な名前の集合]
# }
def _bind(state: frozenset[str], target: ast.AST, tainted: bool) -> frozenset[str]:
    new = set(state)
    for leaf in _target_leaves(target):
        _apply_target(new, leaf, tainted)
    return frozenset(new)


# {
#   責務: [_bind_target: 代入の対象の中の式を調べてから、対象へ危険を束縛する（for・with・内包表記の対象で起動を取りこぼさないため）]
#   処理: [1: 対象の中の式（添字・属性の基の式と添字）を評価の順に調べる, 2: 調べた後の状態へ危険を束縛する]
#   引数: [state: 束縛の前の危険な名前の集合, target: 束縛する対象の式, tainted: 値が危険かどうか, flow: 解析中の状態]
#   戻り値: [frozenset[str]: 束縛した後の危険な名前の集合]
#   補足: [対象の式は各反復・各要素の代入の時点で評価されるので、束縛の前に調べる]
# }
def _bind_target(
    state: frozenset[str], target: ast.AST, tainted: bool, flow: _Flow
) -> frozenset[str]:
    return _bind(_scan_target(target, state, flow), target, tainted)


# {
#   責務: [expression_tainted: 式の値が、危険な Python のパスを受け取っているかを判定する]
#   処理: [1: 式の中で、危険な名前が値として使われていれば真, 2: 式の中に venv のパスが直接書かれていれば真]
#   引数: [node: 調べる式, state: その時点で危険な名前の集合]
#   戻り値: [bool: 危険な値なら真]
#   補足: [真偽値の判定や、安全な名前への入れ替えは、_path_nodes の規則で値として数えない]
# }
def expression_tainted(node: ast.AST, state: frozenset[str]) -> bool:
    return references_any(node, set(state)) or inline_source(node)


# {
#   責務: [_value_tainted: 代入の右辺の値が危険かを判定する（危険な引数を受け取った組み立て関数の戻り値も、起動の引数へ渡されれば危険とする）]
#   処理: [1: パスを作らない呼び出しなら、venv_python の呼び出しか、起動ではない呼び出しで危険な引数を受け取った戻り値を危険とする, 2: それ以外は expression_tainted の規則で調べる]
#   引数: [value: 右辺の式, state: その時点で危険な名前の集合]
#   戻り値: [bool: 危険な値なら真]
#   補足: [起動を表す呼び出し（build_launch_command など）は、その呼び出し自体を ARCH005 にするので、戻り値は二重に数えない。戻り値の危険は、起動の引数へ渡された時に ARCH005 にする]
# }
def _value_tainted(value: ast.AST, state: frozenset[str]) -> bool:
    if isinstance(value, ast.Call) and _name(value.func).split(".")[-1] not in PATH_PRODUCING_CALLS:
        if is_venv_python_source(value):
            return True
        # 組み立て関数（build_cmd など起動を表さない名前）が危険な実行ファイルを受け取り、その戻り値を起動へ渡す経路を追う
        return not is_launch_call(value) and expression_tainted(value, state)
    if isinstance(value, COMPREHENSION_NODES):
        return _comprehension_taint(value, state)
    return expression_tainted(value, state)


# {
#   責務: [_comprehension_taint: 内包表記の結果の値が危険かを、評価の順に求める]
#   処理: [1: _comprehension_run で、各要素を評価した時点の危険を調べる, 2: 1回でも危険な要素があれば真]
#   引数: [node: 内包表記の構文ノード, state: 内包表記の前の危険な名前の集合]
#   戻り値: [bool: 内包表記の結果が危険なら真]
#   補足: [結果の名前は内包表記の中だけの名前なので、外の同名の危険を結果へ持ち込まない。作業用の解析範囲で走査し、起動の記録は別に行う]
# }
def _comprehension_taint(node: ast.AST, state: frozenset[str]) -> bool:
    _, tainted = _comprehension_run(node, state, _Flow(aliases={}))
    return tainted


# 内包表記の種類。内側は束縛を伴うので、_scan_comprehension で順に調べる
COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)


# {
#   責務: [_call_arguments: 呼び出しの位置引数とキーワード引数の式を、まとめて返す]
#   処理: [1: 位置引数を並べる, 2: キーワード引数の値を続ける]
#   引数: [call: 呼び出しの構文ノード]
#   戻り値: [list[ast.AST]: 引数の式の一覧]
# }
def _call_arguments(call: ast.Call) -> list[ast.AST]:
    return [*call.args, *(keyword.value for keyword in call.keywords)]


# {
#   責務: [_mutated_name: 容器に値を入れる呼び出し（x.append(...)・self.x.append(...)・x[0].append(...) など）の、容器の元の名前を求める]
#   処理: [1: 呼び出しの名前が append・extend・insert・add・update・setdefault なら、受け手の根の名前を返す（属性・添字は根へたどる）, 2: 根が名前でなければ None]
#   引数: [call: 呼び出しの構文ノード]
#   戻り値: [str | None: 値を入れられる容器の根の名前（該当しなければ None）]
#   補足: [属性や添字の容器も根の名前で追う。添字や属性への代入を根の名前で追うのと同じ規則にそろえる]
# }
def _mutated_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Attribute) and call.func.attr in CONTAINER_MUTATORS:
        return _root_name(call.func.value)
    return None


# {
#   責務: [_scan_expression: 式を実行の順に1回だけ調べ、起動の判定と、代入式・容器への追加の反映を同時に行う]
#   処理: [1: 式の中の節を書かれた位置の順に見る, 2: 起動の呼び出しは、その時点の危険な名前で引数を調べ、危険なら記録する, 3: 代入式と容器への追加は、その時点の状態に反映する, 4: 最後の危険な名前の集合を返す]
#   引数: [node: 調べる式, state: 式の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態（別名の集まりと記録を持つ）]
#   戻り値: [frozenset[str] | None: 式の後の危険な名前の集合（到達しない時は None）]
#   補足: [実行されないかもしれない位置（and・or の右辺、三項演算子の枝）の代入式は、危険を加えるだけで外さない。到達しない時も起動は調べる]
# }
def _scan_expression(
    node: ast.AST, state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    # 到達しない時も起動は調べるため、状態は空の集合で走査し、結果だけ None にする
    scanned = _scan(node, state if state is not None else frozenset(), flow)
    return None if state is None else scanned


# {
#   責務: [_scan: 式を評価の順に再帰的に調べ、危険な名前の集合を進める]
#   処理: [1: 条件式は条件を先に調べ、本体と else の結果を和で合わせる, 2: and・or は左から調べ、右の枝は実行されないかもしれないので和で合わせる, 3: 代入式は値を調べてから対象へ反映する, 4: 呼び出しは関数と引数を順に調べる, 5: 内包表記・ラムダは専用の解析へ渡す, 6: それ以外は子を順に調べる]
#   引数: [node: 調べる構文ノード, running: 調べる前の危険な名前の集合, flow: 解析中の状態（起動の記録と別名を持つ）]
#   戻り値: [frozenset[str]: 調べた後の危険な名前の集合]
#   補足: [評価の順に状態を進めるので、条件式や引数の中の代入式を、その後の値が正しく見える]
# }
def _scan(node: ast.AST, running: frozenset[str], flow: _Flow) -> frozenset[str]:
    if isinstance(node, ast.IfExp):
        after_test = _scan(node.test, running, flow)
        return _scan(node.body, after_test, flow) | _scan(node.orelse, after_test, flow)
    if isinstance(node, ast.BoolOp):
        current = _scan(node.values[0], running, flow)
        result = current
        for value in node.values[1:]:
            current = _scan(value, current, flow)
            result = result | current
        return result
    if isinstance(node, ast.Compare):
        # 比較の連鎖は、前の比較が偽なら後ろの比較対象が評価されないので、評価される・されない両方の状態を合わせる
        # 最初の比較対象は必ず評価されるので、評価の前の状態は結果に入れず、各比較対象の後の状態だけを合わせる
        current = _scan(node.left, running, flow)
        result: frozenset[str] = frozenset()
        for operand in node.comparators:
            current = _scan(operand, current, flow)
            result = result | current
        return result
    if isinstance(node, ast.GeneratorExp):
        return _scan_generator(node, running, flow)
    if isinstance(node, COMPREHENSION_NODES):
        return _scan_comprehension(node, running, flow)
    if isinstance(node, ast.Lambda):
        return _scan_definition(node, running, flow) or frozenset()
    if isinstance(node, ast.Dict):
        # 辞書は、キーと値を書かれた順（キー、値、次のキー……）に評価する。後のキーの再束縛が前の値の判定を変えないように、順に調べる
        current = running
        for key, value in zip(node.keys, node.values):
            if key is not None:
                current = _scan(key, current, flow)
            current = _scan(value, current, flow)
        return current
    if isinstance(node, ast.NamedExpr):
        # 値の危険は、並び・内包表記の要素ごとの規則（評価した時点の危険）で求める
        after_value, tainted = _scan_value(node.value, running, flow)
        new: set[str] = set(after_value)
        _apply_target(new, node.target, tainted)
        return frozenset(new)
    if isinstance(node, ast.Call):
        return _scan_call(node, running, flow)
    current = running
    for child in ast.iter_child_nodes(node):
        current = _scan(child, current, flow)
        # 式の途中で例外が起きうるので、子式を評価した後の状態を try の記録へ残す
        _record(flow, current)
    return current


# {
#   責務: [_is_shell_command_with_python: シェル経由の起動で、直書きのコマンドの先頭の語が Python のパスかを判定する]
#   処理: [1: shell=True の引数があるか調べる, 2: 先頭の引数が文字列の定数か調べる, 3: 各部分の先頭の語のうち、区切りを含むパスで Python の実行ファイルのものがあれば真]
#   引数: [node: 起動の呼び出しの構文ノード]
#   戻り値: [bool: シェル経由で Python のパスを起動するコマンドなら真]
#   補足: [変数に入れたコマンドの文字列は、ここでは見ない（既知の制限）。引数として渡す普通の文字列まで危険にしないため、起動の引数ではなく shell=True の直書きだけを見る。cd・env の後続や && の後ろの起動も見る]
# }
def _is_shell_command_with_python(node: ast.Call) -> bool:
    shell = any(
        keyword.arg == "shell"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for keyword in node.keywords
    )
    if not shell or not node.args:
        return False
    command = node.args[0]
    if not (isinstance(command, ast.Constant) and isinstance(command.value, str)):
        return False
    # 先頭の語が区切りを含むパスの時だけ調べる。「python.exe was not found」のような文は、実行ファイルのパスではない
    return any(
        ("/" in head or "\\" in head) and is_python_path_text([head])
        for head in _shell_command_heads(command.value)
    )


# {
#   責務: [_scan_call: 呼び出しを評価の順に調べ、起動の判定と容器への追加を行う]
#   処理: [1: 関数の式を調べる, 2: 引数を左から順に調べ、各引数は調べた時点の危険で記録する, 3: 起動なら、危険な引数があれば記録する, 4: 容器への追加なら、危険な引数の時に別名も危険にする]
#   引数: [node: 呼び出しの構文ノード, running: 呼び出しの前の危険な名前の集合, flow: 解析中の状態]
#   戻り値: [frozenset[str]: 呼び出しの後の危険な名前の集合]
#   補足: [引数の値は、その引数が評価された時点（引数の中の代入式を反映した後）の危険で判定する]
# }
def _scan_call(node: ast.Call, running: frozenset[str], flow: _Flow) -> frozenset[str]:
    current = _scan(node.func, running, flow)
    tainted_arguments: list[bool] = []
    for argument in _call_arguments(node):
        current, tainted = _scan_value(argument, current, flow)
        tainted_arguments.append(tainted)
        # 引数の評価の途中で例外が起きうるので、引数を評価した後の状態を try の記録へ残す
        _record(flow, current)
    if is_launch_call(node) and (any(tainted_arguments) or _is_shell_command_with_python(node)):
        flow.flagged[id(node)] = node
    name = _mutated_name(node)
    if name is not None and any(tainted_arguments):
        flow.mutated.add(name)
        current = current | frozenset(flow.aliases.get(name, frozenset({name})))
    return current


# {
#   責務: [_scan_value: 式を評価し、評価の後の危険な名前と、評価した時点の値が危険かを同時に求める]
#   処理: [1: 並び（リスト・タプル・集合）は要素を順に評価し、要素のどれかが評価した時点で危険なら危険とする, 2: 内包表記は内側の束縛を使って結果の危険を判定する, 3: それ以外は評価の後の状態で値の危険を判定する]
#   引数: [node: 評価する式, running: 評価の前の危険な名前の集合, flow: 解析中の状態]
#   戻り値: [tuple[frozenset[str], bool]: 評価の後の危険な名前の集合と、値が危険かどうか]
#   補足: [引数の値は、各要素が評価された時点の危険で判定するため、後の要素の再束縛の影響を受けない]
# }
def _scan_value(node: ast.AST, running: frozenset[str], flow: _Flow) -> tuple[frozenset[str], bool]:
    if isinstance(node, ast.Starred):
        # *式は、展開される中身を書かれた時点で評価し、その危険と状態をそのまま返す（後の再束縛で危険を失わない）
        return _scan_value(node.value, running, flow)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        current = running
        tainted = False
        for element in node.elts:
            current, element_tainted = _scan_value(element, current, flow)
            tainted = tainted or element_tainted
            _record(flow, current)
        return current, tainted
    if isinstance(node, ast.Dict):
        # 辞書の要素は、書かれた順にキーと値を評価し、それぞれの評価した時点の危険を合わせる（後の要素の再束縛の影響を受けない）
        current = running
        tainted = False
        for key, value in zip(node.keys, node.values):
            if key is not None:
                current, key_tainted = _scan_value(key, current, flow)
                tainted = tainted or key_tainted
                _record(flow, current)
            current, value_tainted = _scan_value(value, current, flow)
            tainted = tainted or value_tainted
            _record(flow, current)
        return current, tainted
    if isinstance(node, ast.JoinedStr):
        # f 文字列は、欄ごとに評価した時点の危険を合わせる（後の欄の再束縛で前の欄の危険を失わない）。全体は既存の規則とも和を取る
        current = running
        tainted = False
        for part in node.values:
            if isinstance(part, ast.FormattedValue):
                current, part_tainted = _scan_value(part.value, current, flow)
                tainted = tainted or part_tainted
                _record(flow, current)
                # 書式指定（{x:{...}}）の中の式も実行されるので、欄の値の後に調べる（起動と束縛を記録する）
                if part.format_spec is not None:
                    current = _scan(part.format_spec, current, flow)
                    _record(flow, current)
        return current, tainted or expression_tainted(node, current)
    if isinstance(node, ast.BoolOp):
        # and・or の結果は、評価された被演算子のどれかの値なので、各被演算子を評価した時点の危険の和で判定する（後の再束縛で失わない）
        # 最初の被演算子は必ず評価されるので、評価の前の状態は結果に入れない
        current = running
        result: frozenset[str] | None = None
        value_tainted = False
        for value in node.values:
            current, part_tainted = _scan_value(value, current, flow)
            value_tainted = value_tainted or part_tainted
            result = current if result is None else result | current
        final = result or frozenset()
        return final, value_tainted or expression_tainted(node, final)
    if isinstance(node, ast.IfExp):
        # 条件式の後は、本体と else のどちらかが評価される。各枝は評価した時点の危険で判定し、結果の値の危険は両方の枝の和とする
        after_test = _scan(node.test, running, flow)
        body_after, body_tainted = _scan_value(node.body, after_test, flow)
        else_after, else_tainted = _scan_value(node.orelse, after_test, flow)
        merged = body_after | else_after
        return merged, body_tainted or else_tainted or expression_tainted(node, merged)
    if isinstance(node, ast.BinOp):
        # 左右の値は、それぞれ評価した時点の危険で判定する。式全体は、評価の後の状態での既存の規則（文字列連結のパスなど）と和を取る
        left_after, left_tainted = _scan_value(node.left, running, flow)
        _record(flow, left_after)
        after, right_tainted = _scan_value(node.right, left_after, flow)
        return after, left_tainted or right_tainted or expression_tainted(node, after)
    if isinstance(node, ast.Subscript):
        # 受け手は評価した時点の危険で判定し、添字の後の結果の判定に加える（後の再束縛で受け手の危険が消えないように）
        receiver_after, receiver_tainted = _scan_value(node.value, running, flow)
        after = _scan(node.slice, receiver_after, flow)
        return after, receiver_tainted or expression_tainted(node, after)
    after = _scan(node, running, flow)
    # 内包表記は、評価の順に内側の束縛を使って結果の値を判定する（評価後の外側の束縛で判定しない）
    if isinstance(node, COMPREHENSION_NODES):
        return after, _comprehension_taint(node, running)
    return after, expression_tainted(node, after)


# {
#   責務: [_scan_comprehension: 内包表記を、for 節の順に対象へ値を束縛しながら調べる]
#   処理: [1: 各 for 節の反復対象を調べ、その危険を対象へ束縛する, 2: if 条件を同じ順で調べる, 3: 要素（key・value・elt）を最後に調べる, 4: 1回も回らない場合に備え、実行前の危険と実行後の危険の和を返す]
#   引数: [node: 内包表記の構文ノード, state: 内包表記の前の危険な名前の集合, flow: 解析中の状態]
#   戻り値: [frozenset[str]: 内包表記の後の危険な名前の集合（対象の名前は外の状態を保つ）]
#   補足: [内包表記の対象は内包表記の中だけの名前なので、外の同名の危険は変えない。実行されないかもしれない内包表記の中の安全な代入で、外の危険を消さない]
# }
def _scan_comprehension(node: ast.AST, state: frozenset[str], flow: _Flow) -> frozenset[str]:
    after, _ = _comprehension_run(node, state, flow)
    return after


# {
#   責務: [_comprehension_run: 内包表記を評価の順に調べ、後の危険な名前と、結果の値が危険かを同時に求める]
#   処理: [1: 最初の for 節の反復対象は、内包表記の前の状態で一度だけ評価する, 2: 2つ目以降の for 節・条件・要素は、繰り返しごとに書かれた順に調べる, 3: 要素を評価した直後の危険を結果の危険に加える, 4: 危険な名前が増えなくなるまで繰り返す]
#   引数: [node: 内包表記の構文ノード, state: 内包表記の前の危険な名前の集合, flow: 解析中の状態]
#   戻り値: [tuple[frozenset[str], bool]: 内包表記の後の危険な名前の集合（対象の名前は外の状態を保つ）と、結果の値が危険か]
#   補足: [最初の反復対象は外の範囲で一度だけ評価されるため、後の再束縛で変わらない。内包表記は1回も回らないかもしれないので、実行前の危険も残す]
# }
def _comprehension_run(
    node: ast.AST, state: frozenset[str], flow: _Flow
) -> tuple[frozenset[str], bool]:
    generators = getattr(node, "generators", [])
    targets: set[str] = set()
    for generator in generators:
        targets.update(
            leaf.id for leaf in _target_leaves(generator.target) if isinstance(leaf, ast.Name)
        )
    elements = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
    first = generators[0]
    # 最初の反復対象は外の範囲で一度だけ評価する（内包表記の中の再束縛の影響を受けない）
    # 評価した時点の危険で判定する（反復対象の中の再束縛の後に読み直さない）
    before, first_tainted = _scan_value(first.iter, state, flow)
    before = before or frozenset()
    # 本体の中の対象の名前は内包表記の中だけの名前なので、外の別名の集まりから外して調べる（外の同名の別名へ危険を伝えない）
    saved_aliases = flow.aliases
    flow.aliases = _comprehension_aliases(saved_aliases, targets, generators)
    body_in = before
    result_tainted = False
    # 繰り返しは前の回の効果を引き継ぐので、危険が増えなくなるまで、条件と要素を書かれた順に調べる
    while True:
        current = _bind_target(body_in, first.target, first_tainted, flow)
        for condition in first.ifs:
            current = _scan_expression(condition, current, flow) or frozenset()
        for generator in generators[1:]:
            current, iter_tainted = _scan_value(generator.iter, current, flow)
            current = current or frozenset()
            current = _bind_target(current, generator.target, iter_tainted, flow)
            for condition in generator.ifs:
                current = _scan_expression(condition, current, flow) or frozenset()
        for element in elements:
            # 要素は、評価した時点の危険で判定する（後の再束縛で、評価時の危険を失わない）
            current, element_tainted = _scan_value(element, current, flow)
            result_tainted = result_tainted or element_tainted
        merged = body_in | current
        if merged == body_in:
            break
        body_in = merged
    flow.aliases = saved_aliases
    # 内包表記は1回も回らないかもしれないので、実行前の危険と繰り返しで変わった危険を合わせる（対象の名前は外へ残さない）
    # 反復対象の名前が対象と同じ（for commands in commands）なら、その名前は外の容器を指すので、中の変更を外に残す
    # 反復対象が前の内包表記の対象（同じ内包表記の中の名前）を指す時は、外の容器ではないので元にしない
    sources: set[str] = set()
    earlier: set[str] = set()
    for generator in generators:
        if isinstance(generator.iter, ast.Name) and generator.iter.id not in earlier:
            sources.add(generator.iter.id)
        earlier.update(
            leaf.id for leaf in _target_leaves(generator.target) if isinstance(leaf, ast.Name)
        )
    after = frozenset(set(state) | (set(body_in) - (targets - sources)))
    return after, result_tainted


# {
#   責務: [_mask_aliases: 内包表記の対象の名前を、外の別名の集まりから外した別名の対応を作る]
#   処理: [1: 対象の名前の対応を取り除く, 2: 残りの対応の集まりから対象の名前を取り除く（空になれば自分だけの集まりにする）]
#   引数: [aliases: 外の別名の対応（名前から、同じ値の名前の集まり）, targets: 内包表記の対象の名前]
#   戻り値: [dict[str, frozenset[str]]: 対象の名前を含まない別名の対応]
#   補足: [内包表記の中の対象は外の同名の変数と別物なので、外の別名へ危険を伝えないようにする。元の対応は変えない]
# }
def _mask_aliases(
    aliases: dict[str, frozenset[str]], targets: set[str]
) -> dict[str, frozenset[str]]:
    masked: dict[str, frozenset[str]] = {}
    for name, group in aliases.items():
        if name in targets:
            continue
        masked[name] = frozenset(member for member in group if member not in targets) or frozenset(
            {name}
        )
    return masked


# {
#   責務: [_comprehension_aliases: 内包表記の中の別名の集まりを、対象の名前を外から外したうえで、反復対象の容器と結び直す]
#   処理: [1: 対象の名前を外の別名の集まりから外す, 2: 名前の反復（for x in y）ごとに、x と y を同じ集まりへ入れる, 3: 集まりの各名前へ同じ集まりを対応させる]
#   引数: [aliases: 内包表記の前の別名の集まり, targets: 内包表記の対象の名前, generators: for 節の列]
#   戻り値: [dict[str, frozenset[str]]: 内包表記の中で使う別名の集まり]
#   補足: [要素の変更を容器の中身の変更として伝えるため。外の同名の別名は外すので、外の変数へ危険を伝えない]
# }
def _comprehension_aliases(
    aliases: dict[str, frozenset[str]],
    targets: set[str],
    generators: list[ast.comprehension],
) -> dict[str, frozenset[str]]:
    masked = _mask_aliases(aliases, targets)
    for generator in generators:
        if isinstance(generator.target, ast.Name) and isinstance(generator.iter, ast.Name):
            # 内包表記の対象は、反復対象の容器の要素を指すので、両方の名前を同じ集まりへ入れる
            source = generator.iter.id
            group = masked.get(source, frozenset({source})) | frozenset(
                {source, generator.target.id}
            )
            for member in group:
                masked[member] = group
    return masked


# {
#   責務: [_scan_generator: ジェネレータ式を、作った時点の流れとして調べる（本体は消費されるまで実行されない）]
#   処理: [1: 本体の起動は、消費されるかどうかに関係なく調べる, 2: 後の流れへ伝える効果は、作る時に評価される最初の反復の式だけにする]
#   引数: [node: ジェネレータ式の構文ノード, running: 式の前の危険な名前の集合, flow: 解析中の状態]
#   戻り値: [frozenset[str]: 式の後の危険な名前の集合（本体の代入は含まない）]
#   補足: [本体の代入を後の流れへ伝えると、作っただけで消費されないジェネレータ式で安全な束縛を危険にしてしまうため]
# }
def _scan_generator(node: ast.GeneratorExp, running: frozenset[str], flow: _Flow) -> frozenset[str]:
    _scan_comprehension(node, running, flow)
    return _scan(node.generators[0].iter, running, flow)


# {
#   責務: [_scan_definition: 関数・クラス・ラムダの定義の時に外の範囲で評価される式（デコレータ・既定値・基底クラス）を調べる]
#   処理: [1: デコレータ・既定値・キーワード既定値（またはクラスの基底とキーワード引数）を順に _scan_expression で調べる, 2: 本体は見ない（本体は別の範囲で解析する）, 3: 評価後の危険な名前の集合を返す]
#   引数: [statement: 定義の構文ノード（関数・非同期関数・クラス・ラムダ）, state: 定義の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: 定義の後の危険な名前の集合（到達しない時は None）]
#   補足: [定義の時点で式が評価されるため、本体に入らなくても起動を数える]
# }
def _scan_definition(
    statement: ast.AST, state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    expressions: list[ast.AST] = list(getattr(statement, "decorator_list", []))
    if isinstance(statement, ast.ClassDef):
        expressions.extend(statement.bases)
        expressions.extend(keyword.value for keyword in statement.keywords)
    elif isinstance(statement, ast.Lambda):
        expressions.extend(statement.args.defaults)
        expressions.extend(d for d in statement.args.kw_defaults if d is not None)
    else:
        expressions.extend(statement.args.defaults)
        expressions.extend(d for d in statement.args.kw_defaults if d is not None)
        # 注釈は、postponed（遅延評価）が無い時だけ定義の時点で評価される
        if not flow.postponed:
            expressions.extend(_annotation_expressions(statement))
    current = state
    for expression in expressions:
        current = _scan_expression(expression, current, flow)
    return current


# {
#   責務: [_annotation_expressions: 関数定義の引数と戻り値の注釈の式を一覧にする]
#   処理: [1: 位置専用・通常・可変長・キーワード専用・キーワードの引数の注釈を順に集める, 2: 戻り値の注釈を最後に加える, 3: 注釈が無いものは除く]
#   引数: [statement: 関数定義の構文ノード（FunctionDef または AsyncFunctionDef）]
#   戻り値: [list[ast.AST]: 注釈の式の一覧（注釈が無ければ空）]
#   補足: [注釈の式は、関数定義の時点で評価される（postponed の時は評価されない。その判定は呼び出し側で行う）]
# }
def _annotation_expressions(statement: ast.AST) -> list[ast.AST]:
    arguments = statement.args
    parameters = [
        *arguments.posonlyargs,
        *arguments.args,
        *([arguments.vararg] if arguments.vararg is not None else []),
        *arguments.kwonlyargs,
        *([arguments.kwarg] if arguments.kwarg is not None else []),
    ]
    expressions: list[ast.AST] = [
        parameter.annotation for parameter in parameters if parameter.annotation is not None
    ]
    if getattr(statement, "returns", None) is not None:
        expressions.append(statement.returns)
    return expressions


# {
#   責務: [_has_postponed_annotations: モジュールが from __future__ import annotations で注釈を遅延評価するかを判定する]
#   処理: [1: モジュールの直下の from __future__ import の文を見る, 2: annotations が含まれれば True を返す]
#   引数: [tree: 解析済みのモジュールの構文木]
#   戻り値: [bool: 注釈を遅延評価する時は True]
#   補足: [import の位置が文書の先頭でなくても、直下の文であれば Python と同じく有効とみなす]
# }
def _has_postponed_annotations(tree: ast.AST) -> bool:
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in getattr(tree, "body", [])
    )


# {
#   責務: [_scan_assignment: 代入文を Python の評価の順に調べる（右辺を先に評価し、その後で対象の添字・属性の式を評価する）]
#   処理: [1: 右辺を調べる, 2: 左辺の各対象について、添字・属性の中の式を左から順に調べる, 3: 到達しない時も起動は調べ、結果は None にする]
#   引数: [statement: 代入文の構文ノード（Assign または値のある AnnAssign）, state: 文の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: 文の後の危険な名前の集合（到達しない時は None）]
#   補足: [対象の中の代入式（a[(x := ...)] = ...）は、右辺の起動を判定した後に反映する]
# }
def _scan_assignment(
    statement: ast.Assign | ast.AnnAssign, state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
    current = _scan(statement.value, state if state is not None else frozenset(), flow)
    for target in targets:
        current = _scan_target(target, current, flow)
    return None if state is None else current


# {
#   責務: [_annotation_evaluated: 注釈が定義の時点で評価される範囲かを判定する]
#   処理: [1: 遅延評価（postponed）の時は評価されない, 2: 関数の中の注釈は評価されない（PEP 526）, 3: それ以外（モジュール・クラス）は評価される]
#   引数: [flow: 解析中の状態]
#   戻り値: [bool: 注釈を定義の時点で評価するなら真]
# }
def _annotation_evaluated(flow: _Flow) -> bool:
    return not flow.postponed and not flow.function_scope


# {
#   責務: [_scan_target: 代入の対象の中の式（添字・属性の基の式と添字）を、代入の時点で評価の順に調べる]
#   処理: [1: 組・リストと展開は要素ごとに調べる, 2: 添字は基の式、次に添字の式を調べる, 3: 属性は基の式を調べる, 4: 名前は調べるものがない]
#   引数: [target: 代入の対象の式, running: 調べる前の危険な名前の集合, flow: 解析中の状態]
#   戻り値: [frozenset[str]: 調べた後の危険な名前の集合]
# }
def _scan_target(target: ast.AST, running: frozenset[str], flow: _Flow) -> frozenset[str]:
    if isinstance(target, (ast.Tuple, ast.List)):
        current = running
        for element in target.elts:
            current = _scan_target(element, current, flow)
        return current
    if isinstance(target, ast.Starred):
        return _scan_target(target.value, running, flow)
    if isinstance(target, ast.Subscript):
        current = _scan(target.value, running, flow)
        return _scan(target.slice, current, flow)
    if isinstance(target, ast.Attribute):
        return _scan(target.value, running, flow)
    return running


# {
#   責務: [_simple_effects: 代入や削除などの単純な文の、代入の反映を行い、文の後の危険な名前の集合を求める]
#   処理: [1: 代入と拡張代入の左辺を右辺の危険で書き換える（右辺は式の中の代入式を反映した後の状態で評価し、同時代入の対応は崩さない）, 2: del は名前を外す, 3: 式の中で反映された結果に、これを重ねる]
#   引数: [statement: 単純な文の構文ノード, state: 文の前の危険な名前の集合, scanned: 式を調べて反映した後の危険な名前の集合]
#   戻り値: [frozenset[str]: 文の後の危険な名前の集合]
# }
def _simple_effects(
    statement: ast.AST, state: frozenset[str], scanned: frozenset[str]
) -> frozenset[str]:
    new: set[str] = set(scanned)
    if isinstance(statement, ast.Assign):
        for target in statement.targets:
            _apply_pairs(new, target, statement.value, state)
    elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
        _apply_pairs(new, statement.target, statement.value, state)
    elif isinstance(statement, ast.AugAssign):
        # 対象の値は右辺より前に読まれるので、対象は実行前の状態、右辺は評価後の状態で判定する（右辺の再束縛で対象の危険を失わない）
        # 右辺は、並びの要素ごとに評価した時点の危険でも判定する（右辺の後の要素の再束縛で失わない）
        _, rhs_tainted = _scan_value(statement.value, state or frozenset(), _Flow(aliases={}))
        tainted = (
            expression_tainted(statement.target, state or frozenset())
            or rhs_tainted
            or expression_tainted(statement.value, scanned)
        )
        for leaf in _target_leaves(statement.target):
            _apply_target(new, leaf, tainted)
    elif isinstance(statement, ast.Delete):
        for target in statement.targets:
            if isinstance(target, ast.Name):
                new.discard(target.id)
    return frozenset(new)


# {
#   責務: [_apply_pairs: 代入の左辺と右辺を対応させ、対象ごとに反映する]
#   処理: [1: _assigned_values で対象ごとの危険を求める, 2: 対象ごとに _apply_target で反映する]
#   引数: [new: 反映先の危険な名前の集合（書き換える）, target: 左辺, value: 右辺, state: 代入の前の危険な名前の集合]
#   戻り値: [None]
# }
def _apply_pairs(new: set[str], target: ast.AST, value: ast.AST, state: frozenset[str]) -> None:
    for leaf, tainted in _assigned_values(target, value, state):
        _apply_target(new, leaf, tainted)


# {
#   責務: [_pattern_names: match の case の型パターンが捕まえる名前を集める]
#   処理: [1: as・* の名前を集める, 2: 辞書パターンの残りの名前を集める, 3: 名前の一覧を返す]
#   引数: [pattern: case のパターンの構文ノード]
#   戻り値: [list[str]: 捕まえる名前の一覧]
# }
def _pattern_names(pattern: ast.AST) -> list[str]:
    names: list[str] = []
    for sub in ast.walk(pattern):
        if isinstance(sub, (ast.MatchAs, ast.MatchStar)) and sub.name:
            names.append(sub.name)
        elif isinstance(sub, ast.MatchMapping) and sub.rest:
            names.append(sub.rest)
    return names


# {
#   責務: [_bind_captures: match の case が捕まえる名前を、主語の危険に合わせて反映する]
#   処理: [1: 到達しない状態（None）はそのまま返す, 2: 捕まえる名前を、主語が危険なら加え、安全なら外す, 3: 結果を凍結した集合で返す]
#   引数: [state: case の前の危険な名前の集合（到達しない時は None）, pattern: case のパターン, tainted: 主語が危険か]
#   戻り値: [frozenset[str] | None: 捕まえた名前を反映した集合（到達しない時は None）]
#   補足: [case x: の x は主語そのもの。主語が venv のパスなら、x も危険として追う]
# }
def _bind_captures(
    state: frozenset[str] | None, pattern: ast.AST, tainted: bool
) -> frozenset[str] | None:
    if state is None:
        return None
    new: set[str] = set(state)
    for name in _pattern_names(pattern):
        if tainted:
            new.add(name)
        else:
            new.discard(name)
    return frozenset(new)


# {
#   責務: [_own_nodes: 範囲（関数・モジュールなど）の中の節を、内側の関数・クラス・ラムダに入らずに集める]
#   処理: [1: 範囲の節から順に積む, 2: 内側の関数・クラス・ラムダは、その節を返さず中にも入らない, 3: それ以外の節の子を順に積む]
#   引数: [scope: 範囲の構文ノード]
#   戻り値: [Iterator[ast.AST]: その範囲の節]
#   補足: [内側の関数の中の同名の変数を、外の範囲の別名として数えないためのもの]
# }
def _own_nodes(scope: ast.AST) -> Iterator[ast.AST]:
    stack = [scope]
    while stack:
        current = stack.pop()
        yield current
        for child in ast.iter_child_nodes(current):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            stack.append(child)


# {
#   責務: [_alias_groups:範囲の中で代入によってつながる名前の集まり（同じ容器を指しうる名前）を求める]
#   処理: [1: x = y の代入から、両方の名前の結び付きを集める, 2: 結び付きをたどって、つながる名前の集まりを作る, 3: 名前ごとに、その集まりを返す]
#   引数: [scope: 範囲の構文ノード]
#   戻り値: [dict[str, frozenset[str]]: 名前から、同じ容器を指しうる名前の集まりへの対応]
#   補足: [流れを見ない保守的な近似。誤検出は起こりうるが、別名を経由した見逃しは起こさない]
# }
def _alias_groups(scope: ast.AST) -> dict[str, frozenset[str]]:
    links: dict[str, set[str]] = {}
    for node in _own_nodes(scope):
        # 代入式（(x := y)）は、同じ容器を指す名前を結ぶ
        if (
            isinstance(node, ast.NamedExpr)
            and isinstance(node.target, ast.Name)
            and isinstance(node.value, ast.Name)
        ):
            links.setdefault(node.target.id, set()).add(node.value.id)
            links.setdefault(node.value.id, set()).add(node.target.id)
        # 反復（for x in y）の要素の名前は、反復の対象の容器の要素を指すので、両方の名前を結ぶ（要素の変更は容器の中身の変更になる）
        if (
            isinstance(node, (ast.For, ast.AsyncFor))
            and isinstance(node.target, ast.Name)
            and isinstance(node.iter, ast.Name)
        ):
            links.setdefault(node.target.id, set()).add(node.iter.id)
            links.setdefault(node.iter.id, set()).add(node.target.id)
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        # 属性への代入（holder.command = x）は、受け手の対象と代入された名前を結ぶ（属性の中身の変更が受け手へ伝わる）
        if isinstance(node.value, ast.Name):
            for target in targets:
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                    links.setdefault(target.value.id, set()).add(node.value.id)
                    links.setdefault(node.value.id, set()).add(target.value.id)
        names = [target.id for target in targets if isinstance(target, ast.Name)]
        if isinstance(node.value, ast.Name):
            names.append(node.value.id)
        # 添字で取り出した値（x = container[0]）は、取り出し元の容器の要素なので、その容器の名前と結ぶ
        if isinstance(node.value, ast.Subscript) and isinstance(node.value.value, ast.Name):
            names.append(node.value.value.id)
        # 並び・組・集合の値（[x]・(x, y)）は、中に書いた名前の容器を含むので、対象の名前と中の名前を結ぶ（中身の変更が容器へ伝わる）
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
            for name in names:
                for element in node.value.elts:
                    if isinstance(element, ast.Name):
                        links.setdefault(name, set()).add(element.id)
                        links.setdefault(element.id, set()).add(name)
        # 同じ代入で結ばれる名前（連鎖代入の対象と代入元の名前）は、同じ容器を指しうるので互いに結ぶ
        for name in names:
            for other in names:
                if other != name:
                    links.setdefault(name, set()).add(other)
        # 組の代入（a, b = x, y）は、同じ位置の名前どうしを対応させて結ぶ
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Tuple, ast.List)):
            for target in node.targets:
                if not isinstance(target, (ast.Tuple, ast.List)) or len(target.elts) != len(
                    node.value.elts
                ):
                    continue
                for element, element_value in zip(target.elts, node.value.elts):
                    if isinstance(element, ast.Name) and isinstance(element_value, ast.Name):
                        links.setdefault(element.id, set()).add(element_value.id)
                        links.setdefault(element_value.id, set()).add(element.id)
    groups: dict[str, frozenset[str]] = {}
    for name in links:
        if name in groups:
            continue
        group = {name}
        stack = [name]
        while stack:
            current = stack.pop()
            for other in links.get(current, set()):
                if other not in group:
                    group.add(other)
                    stack.append(other)
        frozen = frozenset(group)
        for member in group:
            groups[member] = frozen
    return groups


# {
#   責務: [_record: 文の前後の危険な名前を、解析中の try の文すべてに集める（例外で途中で抜ける経路を見るため）]
#   処理: [1: 到達しない状態（None）は集めない, 2: 解析中の try の集合すべてに加える]
#   引数: [flow: 解析中の状態, state: その時点の危険な名前の集合（None は到達しない）]
#   戻り値: [None]
# }
def _record(flow: _Flow, state: frozenset[str] | None) -> None:
    if state is None:
        return
    for seen in flow.tries:
        seen.update(state)


# {
#   責務: [_run_block: 文の並びを順に解析し、最後の流れの危険な名前の集合を求める]
#   処理: [1: 各文の前後で _record に記録する, 2: _run_statement で文を解析する, 3: 最後の状態を返す]
#   引数: [statements: 文の並び, state: 初めの危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: 最後まで来た時の危険な名前の集合（到達しない時は None）]
# }
def _run_block(
    statements: list[ast.stmt], state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    for statement in statements:
        _record(flow, state)
        state = _run_statement(statement, state, flow)
        _record(flow, state)
    return state


# {
#   責務: [_run_statement: 1つの文を解析し、文の後の危険な名前の集合を求める]
#   処理: [1: 内側の関数・クラスは別の範囲なので飛ばす, 2: 分岐・繰り返し・with・try・match・return・break・continue はそれぞれの規則で扱う, 3: それ以外は起動を調べてから単純な文として反映する]
#   引数: [statement: 文の構文ノード, state: 文の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: 文の後の危険な名前の集合（到達しない時は None）]
#   補足: [到達しない文の中の起動も、安全な名前だけで調べる（危険な値の直接の書き込みは見る）]
# }
def _run_statement(
    statement: ast.stmt, state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        scanned = _scan_definition(statement, state, flow)
        if scanned is None:
            return None
        # 定義は名前に新しい値（関数・クラス）を束縛するので、前の危険は残さない
        return _bind(scanned, ast.Name(id=statement.name, ctx=ast.Store()), False)
    if isinstance(statement, (ast.Import, ast.ImportFrom)):
        if state is None:
            return None
        # import は名前に新しいモジュールを束縛するので、前の危険は残さない（* は名前を束縛しない）
        bound = state
        for alias in statement.names:
            if alias.name == "*":
                continue
            name = alias.asname or alias.name.split(".")[0]
            bound = _bind(bound, ast.Name(id=name, ctx=ast.Store()), False)
        return bound
    if isinstance(statement, ast.If):
        test_state = _scan_expression(statement.test, state, flow)
        then_out = _run_block(statement.body, test_state, flow)
        else_out = (
            _run_block(statement.orelse, test_state, flow) if statement.orelse else test_state
        )
        return _join(then_out, else_out)
    if isinstance(statement, (ast.For, ast.AsyncFor)):
        return _run_loop(statement, state, flow, statement.iter, statement.target)
    if isinstance(statement, ast.While):
        return _run_loop(statement, state, flow, statement.test, None)
    if isinstance(statement, (ast.With, ast.AsyncWith)):
        return _run_with(statement, state, flow)
    if isinstance(statement, (ast.Try, getattr(ast, "TryStar", ast.Try))):
        return _run_try(statement, state, flow)
    if isinstance(statement, ast.Match):
        return _run_match(statement, state, flow)
    if isinstance(statement, (ast.Break, ast.Continue)):
        _jump(statement, state, flow)
        return None
    if isinstance(statement, ast.Assert):
        return _run_assert(statement, state, flow)
    if isinstance(statement, (ast.Assign, ast.AnnAssign)) and statement.value is not None:
        scanned = _scan_assignment(statement, state, flow)
    elif isinstance(statement, ast.AnnAssign):
        # 値の無い注釈では、対象の基の式だけを先に調べ、注釈は後で評価される範囲でだけ調べる
        scanned = _scan_expression(statement.target, state, flow)
    else:
        scanned = _scan_expression(statement, state, flow)
    if isinstance(statement, (ast.Return, ast.Raise)):
        # 戻る・投げる時の式の効果は、途中で抜ける経路（try の例外側の finally）へ記録してから到達しないとする
        _record(flow, scanned)
        return None
    after = None if state is None or scanned is None else _simple_effects(statement, state, scanned)
    if isinstance(statement, ast.AnnAssign) and _annotation_evaluated(flow):
        # 注釈は、値の代入で名前を束縛した後の状態で調べる（Python は値を束縛してから注釈を評価する）
        after = _scan_expression(statement.annotation, after, flow)
    if after is None:
        return None
    return _spread_to_aliases(statement, after, flow)


# {
#   責務: [_spread_to_aliases: 添字・属性への代入で危険になった容器の、別名も危険にする]
#   処理: [1: 代入の左辺の添字・属性について、元の名前が危険な後の状態にあるかを調べる, 2: 危険なら、その名前と同じ対象を指す別名を加える]
#   引数: [statement: 代入の文, after: 文の後の危険な名前の集合, flow: 解析中の状態（別名の集まりを持つ）]
#   戻り値: [frozenset[str]: 別名を加えた後の危険な名前の集合]
#   補足: [元の名前だけを危険にすると、同じ容器を指す別名から起動する経路を見落とすため]
# }
def _spread_to_aliases(statement: ast.AST, after: frozenset[str], flow: _Flow) -> frozenset[str]:
    if isinstance(statement, ast.Assign):
        targets = list(statement.targets)
    elif isinstance(statement, (ast.AnnAssign, ast.AugAssign)):
        targets = [statement.target]
    else:
        return after
    spread: set[str] = set()
    for target in targets:
        for leaf in _target_leaves(target):
            # 複合代入（+= など）は、リストなら同じ容器を変えるので、名前の対象も別名へ伝える
            if isinstance(leaf, ast.Name) and not isinstance(statement, ast.AugAssign):
                continue
            root = _root_name(leaf)
            if root is not None and root in after:
                # 添字・属性・複合代入で危険になった容器は、中身が変えられたものとして記録する
                flow.mutated.add(root)
                spread.update(flow.aliases.get(root, frozenset({root})))
    return after | frozenset(spread)


# {
#   責務: [_container_mutated: 名前の容器（またはそれと同じ対象を指す別名）の中身が、危険な値で変えられたかを判定する]
#   処理: [1: 名前と、その別名の集まりを調べる, 2: どれかが中身を変えられた記録にあれば真]
#   引数: [name: 容器の名前, flow: 解析中の状態（中身を変えられた名前の記録を持つ）]
#   戻り値: [bool: 中身が危険な値で変えられていれば真]
#   補足: [名前の付け替え（x = ...）は記録しないので、中身の変更と区別できる]
# }
def _container_mutated(name: str, flow: _Flow) -> bool:
    return any(member in flow.mutated for member in flow.aliases.get(name, frozenset({name})))


# {
#   責務: [_jump: break と continue で抜ける時点の危険な名前を、最も内側の繰り返しの枠に集める]
#   処理: [1: 到達しない時や繰り返しの外なら何もしない, 2: break なら break の集合へ、continue なら continue の集合へ加える]
#   引数: [statement: break か continue の文, state: その時点の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [None]
# }
def _jump(statement: ast.stmt, state: frozenset[str] | None, flow: _Flow) -> None:
    if state is None or not flow.loops:
        return
    frame = flow.loops[-1]
    if isinstance(statement, ast.Break):
        frame.breaks = _join(frame.breaks, state)
    else:
        frame.continues = _join(frame.continues, state)


# {
#   責務: [_run_loop: for と while を、周回の先頭の危険な名前が変わらなくなるまで解析する]
#   処理: [1: 先頭の状態で条件か反復の式を調べ、対象を反映して本体を解析する, 2: 本体の結果と continue を先頭に合わせ、変わらなくなるまで繰り返す, 3: 抜けた後は else を通し、break の状態と合わせる]
#   引数: [loop: for または while の文, state: 繰り返しに入る時点の危険な名前の集合, flow: 解析中の状態, header: 条件または反復の式, target: for の対象（while は None）]
#   戻り値: [frozenset[str] | None: 繰り返しを抜けた後の危険な名前の集合]
#   補足: [else は通常の終わりの時だけ通り、break は else を通らない。集合は増えるだけなので、必ず終わる]
# }
def _run_loop(
    loop: ast.For | ast.AsyncFor | ast.While,
    state: frozenset[str] | None,
    flow: _Flow,
    header: ast.AST,
    target: ast.AST | None,
) -> frozenset[str] | None:
    frame = _LoopFrame()
    flow.loops.append(frame)
    # この繰り返しの中で中身が変えられた容器だけを数えるため、外の記録はいったん脇に置く
    outer_mutated = flow.mutated
    flow.mutated = set()
    # for の反復の式は、繰り返しに入る前に1回だけ評価する。while の条件は、周回ごとに評価する
    # 反復の対象の危険は、式を評価した時点の値で求める（式の中の再束縛の後の状態では求めない）
    if target is not None:
        head, iterable_tainted = (
            _scan_value(header, state, flow) if state is not None else (None, False)
        )
    else:
        head, iterable_tainted = state, False
    iterable_root = _root_name(header) if target is not None else None
    while True:
        if target is None:
            body_in = _scan_expression(header, head, flow)
        elif head is not None:
            body_in = _bind_target(head, target, iterable_tainted, flow)
        else:
            body_in = None
        body_out = _run_block(loop.body, body_in, flow)
        new_head = _join(head, _join(body_out, frame.continues))
        # 本体で反復の対象の容器の中身が危険な値で変えられたら、以後の反復の対象も危険とする（付け替えとは別に扱う）
        grown = (
            not iterable_tainted
            and iterable_root is not None
            and _container_mutated(iterable_root, flow)
        )
        if grown:
            iterable_tainted = True
        if new_head == head and not grown:
            break
        head = new_head
    flow.loops.pop()
    flow.mutated = outer_mutated | flow.mutated
    exit_state = _scan_expression(header, head, flow) if target is None else head
    exit_out = _run_block(loop.orelse, exit_state, flow) if loop.orelse else exit_state
    return _join(exit_out, frame.breaks)


# {
#   責務: [_run_with: with 文の対象（as の名前）と本体を解析する]
#   処理: [1: 式の中の起動を調べる, 2: as の名前は、式が危険なら危険にする, 3: 本体を解析し、途中の例外の状態を集める, 4: suppress なら、集めた例外の状態も後の経路へ合わせる]
#   引数: [statement: with 文, state: 文の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: 本体の後の危険な名前の集合]
# }
def _run_with(
    statement: ast.With | ast.AsyncWith,
    state: frozenset[str] | None,
    flow: _Flow,
) -> frozenset[str] | None:
    inner = state
    for item in statement.items:
        inner = _scan_expression(item.context_expr, inner, flow)
        if inner is not None and item.optional_vars is not None:
            tainted = _value_tainted(item.context_expr, inner)
            inner = _bind_target(inner, item.optional_vars, tainted, flow)
    # 本体の途中で投げた例外を、with の外へ抑止されて続く経路として集める（contextlib.suppress の場合）
    body_seen: set[str] = set(inner) if inner is not None else set()
    flow.tries.append(body_seen)
    out = _run_block(statement.body, inner, flow)
    flow.tries.pop()
    if any(_suppresses_exceptions(item.context_expr) for item in statement.items):
        out = _join(out, frozenset(body_seen))
    return out


# {
#   責務: [_suppresses_exceptions: with の項目の式が、例外を抑止する文脈マネージャ（contextlib.suppress）の呼び出しかを判定する]
#   処理: [1: 呼び出しの名前の最後が suppress なら真, 2: それ以外は偽]
#   引数: [expression: with の項目の式]
#   戻り値: [bool: 例外を抑止する呼び出しなら真]
#   補足: [他の文脈マネージャの __exit__ が例外を抑止するかは静的には分からないため、判定しない（既知の限界）]
# }
def _suppresses_exceptions(expression: ast.AST) -> bool:
    return isinstance(expression, ast.Call) and _name(expression.func).split(".")[-1] == "suppress"


# {
#   責務: [_run_assert: assert 文の条件と失敗メッセージを解析し、成功した時に続く危険な名前の集合を求める]
#   処理: [1: 条件を調べ、その後の状態を成功した時の続きとする, 2: 失敗メッセージは条件が偽の時だけ評価されるので、その効果は例外側へだけ記録する]
#   引数: [statement: assert 文, state: 文の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: 条件の後の危険な名前の集合（到達しない時は None）]
#   補足: [失敗メッセージの中の代入が、成功した時に続く束縛を消さないようにするため]
# }
def _run_assert(
    statement: ast.Assert, state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    after_test = _scan_expression(statement.test, state, flow)
    if statement.msg is not None:
        message_out = _scan_expression(statement.msg, after_test, flow)
        _record(flow, message_out)
    return after_test


# {
#   責務: [_run_try: try 文の本体・except・else・finally を解析する]
#   処理: [1: 本体の途中の危険な名前を集めながら本体を解析する, 2: except は、集めた危険な名前から始める, 3: else は本体の後の状態から、except と else の中の危険な名前を finally の例外側へ集めながら解析する, 4: finally を通し、結果を合わせる]
#   引数: [statement: try 文, state: 文の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: try 文の後の危険な名前の集合]
#   補足: [例外がどの文で起きるかは分からないので、本体の途中の状態をすべて except に渡す]
# }
def _run_try(
    statement: ast.Try | ast.stmt,
    state: frozenset[str] | None,
    flow: _Flow,
) -> frozenset[str] | None:
    frame = flow.loops[-1] if flow.loops else None
    outer_jumps = (frame.breaks, frame.continues) if frame is not None else (None, None)
    if frame is not None:
        # try の中の break・continue は、いったん枠の外に集めて、finally を通してから戻す
        frame.breaks, frame.continues = None, None
    seen: set[str] = set(state) if state is not None else set()
    flow.tries.append(seen)
    body_out = _run_block(statement.body, state, flow)
    flow.tries.pop()
    handler_in = frozenset(seen)
    # except と else の中で戻る・投げる経路の危険も finally の例外側へ渡すため、両方の間は集めておく（else の例外は except で捕まらない）
    handler_seen: set[str] = set(handler_in)
    flow.tries.append(handler_seen)
    out = _run_block(statement.orelse, body_out, flow) if statement.orelse else body_out
    # except* は、一致した節のすべてが順に実行されうるので、前の節の本体で増えた危険を後の節へ渡す。通常の except は1つだけ実行される
    is_star = isinstance(statement, getattr(ast, "TryStar", ()))
    carried: frozenset[str] = frozenset()
    for handler in statement.handlers:
        base = handler_in | carried if is_star else handler_in
        # except の型の式は、例外を捕まえる時に評価されるので、例外側の状態で調べてから本体を調べる
        handler_state = (
            _scan_expression(handler.type, base, flow) or frozenset()
            if handler.type is not None
            else base
        )
        # as の名前は、例外の値で置き換わるので、同じ名前の既存の危険を引き継がない
        if handler.name is not None:
            handler_state = frozenset(handler_state - {handler.name})
        handler_out = _run_block(handler.body, handler_state, flow)
        out = _join(out, handler_out)
        if is_star:
            # 例外で抜けた節の途中の危険も、後の節へ渡す（例外を投げた節の本体は戻らないため、_record で集めた状態を使う）
            carried = carried | frozenset(handler_seen) | (handler_out or frozenset())
    flow.tries.pop()
    exceptional = frozenset(handler_seen)
    pending = (frame.breaks, frame.continues) if frame is not None else (None, None)
    if frame is not None:
        frame.breaks, frame.continues = outer_jumps
    if statement.finalbody:
        # 例外で抜ける経路は、finally の中の起動を調べるだけで、後の文へは続かない
        _run_block(statement.finalbody, exceptional, flow)
        out = _run_block(statement.finalbody, out, flow)
        pending_breaks, pending_continues = pending
        if pending_breaks is not None:
            pending_breaks = _run_block(statement.finalbody, pending_breaks, flow)
        if pending_continues is not None:
            pending_continues = _run_block(statement.finalbody, pending_continues, flow)
        pending = (pending_breaks, pending_continues)
    if frame is not None:
        frame.breaks = _join(frame.breaks, pending[0])
        frame.continues = _join(frame.continues, pending[1])
    return out


# {
#   責務: [_run_match: match 文の各 case を解析し、どれにも当たらない経路と合わせる]
#   処理: [1: 主語の中の起動を調べる, 2: 各 case の本体を、文の前の状態から解析する, 3: どの case にも当たらない経路（文の前の状態）と合わせる]
#   引数: [statement: match 文, state: 文の前の危険な名前の集合（到達しない時は None）, flow: 解析中の状態]
#   戻り値: [frozenset[str] | None: match 文の後の危険な名前の集合]
# }
def _run_match(
    statement: ast.Match, state: frozenset[str] | None, flow: _Flow
) -> frozenset[str] | None:
    # 対象の危険は、評価の時点（対象の式の中の束縛より前）で判定する。束縛で後から付け替えた名前の危険を失わないため
    scanned_state, tainted = _scan_value(
        statement.subject, state if state is not None else frozenset(), flow
    )
    subject_state = None if state is None else scanned_state
    # 一致した case の本体の後の状態だけを集める（一致しない経路は fallthrough で扱う）
    out: frozenset[str] | None = None
    fallthrough: frozenset[str] | None = None
    for case in statement.cases:
        case_state = _bind_captures(_join(subject_state, fallthrough), case.pattern, tainted)
        guard_state = (
            _scan_expression(case.guard, case_state, flow) if case.guard is not None else case_state
        )
        out = _join(out, _run_block(case.body, guard_state, flow))
        fallthrough = _join(fallthrough, guard_state)
        # ガードのない全てを受ける case（case _: や case x:）の後は、どの case にも一致しない経路がないので、ここで打ち切る
        if (
            case.guard is None
            and isinstance(case.pattern, ast.MatchAs)
            and case.pattern.pattern is None
        ):
            return out
    return _join(out, fallthrough)


# {
#   責務: [_scope_body: 範囲の本体を文の並びとして返す。ラムダは本体の式を1つの式文として返す]
#   処理: [1: ラムダなら本体の式を式文に包み、位置を本体に合わせる, 2: それ以外は範囲の本体の文をそのまま返す]
#   引数: [scope: 範囲の構文ノード（モジュール・関数・クラス・ラムダ）]
#   戻り値: [list[ast.stmt]: 範囲の本体の文]
#   補足: [ラムダの本体は式なので、起動の判定のため式文として扱う。ラムダの引数の既定値は外の範囲で調べる]
# }
def _scope_body(scope: ast.AST) -> list[ast.stmt]:
    if isinstance(scope, ast.Lambda):
        return [ast.copy_location(ast.Expr(value=scope.body), scope.body)]
    return scope.body


# {
#   責務: [_launch_violations: 範囲（モジュール・関数・クラス・ラムダ）ごとに、危険な Python のパスを起動へ渡す箇所を見つける]
#   処理: [1: 範囲ごとに、空の状態から本体を順に解析する（ラムダは本体の式を1つの文として解析する）, 2: 危険な値を渡す起動を ARCH005 にする, 3: 行の順に並べて返す]
#   引数: [path: 解析するファイルのパス, tree: 解析済みの構文木]
#   戻り値: [list[Violation]: ARCH005 の一覧]
#   補足: [内側の関数・クラス・ラムダは、その範囲で別に解析する。代入は文の順に反映するので、別の関数の同名の変数や、後から安全な値に入れ替えた変数は誤検出しない]
# }
def _launch_violations(path: str, tree: ast.AST) -> list[Violation]:
    found: list[Violation] = []
    scopes: list[ast.AST] = [tree]
    scopes.extend(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))
    )
    postponed = _has_postponed_annotations(tree)
    for scope in scopes:
        flow = _Flow(
            aliases=_alias_groups(scope),
            postponed=postponed,
            function_scope=isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)),
        )
        _run_block(_scope_body(scope), frozenset(), flow)
        found.extend(
            Violation(
                path,
                call.lineno,
                "ARCH005",
                "venv/runtime Python path is passed to a call; another app must be launched through its API",
            )
            for call in flow.flagged.values()
        )
    return sorted(found, key=lambda item: item.line)


# {
#   責務: [inline_source: 起動の引数の式の中に、危険な Python パスが直接書かれているかを調べる]
#   処理: [1: 式の中を順に見る, 2: 危険なパスの式なら真, 3: 値を包む・パスを作る呼び出しは中まで見る, 4: それ以外の呼び出し（is_file() など）は引数だけ見て、呼び出し先の式は見ない]
#   引数: [node: 起動の引数の式]
#   戻り値: [bool: 危険なパスが直接書かれていれば真]
#   補足: [真偽値を返す呼び出しの受け手（Path(...) / "python.exe").is_file() の中のパス）は、起動される値ではないので数えない]
# }
def inline_source(node: ast.AST) -> bool:
    return any(is_venv_python_source(sub) for sub in _path_nodes(node))


# {
#   責務: [_is_safe_replacement: 受け手の名前を安全な名前へ入れ替える呼び出し（with_name('Touka.exe') など）かを判定する]
#   処理: [1: with_name・with_suffix の属性呼び出しか調べる, 2: 文字列の引数が全て安全な名前（Python の実行ファイル名でない）なら真]
#   引数: [call: 調べる呼び出しの構文ノード]
#   戻り値: [bool: 受け手の危険を引き継がない入れ替えなら真]
#   補足: [引数が文字列でない時は安全と言えないので偽。引数の中の危険な値は、呼び出し側で別に数える]
# }
def _is_safe_replacement(call: ast.Call) -> bool:
    if not isinstance(call.func, ast.Attribute) or call.func.attr not in FILENAME_REPLACING_CALLS:
        return False
    # 位置引数とキーワード引数（name=・suffix=）の両方を、文字列の定数として読む
    values = _call_arguments(call)
    names = [
        value.value
        for value in values
        if isinstance(value, ast.Constant) and isinstance(value.value, str)
    ]
    if not names or len(names) != len(values):
        return False
    if call.func.attr == "with_suffix":
        # 数字で始まる拡張子（.11）は、python3.11 の版の部分を残して別の版の Python 名になりうるので安全と見ない
        return all(name.lower() not in {".exe", ""} and not name[1:2].isdigit() for name in names)
    return not any(_is_python_binary_name(name) for name in names)


# {
#   責務: [_is_python_binary_name: 名前そのものが Python の実行ファイル名（python・python3.12・python.exe など）かを判定する]
#   処理: [1: 小文字にする（Windows は大文字小文字を区別しない）, 2: 実行ファイル名の一覧か、python の名前の規則に合えば真]
#   引数: [name: 実行ファイルの名前の文字列]
#   戻り値: [bool: Python の実行ファイル名なら真]
#   補足: [パスの区切りを含まない名前だけを見る。ディレクトリを含む並びは is_python_path_text で判定する]
# }
def _is_python_binary_name(name: str) -> bool:
    lowered = name.lower()
    return lowered in PYTHON_EXECUTABLE_NAMES or PYTHON_BINARY_NAME.match(lowered) is not None


# {
#   責務: [_path_nodes: 式の中の節を、パスの値として意味のある範囲だけ順に集める]
#   処理: [1: 式の中を見る, 2: パスを作らない呼び出し（is_file() など）は、引数だけ見て、呼び出し先（受け手）は見ない, 3: それ以外は子を全部見る]
#   引数: [node: 調べる式]
#   戻り値: [Iterator[ast.AST]: 見た節]
#   補足: [真偽値を返す呼び出しの受け手にあるパスや名前は、起動される値ではないので数えない]
# }
def _path_nodes(node: ast.AST) -> Iterator[ast.AST]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        if isinstance(current, ast.Attribute) and current.attr in (
            DIRECTORY_ATTRIBUTES | NON_EXECUTABLE_ATTRIBUTES
        ):
            # ディレクトリを指す属性（python.parent）や拡張子の属性（python.suffix）の中の名前は、実行ファイルの名前として数えない
            continue
        if (
            isinstance(current, ast.Compare)
            or (isinstance(current, ast.UnaryOp) and isinstance(current.op, ast.Not))
            or (
                isinstance(current, ast.Call)
                and _name(current.func).split(".")[-1]
                in NON_PATH_VALUE_CALLS | PATH_PREDICATE_CALLS
            )
        ):
            # 比較・否定や真偽値・数・ファイル判定を返す呼び出しは、起動される値（パス）にならないので中を見ない
            continue
        if isinstance(current, ast.IfExp):
            # 条件式は、選ばれうる2つの枝だけを見る（条件の判定に使われたパスは、起動される値ではない）
            stack.extend([current.body, current.orelse])
            continue
        if isinstance(current, ast.Call) and _is_safe_replacement(current):
            # 安全な名前への入れ替え（with_name('Touka.exe')）は、受け手の危険を引き継がない。引数だけ見る
            stack.extend([*current.args, *(keyword.value for keyword in current.keywords)])
            continue
        if (
            isinstance(current, ast.Call)
            and _name(current.func).split(".")[-1] not in PATH_PRODUCING_CALLS
        ):
            stack.extend([*current.args, *(keyword.value for keyword in current.keywords)])
        else:
            stack.extend(ast.iter_child_nodes(current))


# 起動を表す呼び出し名の目印（小文字で比べる）。例外の生成やログ出力は起動ではないので含めない
LAUNCH_NAME_MARKERS = ("launch", "spawn", "command", "popen", "exec", "run")


# {
#   責務: [is_launch_call: 呼び出しが別のプログラムを起動するものかを判定する]
#   処理: [1: subprocess の関数なら真, 2: 呼び出し名の末尾に起動を表す語（launch・command など）があれば真, 3: 値を包むだけの呼び出しや例外の生成は偽]
#   引数: [node: 呼び出しの構文ノード]
#   戻り値: [bool: 起動に関係する呼び出しなら真]
#   補足: [名前による判定なので、起動を表さない名前の関数に渡す経路は検出できない。その時は baseline ではなく規則の追加で扱う]
# }
def is_launch_call(node: ast.Call) -> bool:
    called = _name(node.func)
    if called in WRAPPER_CALLS or called.split(".")[-1].endswith(("Error", "Exception")):
        return False
    if called.startswith("subprocess."):
        return True
    last = called.split(".")[-1].lower()
    return any(marker in last for marker in LAUNCH_NAME_MARKERS)


# {
#   責務: [references_any: 式の中に指定した変数名のどれかが現れるかを調べる]
#   処理: [式の中の名前を順に見て、集合に含まれれば真を返す]
#   引数: [node: 調べる式, names: 変数名の集合]
#   戻り値: [bool: 含まれれば真]
# }
def references_any(node: ast.AST, names: set[str]) -> bool:
    return any(isinstance(sub, ast.Name) and sub.id in names for sub in _path_nodes(node))


# {
#   責務: [is_venv_sys_path_call: sys.path への追加・site.addsitedir が別環境の venv や site-packages を指すかを判定する]
#   処理: [1: 呼び出し先が sys.path への追加か site.addsitedir かを見る, 2: 引数の文字列の定数に区切り付きの venv・site-packages の目印があるかを見る]
#   引数: [node: 呼び出しの構文ノード]
#   戻り値: [bool: venv・site-packages を指す追加なら真]
#   補足: [__file__ など自アプリの場所だけを追加する呼び出しは、目印が無いので違反にしない]
# }
def is_venv_sys_path_call(node: ast.Call) -> bool:
    if _name(node.func) not in SYS_PATH_CALLS:
        return False
    for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
        for sub in ast.walk(argument):
            if (
                isinstance(sub, ast.Constant)
                and isinstance(sub.value, str)
                and VENV_PATH_MARKER.search(sub.value)
            ):
                return True
    return False


# {
#   責務: [_shell_command_heads: シェル文字列の各部分（&& || ; | & で区切った単位）で実行されるコマンドの先頭の語を返す]
#   処理: [1: 区切り記号で分ける, 2: 各部分を引用符を残して語に分ける, 3: 先頭の cd（/d と移動先）と env（オプションと NAME=値）を読み飛ばす, 4: 残った先頭の語を引用符を外して集める]
#   引数: [command: シェル文字列]
#   戻り値: [list[str]: 各部分の先頭の語の一覧（実行されるコマンドが無い部分は含めない）]
#   補足: [区切りは引用符の内外を区別せず分ける（引用符内の区切りでの過検出は小さいとみなす）。変数に入った文字列は対象外（既知の限界）]
# }
def _shell_command_heads(command: str) -> list[str]:
    heads: list[str] = []
    for part in _SHELL_SEPARATOR.split(command):
        try:
            tokens = shlex.split(part, posix=False)
        except ValueError:
            tokens = part.split()
        # cd の移動先と env の前置きは実行されるコマンドではないので読み飛ばす
        while tokens:
            word = tokens[0].lower()
            if word == "cd":
                tokens = tokens[1:]
                if tokens and tokens[0].lower() == "/d":
                    tokens = tokens[1:]
                tokens = tokens[1:]
            elif word == "env":
                tokens = tokens[1:]
                while tokens and (tokens[0].startswith("-") or "=" in tokens[0]):
                    tokens = tokens[1:]
            else:
                break
        if tokens:
            heads.append(tokens[0].strip("\"'"))
    return heads


# {
#   責務: [shell_python_kind: os.system・os.popen・shell=True の文字列で実行される Python の起動かを判定する]
#   処理: [1: 呼び出しの先頭引数が文字列の定数かを見る, 2: 各部分の先頭の語を集める, 3: いずれかが PATH の Python 名なら PATH、区切りを含む Python のパスなら runtime を返す]
#   引数: [node: 呼び出しの構文ノード]
#   戻り値: [str | None: "PATH" か "runtime"。該当しなければ None]
#   補足: [変数に入った文字列や f 文字列は対象外（既知の限界）。PATH を runtime より優先する]
# }
def shell_python_kind(node: ast.Call) -> str | None:
    shell_call = _name(node.func) in SHELL_CALLS or any(
        keyword.arg == "shell"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for keyword in node.keywords
    )
    if not shell_call or not node.args:
        return None
    command = node.args[0]
    if not (isinstance(command, ast.Constant) and isinstance(command.value, str)):
        return None
    heads = _shell_command_heads(command.value)
    if any(head.lower() in PYTHON_COMMANDS for head in heads):
        return "PATH"
    if any(("/" in head or "\\" in head) and is_python_path_text([head]) for head in heads):
        return "runtime"
    return None


# {
#   責務: [scan_source: 1つのソースを解析し、境界の違反（ARCH000〜ARCH006）を見つける]
#   処理: [1: 構文木を作る, 2: import・起動・PATH の Python を規則ごとに見る, 3: 実行コードでは venv の Python の起動経路を範囲ごとに追う]
#   引数: [path: 解析するファイルの相対パス（scripts/ の下かで規則の対象が変わる）, source: ソースの文字列]
#   戻り値: [list[Violation]: 見つけた違反の一覧（違反が無ければ空）]
#   エラー: [構文エラーは ARCH000 の違反にして返す（例外は投げない）]
# }
def scan_source(path: str, source: str) -> list[Violation]:
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        return [
            Violation(
                path, exc.lineno or 0, "ARCH000", "Python syntax error prevents boundary analysis"
            )
        ]

    violations: list[Violation] = []
    runtime_scope = path.replace("\\", "/").startswith("scripts/")
    tab_scope = path.replace("\\", "/").startswith("scripts/tabs/")

    for node in ast.walk(tree):
        if runtime_scope and isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_IMPORT_PREFIXES:
                    violations.append(
                        Violation(
                            path,
                            node.lineno,
                            "ARCH001",
                            f"direct import of external app namespace: {alias.name}",
                        )
                    )
        elif runtime_scope and isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in FORBIDDEN_IMPORT_PREFIXES:
                violations.append(
                    Violation(
                        path,
                        node.lineno,
                        "ARCH001",
                        f"direct import of external app namespace: {node.module}",
                    )
                )

        if tab_scope and isinstance(node, ast.Attribute) and _name(node) == "sys.executable":
            violations.append(
                Violation(
                    path,
                    node.lineno,
                    "ARCH002",
                    "runtime tab depends on sys.executable; launch a packaged exe or use an API instead",
                )
            )

        if isinstance(node, ast.Call):
            called = _name(node.func)
            if runtime_scope and is_venv_sys_path_call(node):
                violations.append(
                    Violation(
                        path,
                        node.lineno,
                        "ARCH006",
                        "sys.path or site must not include another app's venv or site-packages; use its API",
                    )
                )
            if runtime_scope:
                kind = shell_python_kind(node)
                # subprocess の shell=True で venv の Python を指す場合は ARCH005（経路の追跡）が既に扱うので、重複させない
                if kind == "PATH":
                    violations.append(
                        Violation(
                            path,
                            node.lineno,
                            "ARCH003",
                            "PATH Python shell command is forbidden; launch a packaged exe or use an API",
                        )
                    )
                elif kind == "runtime" and called in SHELL_CALLS:
                    violations.append(
                        Violation(
                            path,
                            node.lineno,
                            "ARCH005",
                            "venv/runtime Python path is passed to a shell command; another app must be launched through its API",
                        )
                    )
            if called == "shutil.which" and node.args and isinstance(node.args[0], ast.Constant):
                value = str(node.args[0].value).lower()
                if value in PYTHON_COMMANDS:
                    violations.append(
                        Violation(
                            path,
                            node.lineno,
                            "ARCH003",
                            f"PATH Python discovery is forbidden: {value}",
                        )
                    )

            if (
                called
                in {
                    "subprocess.Popen",
                    "subprocess.run",
                    "subprocess.call",
                    "subprocess.check_call",
                    "subprocess.check_output",
                }
                and node.args
            ):
                command = node.args[0]
                if isinstance(command, (ast.List, ast.Tuple)) and command.elts:
                    first = command.elts[0]
                    if (
                        isinstance(first, ast.Constant)
                        and str(first.value).lower() in PYTHON_COMMANDS
                    ):
                        violations.append(
                            Violation(
                                path,
                                node.lineno,
                                "ARCH003",
                                f"PATH Python subprocess is forbidden: {first.value}",
                            )
                        )
                    if _name(first) == "sys.executable":
                        violations.append(
                            Violation(
                                path,
                                node.lineno,
                                "ARCH004",
                                "sys.executable must not launch another app/script",
                            )
                        )

    if runtime_scope:
        violations.extend(_launch_violations(path, tree))

    return violations


# {
# 責務: [ load_baseline: 既存違反の許容数を記録したbaseline JSONを読み込む ]
# 処理: [ 1: fileが無ければ空の辞書を返す, 2: JSONを読む, 3: (path, rule)をkeyに許容件数と理由を集める ]
# 引数: [ path: baseline JSONのpath ]
# 戻り値: [ result: (path, rule)をkeyとする(許容件数, 理由)の辞書 ]
# エラー: [ OSError・ValueError・KeyError: 読めない、または形式が不正 ]
# 副作用: [ baseline fileを読む（書き込みは無い） ]
# }
def load_baseline(path: Path) -> dict[tuple[str, str], tuple[int, str]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    result: dict[tuple[str, str], tuple[int, str]] = {}
    for item in data.get("allow", []):
        result[(item["path"], item["rule"])] = (int(item["max_count"]), item["reason"])
    return result


# {
# 責務: [ scan_repository: scripts配下の違反をbaselineと照合する ]
# 処理: [ 1: baselineを読む, 2: scripts配下の*.pyを昇順に検査する, 3: (path, rule)ごとの件数を数える, 4: 許容超過と理由欠落を記録する, 5: 減らせる許容数も記録する, 6: 違反一覧と不一致一覧を返す ]
# 引数: [ root: repository root, baseline_path: baseline JSONのpath（Noneなら既定の場所） ]
# 戻り値: [ result: (違反一覧, エラー文字列のlist)のtuple ]
# 副作用: [ scripts配下のPython fileを読む（書き込みは無い） ]
# }
def scan_repository(
    root: Path, baseline_path: Path | None = None
) -> tuple[list[Violation], list[str]]:
    baseline = load_baseline(
        baseline_path or root / "tools/architecture/app_boundary_baseline.json"
    )
    found: list[Violation] = []
    for path in sorted((root / "scripts").rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        found.extend(scan_source(rel, path.read_text(encoding="utf-8")))

    counts = Counter((item.path, item.rule) for item in found)
    errors: list[str] = []
    for key, count in sorted(counts.items()):
        allowed, reason = baseline.get(key, (0, ""))
        if count > allowed:
            errors.append(f"{key[0]} {key[1]}: {count} violation(s), baseline allows {allowed}")
        elif allowed and not reason.strip():
            errors.append(f"{key[0]} {key[1]}: baseline reason is required")
    for key, (allowed, _) in sorted(baseline.items()):
        count = counts.get(key, 0)
        if count < allowed:
            errors.append(f"{key[0]} {key[1]}: baseline can be reduced from {allowed} to {count}")
    return found, errors


# {
# 責務: [ main: app boundary検査CLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: rootとbaselineの場所を決める, 3: scan_repositoryで検査する, 4: 違反とエラーを表示する, 5: エラーがあれば失敗codeを返す ]
# 引数: [ argv: コマンドライン引数のlist（Noneならsys.argv[1:]）, --root: repository root（既定は上位2階層）, --baseline: baseline JSONのpath（既定はtools/architecture/app_boundary_baseline.json） ]
# 戻り値: [ code: 0は合格、1は不合格 ]
# 副作用: [ 標準出力へ表示する ]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Enforce API-only boundaries between packaged apps/services."
    )
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    baseline = (
        args.baseline.resolve()
        if args.baseline
        else root / "tools/architecture/app_boundary_baseline.json"
    )
    found, errors = scan_repository(root, baseline)
    for item in found:
        print(f"[{item.rule}] {item.path}:{item.line}: {item.message}")
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: app boundary check ({len(found)} baselined violation(s), no new violations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
