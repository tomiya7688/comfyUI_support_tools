from __future__ import annotations

import argparse
import ast
import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


FORBIDDEN_IMPORT_PREFIXES = ("nuno", "modules", "webui")
PYTHON_COMMANDS = {"python", "python3", "py", "python.exe", "pythonw.exe"}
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
    }
)
# 受け手のファイル名や拡張子を入れ替える呼び出し（受け手の危険を引き継がない）
FILENAME_REPLACING_CALLS = frozenset({"with_name", "with_suffix"})
# ディレクトリを指す属性（その下の名前は、実行ファイルの名前ではない）
DIRECTORY_ATTRIBUTES = frozenset({"parent", "parents"})
# 真偽値や数を返す呼び出し（その中のパスは、起動される値にならない）
NON_PATH_VALUE_CALLS = frozenset({"bool", "isinstance", "issubclass", "hasattr", "callable", "len"})


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    rule: str
    message: str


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
#   処理: [1: 式の中を見る, 2: 文字列の定数を集める, 3: パスを作らない呼び出し（is_file() など）の中は見ない, 4: 書かれた順に並べて返す]
#   引数: [node: 調べる式]
#   戻り値: [list[ast.Constant]: 文字列の定数（書かれた順）]
#   補足: [真偽値を返す呼び出しの受け手にあるパスは、パスの部品として数えない]
# }
def _path_constants(node: ast.AST) -> list[ast.Constant]:
    found: list[ast.Constant] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, ast.BinOp) and _string_value(current) is not None:
            # 文字列の連結（'python' + '.exe'）は、1つの文字列の部品として扱う
            text_value = _string_value(current)
            found.append(
                ast.Constant(value=text_value, lineno=current.lineno, col_offset=current.col_offset)
            )
            continue
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            found.append(current)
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
    if any(component in PYTHON_EXECUTABLE_NAMES for component in components):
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
def scope_statements(scope: ast.AST) -> Iterator[ast.AST]:
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(node))


# {
#   責務: [propagates_taint: 代入の右辺が、危険な Python パスを入れた容器や包む呼び出しかを判定する]
#   処理: [1: リスト・タプル・連結式なら、中に危険な名前があれば真, 2: str などの包む呼び出しも同じ, 3: 任意の関数の戻り値は追跡しない]
#   引数: [value: 代入の右辺, tainted: その時点で危険な名前の集合]
#   戻り値: [bool: 危険な値を引き継ぐなら真]
#   補足: [任意の関数の戻り値まで追うと、同じ起動を二重に数えるため、容器と包む呼び出しに限る]
# }
def propagates_taint(value: ast.AST, tainted: set[str]) -> bool:
    if isinstance(value, ast.Subscript):
        # 危険な容器の要素（command[0]）は、容器の危険を引き継ぐ（要素ごとの追跡はしない）
        return references_any(value.value, tainted)
    if isinstance(value, ast.Call) and _name(value.func).split(".")[-1] in FILENAME_REPLACING_CALLS:
        # 名前や拡張子を入れ替える呼び出し: 引数に危険な値があれば危険。受け手が危険でも、入れ替え後も
        # Python の実行ファイル名のままなら危険を引き継ぐ（例: with_suffix('.exe')）
        arguments = [*value.args, *(keyword.value for keyword in value.keywords)]
        if any(references_any(argument, tainted) for argument in arguments):
            return True
        if not isinstance(value.func, ast.Attribute) or not references_any(
            value.func.value, tainted
        ):
            return False
        names = [
            arg.value
            for arg in value.args
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
        ]
        if _name(value.func).split(".")[-1] == "with_suffix":
            return any(name.lower() == ".exe" for name in names)
        return any(is_python_path_text([name]) for name in names)
    if isinstance(value, ast.Name):
        # 危険な名前をそのまま別の名前へ代入した場合は、危険を引き継ぐ
        return value.id in tainted
    if isinstance(value, ast.IfExp):
        # 条件式は、選ばれうる2つの枝だけを見る（条件の真偽値は見ない）
        return any(
            references_any(branch, tainted) or inline_source(branch)
            for branch in (value.body, value.orelse)
        )
    if isinstance(value, (ast.List, ast.Tuple, ast.BinOp, ast.BoolOp, ast.JoinedStr)) or (
        isinstance(value, ast.Call) and _name(value.func).split(".")[-1] in PATH_PRODUCING_CALLS
    ):
        if references_any(value, tainted):
            return True
        return inline_source(value)
    return False


# {
#   責務: [apply_assignments: 与えた状態から、代入を終わりの位置順に反映し、ある位置までの危険な名前の集合を求める]
#   処理: [1: 与えた状態を複製する, 2: 停止の位置より後に終わる代入は無視する, 3: 右辺が危険な式か、危険な値を引き継ぐ容器なら左辺を危険にする, 4: 直線の流れでの安全な代入だけ危険を外す]
#   引数: [state: 初めの危険な名前の集合, assigns: 終わりの位置（行・列）順の代入（左辺の名前・右辺・条件分岐の中か）, stop: 反映を止める位置（行・列）。None なら最後まで]
#   戻り値: [set[str]: 停止の位置の時点で危険な名前の集合]
#   補足: [条件分岐や入れ子の中の安全な代入では危険を外さない（実行されないかもしれないため、保守的に残す）。同じ行の「代入; 起動」も正しく扱う]
# }
def apply_assignments(
    state: set[str],
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]],
    stop: tuple[int, int] | None,
) -> set[str]:
    tainted = set(state)
    index = 0
    while index < len(assigns):
        assign_end = assigns[index][0]
        if stop is not None and assign_end > stop:
            break
        # 同じ文（同時の代入）の右辺は、文の前の状態に対して全部評価してから、左辺を更新する
        group = []
        while index < len(assigns) and assigns[index][0] == assign_end:
            group.append(assigns[index])
            index += 1
        before = set(tainted)
        decided = [
            (targets, is_venv_python_source(value) or propagates_taint(value, before), conditional)
            for _, targets, value, conditional in group
        ]
        for targets, value_tainted, conditional in decided:
            for name in targets:
                if value_tainted:
                    tainted.add(name)
                elif not conditional:
                    tainted.discard(name)
    return tainted


# {
#   責務: [tainted_before: ある位置より前に終わった代入を順に反映し、その時点で危険な Python パスの名前を求める]
#   処理: [1: 空の状態から始める, 2: 位置より後に終わる代入は無視する, 3: 代入を終わりの位置順に反映する]
#   引数: [assigns: 終わりの位置（行・列）順の代入（左辺の名前・右辺・条件分岐の中か）, position: 調べる位置（行・列）]
#   戻り値: [set[str]: その位置の時点で危険な名前の集合]
# }
def tainted_before(
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]], position: tuple[int, int]
) -> set[str]:
    return apply_assignments(set(), assigns, position)


# {
#   責務: [_suite_nodes: 1つの文と、その中の節（内側の関数・クラス・lambda には入らない）を順に集める]
#   処理: [1: 文そのものを返す, 2: 内側の関数・クラス・lambda でなければ、その中の節を返す]
#   引数: [statement: 文の構文ノード]
#   戻り値: [Iterator[ast.AST]: 文と、その中の節]
# }
def _suite_nodes(statement: ast.AST) -> Iterator[ast.AST]:
    yield statement
    if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
        yield from scope_statements(statement)


# {
#   責務: [binding_entries: 代入文や for 文から、名前が値を受け取る追跡の単位を作る]
#   処理: [1: for 文は、対象の名前を反復する式（iter）の値で受け取る, 2: 代入文は値のあるものだけ、assignment_entries で作る, 3: それ以外は作らない]
#   引数: [node: 文の構文ノード, conditional: 条件分岐や入れ子の中の文か]
#   戻り値: [list[tuple[tuple[int, int], list[str], ast.AST, bool]]: 追跡の単位（終わりの位置・名前・値・条件分岐の中か）]
# }
def binding_entries(
    node: ast.AST, conditional: bool
) -> list[tuple[tuple[int, int], list[str], ast.AST, bool]]:
    if isinstance(node, (ast.For, ast.AsyncFor)):
        end = (node.iter.end_lineno or node.iter.lineno, node.iter.end_col_offset or 0)
        return [(end, _target_names(node.target), node.iter, conditional)]
    if isinstance(node, ast.AugAssign):
        # 拡張代入（x += y）は、対象の既存の値と右辺の両方を受け取る
        end = (node.end_lineno or node.lineno, node.end_col_offset or 0)
        combined = ast.BinOp(left=node.target, op=node.op, right=node.value)
        return [(end, _target_names(node.target), combined, conditional)]
    if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
        return assignment_entries(node, conditional)
    return []


# {
#   責務: [_venv_value: 危険な Python のパスを表す式（追跡用）を作る]
#   処理: [venv_python(...) の呼び出しの式を作る]
#   戻り値: [ast.AST: 危険な値を表す式]
# }
def _venv_value() -> ast.AST:
    return ast.Call(func=ast.Name(id="venv_python", ctx=ast.Load()), args=[], keywords=[])


# {
#   責務: [_node_span: 節の開始と終了の位置（行・列）を求める]
#   処理: [1: 開始の行と列を取る, 2: 終了の行と列を取る（無ければ開始）]
#   引数: [node: 構文ノード]
#   戻り値: [tuple[tuple[int, int], tuple[int, int]]: 開始と終了の位置]
# }
def _node_span(node: ast.AST) -> tuple[tuple[int, int], tuple[int, int]]:
    return (node.lineno, node.col_offset), (
        node.end_lineno or node.lineno,
        node.end_col_offset or 0,
    )


# {
#   責務: [_inside_loop: ある繰り返しが、別の繰り返しの中に入っているかを判定する]
#   処理: [1: 両方の位置を求める, 2: 内側の開始が外側の開始より後で、終了が外側以内なら真]
#   引数: [inner: 内側かもしれない繰り返し, outer: 外側かもしれない繰り返し]
#   戻り値: [bool: 内側が外側の中に入っていれば真]
# }
def _inside_loop(inner: ast.AST, outer: ast.AST) -> bool:
    inner_start, inner_end = _node_span(inner)
    outer_start, outer_end = _node_span(outer)
    return outer_start < inner_start and inner_end <= outer_end


# {
#   責務: [loop_top: 繰り返しに入る時点の危険な名前の集合（周回の先頭の状態）と、本体の代入の列を求める]
#   処理: [1: 繰り返しに入る前の状態を求める, 2: 本体の代入を文の順に並べる（else の節は含めない）, 3: 本体を1周した結果を加えた状態が変わらなくなるまで繰り返す]
#   引数: [loop: for または while の構文ノード, assigns: 範囲全体の代入（終わりの位置順）]
#   戻り値: [tuple[set[str], list[tuple[tuple[int, int], list[str], ast.AST, bool]]]: 周回の先頭の危険な名前の集合と、本体の代入の列]
#   補足: [本体の直下の安全な代入は、起動より前なら危険を外す。条件分岐の中の代入は外さない]
# }
def loop_top(
    loop: ast.AST,
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]],
    start: set[str] | None = None,
) -> tuple[set[str], list[tuple[tuple[int, int], list[str], ast.AST, bool]]]:
    if start is None:
        start = tainted_before(assigns, (loop.lineno, loop.col_offset))
    direct_body = {id(statement) for statement in loop.body}
    body_assigns = [
        entry
        for statement in loop.body
        for node in _suite_nodes(statement)
        for entry in binding_entries(node, id(node) not in direct_body)
    ]
    # 繰り返し自身の対象（for の変数）は、周回ごとに受け取る。内側の繰り返しは、その抜けた後の状態に置き換える
    own = binding_entries(loop, False)
    nested = [
        node
        for statement in loop.body
        for node in _suite_nodes(statement)
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While))
    ]
    # 周回の先頭の状態が変わらなくなるまで、本体を反映する。各周回の先頭の危険な名前は、内側の繰り返しの出口の計算に渡す
    # （何周目で危険になるかは問わない）
    top = set(start)
    while True:
        entry_state = [
            ((loop.lineno, loop.col_offset), [name], _venv_value(), False) for name in sorted(top)
        ]
        loop_assigns = sorted(
            own + with_loop_exits(entry_state + body_assigns, nested), key=lambda item: item[0]
        )
        grown = top | start | apply_assignments(top, loop_assigns, None)
        if grown == top:
            return top, loop_assigns
        top = grown


# {
#   責務: [_raw_body_entries: 繰り返しの本体の代入を、内側の繰り返しを置き換えずに文の順に並べる]
#   処理: [1: 本体の文と、その中の節を順に見る, 2: 代入と for の対象を追跡の単位にする, 3: 終わりの位置順に並べる]
#   引数: [loop: for または while の構文ノード]
#   戻り値: [list[tuple[tuple[int, int], list[str], ast.AST, bool]]: 本体の追跡の単位（終わりの位置順）]
# }
def _raw_body_entries(loop: ast.AST) -> list[tuple[tuple[int, int], list[str], ast.AST, bool]]:
    direct_body = {id(statement) for statement in loop.body}
    return sorted(
        (
            entry
            for statement in loop.body
            for node in _suite_nodes(statement)
            for entry in binding_entries(node, id(node) not in direct_body)
        ),
        key=lambda item: item[0],
    )


# {
#   責務: [loop_state_before: 繰り返しの中の起動の時点で危険な名前を求める（前の周回で後から入った値も含める）]
#   処理: [1: 周回の先頭の状態と本体の代入を求める, 2: 本体の代入を起動の位置まで順に反映する]
#   引数: [loop: for または while の構文ノード, assigns: 範囲全体の代入（終わりの位置順）, position: 起動の位置（行・列）]
#   戻り値: [set[str]: 起動の時点で危険な名前の集合]
# }
def loop_state_before(
    loop: ast.AST,
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]],
    position: tuple[int, int],
    start: set[str] | None = None,
) -> set[str]:
    top, loop_assigns = loop_top(loop, assigns, start)
    return apply_assignments(top, loop_assigns, position)


# {
#   責務: [_unconditional_else: 繰り返しの else の節のうち、必ず実行される文の識別子を求める]
#   処理: [1: 繰り返しに break があれば、else は必ず実行されないため空にする, 2: break がなければ else の直下の文を返す]
#   引数: [loop: for または while の構文ノード]
#   戻り値: [set[int]: 必ず実行される else の直下の文の識別子]
# }
def _unconditional_else(loop: ast.AST) -> set[int]:
    if any(isinstance(sub, ast.Break) for sub in ast.walk(loop)):
        return set()
    return {id(statement) for statement in loop.orelse}


# {
#   責務: [loop_else_state: 繰り返しの else の節の中の起動の時点で危険な名前を求める]
#   処理: [1: 本体を抜けた時点の状態を求める, 2: else の節の代入を起動の位置まで順に反映する]
#   引数: [loop: for または while の構文ノード, assigns: 範囲全体の代入（終わりの位置順）, position: 起動の位置（行・列）]
#   戻り値: [set[str]: 起動の時点で危険な名前の集合]
#   補足: [else の節は、本体が最後まで回った後に1回だけ実行されるため、本体の周回の先頭の状態は使わない]
# }
def loop_else_state(
    loop: ast.AST,
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]],
    position: tuple[int, int],
    start: set[str] | None = None,
) -> set[str]:
    top, body_assigns = loop_top(loop, assigns, start)
    exit_state = top | apply_assignments(top, body_assigns, None)
    direct_else = _unconditional_else(loop)
    else_assigns = sorted(
        (
            entry
            for statement in loop.orelse
            for node in _suite_nodes(statement)
            for entry in binding_entries(node, id(node) not in direct_else)
        ),
        key=lambda item: item[0],
    )
    return apply_assignments(exit_state, else_assigns, position)


# {
#   責務: [_loop_state_for_call: 繰り返しの中の起動の時点で危険な名前を、起動が本体か else の節かに応じて求める]
#   処理: [1: 起動が else の節の中なら else の状態を求める, 2: それ以外は本体の状態を求める]
#   引数: [loop: 起動を含む繰り返し, call: 起動の呼び出し, assigns: 代入（終わりの位置順）, position: 起動の位置（行・列）]
#   戻り値: [set[str]: 起動の時点で危険な名前の集合]
# }
def _loop_state_for_call(
    loop: ast.AST,
    call: ast.AST,
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]],
    position: tuple[int, int],
    start: set[str] | None = None,
) -> set[str]:
    if any(sub is call for statement in loop.orelse for sub in ast.walk(statement)):
        return loop_else_state(loop, assigns, position, start)
    return loop_state_before(loop, assigns, position, start)


# {
#   責務: [with_loop_exits: 最も外側の繰り返しの範囲の代入を、繰り返しを抜けた後の状態に置き換える]
#   処理: [1: 外側の繰り返しを順に、更新中の代入の列で処理する, 2: 範囲内の本体の代入を取り除く, 3: 抜けた時点の危険な名前を繰り返しの終わりの代入として加える, 4: else の節の代入は、条件付きの代入として残す]
#   引数: [assigns: 範囲全体の代入（終わりの位置順）, loops: 範囲の繰り返し（for・while）]
#   戻り値: [list[tuple[tuple[int, int], list[str], ast.AST, bool]]: 繰り返しの代入を置き換えた代入（終わりの位置順）]
#   補足: [繰り返しの後に起動する場合も、周回をまたいで入った危険な値を引き継ぐ。続けて書かれた繰り返しも、前の繰り返しの結果を見る]
# }
def with_loop_exits(
    assigns: list[tuple[tuple[int, int], list[str], ast.AST, bool]],
    loops: list[ast.AST],
) -> list[tuple[tuple[int, int], list[str], ast.AST, bool]]:
    outermost = [
        loop
        for loop in loops
        if not any(_inside_loop(loop, other) for other in loops if other is not loop)
    ]
    result = list(assigns)
    for loop in outermost:
        start, end = _node_span(loop)
        top, loop_assigns = loop_top(loop, result)
        exit_state = top | apply_assignments(top, loop_assigns, None)
        names = sorted({name for _, targets, _, _ in loop_assigns for name in targets})
        kept = [entry for entry in result if not (start <= entry[0] <= end)]
        added = [
            (
                end,
                [name],
                (
                    ast.Call(func=ast.Name(id="venv_python", ctx=ast.Load()), args=[], keywords=[])
                    if name in exit_state
                    else ast.Constant(value=None)
                ),
                False,
            )
            for name in names
        ]
        direct_else = _unconditional_else(loop)
        else_assigns = [
            entry
            for statement in loop.orelse
            for node in _suite_nodes(statement)
            for entry in binding_entries(node, id(node) not in direct_else)
        ]
        # else の節の代入は、抜けた時点の代入の後に、一つずつ別の位置として並べる（同時の代入にしない）
        # 元の書かれた順（代入の文ごと）に位置を割り当てる。同じ文の代入は同じ位置にして、同時の代入として扱う
        else_slots = {
            position: (end[0], end[1] + 1 + index)
            for index, position in enumerate(sorted({entry[0] for entry in else_assigns}))
        }
        else_entries = [
            (else_slots[entry[0]], entry[1], entry[2], entry[3]) for entry in else_assigns
        ]
        result = sorted(kept + added + else_entries, key=lambda item: item[0])
    return result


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
    names = [
        arg.value
        for arg in call.args
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
    ]
    if not names or len(names) != len(call.args):
        return False
    if call.func.attr == "with_suffix":
        return all(name.lower() != ".exe" for name in names)
    return not any(is_python_path_text([name]) for name in names)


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
        if isinstance(current, ast.Attribute) and current.attr in DIRECTORY_ATTRIBUTES:
            # ディレクトリを指す属性（python.parent）の中の名前は、実行ファイルの名前として数えない
            continue
        if isinstance(current, ast.Compare) or (
            isinstance(current, ast.Call)
            and _name(current.func).split(".")[-1] in NON_PATH_VALUE_CALLS
        ):
            # 比較や真偽値・数を返す呼び出しは、起動される値（パス）にならないので中を見ない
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
#   責務: [scan_source: 1つのソースを解析し、境界の違反（ARCH000〜ARCH005）を見つける]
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
#   責務: [assigned_names: 代入文（通常の代入・型注釈付きの代入）の左辺の名前を集める]
#   処理: [1: 通常の代入は、名前の左辺をすべて集める, 2: 型注釈付きの代入は、名前の左辺を1つ集める, 3: 名前でない左辺は無視する]
#   引数: [node: 代入文の構文ノード]
#   戻り値: [list[str]: 左辺の名前の一覧]
# }
def assigned_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
    return [name for target in targets for name in _target_names(target)]


# {
#   責務: [_target_names: 代入の左辺から、値を入れ替えられる名前だけを集める]
#   処理: [1: 名前ならその名前、2: 組・リストは中の要素ごとに、3: 展開（*）は中身を見る, 4: 添字や属性（x[0]・x.a）は、中の名前を入れ替えたことにしない]
#   引数: [target: 代入の左辺の式]
#   戻り値: [list[str]: 入れ替えられる名前の一覧]
#   補足: [cmd[1] = ... は cmd の値を入れ替えないので、危険を外さない]
# }
def _target_names(target: ast.AST) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        return [name for element in target.elts for name in _target_names(element)]
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return []


# {
#   責務: [assignment_entries: 代入文を、追跡の単位（名前・右辺・条件分岐の中か）の列にする]
#   処理: [1: 左辺と右辺が同じ長さの組（a, b = x, y）なら、組ごとに分ける, 2: それ以外は左辺の名前全体と右辺を1つにする]
#   引数: [node: 代入文, conditional: 条件分岐や入れ子の中の代入か]
#   戻り値: [list[tuple[tuple[int, int], list[str], ast.AST, bool]]: 終わりの位置・名前・右辺・条件分岐の中か]
# }
def assignment_entries(
    node: ast.Assign | ast.AnnAssign, conditional: bool
) -> list[tuple[tuple[int, int], list[str], ast.AST, bool]]:
    end = (node.end_lineno or node.lineno, node.end_col_offset or 0)
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        return _pair_entries(node.targets[0], node.value, end, conditional)
    return [(end, assigned_names(node), node.value, conditional)]


# {
#   責務: [_pair_entries: 代入の左辺と右辺を、組の入れ子に沿って対応させた追跡の単位にする]
#   処理: [1: 左辺と右辺が同じ長さの組なら、要素ごとに再帰的に対応させる, 2: 対応できない時は、左辺の名前全体と右辺を1つにする]
#   引数: [target: 左辺, value: 右辺, end: 代入文の終わりの位置, conditional: 条件分岐の中か]
#   戻り値: [list[tuple[tuple[int, int], list[str], ast.AST, bool]]: 追跡の単位]
# }
def _pair_entries(
    target: ast.AST, value: ast.AST, end: tuple[int, int], conditional: bool
) -> list[tuple[tuple[int, int], list[str], ast.AST, bool]]:
    if (
        isinstance(target, (ast.Tuple, ast.List))
        and isinstance(value, (ast.Tuple, ast.List))
        and len(target.elts) == len(value.elts)
    ):
        return [
            entry
            for element, element_value in zip(target.elts, value.elts)
            for entry in _pair_entries(element, element_value, end, conditional)
        ]
    names = _target_names(target)
    return [(end, names, value, conditional)] if names else []


# {
#   責務: [_launch_violations: 関数ごとに、起動の呼び出しへ venv や実行環境の Python のパスが渡る箇所を見つける]
#   処理: [1: モジュールと各関数の範囲を順に見る, 2: 起動を表す呼び出しごとに、引数に直接書かれた Python パスか、その時点で危険な名前を探す, 3: 見つけた箇所を ARCH005 にする]
#   引数: [path: 解析するファイルのパス, tree: 解析済みの構文木]
#   戻り値: [list[Violation]: ARCH005 の一覧]
#   補足: [範囲ごとに代入を行順に追うので、別の関数の同名の変数や、後から安全な値に入れ替えた変数は誤検出しない]
# }
def _launch_violations(path: str, tree: ast.AST) -> list[Violation]:
    found: list[Violation] = []
    scopes: list[ast.AST] = [tree]
    scopes.extend(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    )
    for scope in scopes:
        nodes = list(scope_statements(scope))
        # 範囲の直下の文だけが、必ず実行される代入（条件分岐の中は含めない）
        direct = {id(statement) for statement in getattr(scope, "body", [])}
        # 代入は文の終わりの位置で反映する（同じ行の「代入; 起動」も、起動より前なら効く）
        assigns = sorted(
            (entry for node in nodes for entry in binding_entries(node, id(node) not in direct)),
            key=lambda item: item[0],
        )
        loops = sorted(
            (node for node in nodes if isinstance(node, (ast.For, ast.AsyncFor, ast.While))),
            key=lambda node: (node.lineno, node.col_offset),
        )
        raw_assigns = assigns
        assigns = with_loop_exits(assigns, loops)
        for node in nodes:
            if not isinstance(node, ast.Call) or not is_launch_call(node):
                continue
            arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
            position = (node.lineno, node.col_offset)
            tainted = tainted_before(assigns, position)
            # 繰り返しの中の起動は、周回をまたぐ代入まで含めて求める（最も外側の繰り返しで）
            containing = [loop for loop in loops if any(sub is node for sub in ast.walk(loop))]
            if containing:
                # 最も外側の繰り返しの周回の状態から、内側の繰り返しに入る時点の状態を求め、その内側で起動を判定する
                outer = min(containing, key=lambda loop: (loop.lineno, loop.col_offset))
                inner = max(containing, key=lambda loop: (loop.lineno, loop.col_offset))
                if inner is outer:
                    tainted = _loop_state_for_call(outer, node, assigns, position)
                else:
                    # 外側の繰り返しの代入（内側の繰り返しの出口を含む）を、内側に入る位置まで反映する
                    outer_top, outer_assigns = loop_top(outer, assigns)
                    inner_start = apply_assignments(
                        outer_top,
                        outer_assigns,
                        (inner.lineno, inner.col_offset),
                    )
                    tainted = _loop_state_for_call(inner, node, assigns, position, inner_start)
            inline = any(inline_source(argument) for argument in arguments)
            if inline or any(references_any(argument, tainted) for argument in arguments):
                found.append(
                    Violation(
                        path,
                        node.lineno,
                        "ARCH005",
                        "venv/runtime Python path is passed to a call; another app must be launched through its API",
                    )
                )
    return found


def load_baseline(path: Path) -> dict[tuple[str, str], tuple[int, str]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    result: dict[tuple[str, str], tuple[int, str]] = {}
    for item in data.get("allow", []):
        result[(item["path"], item["rule"])] = (int(item["max_count"]), item["reason"])
    return result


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
