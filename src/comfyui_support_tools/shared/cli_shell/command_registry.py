"""CLI shell のコマンド定義・登録・引数検証を行う純粋なモジュール。

外部プロセス・GUI・バックエンドには依存しない。実処理は後続の Application adapter が担う。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .result_envelope import ERROR_INVALID_ARGUMENT, ERROR_UNKNOWN_COMMAND, CliError

# 引数の型として許可する種別
ARGUMENT_KINDS = frozenset({"str", "int", "bool"})


# {
# 責務: [ ArgumentSpec: コマンドの1引数の定義（名前・型・必須・既定値・選択肢）を表す ]
# フィールド: [ name: 引数名, kind: 型（str/int/bool）, required: 必須かどうか, default: 省略時の既定値, choices: 許可する値の列（空なら制限なし）, help: 説明 ]
# 処理: [ 1: 型名が許可された種別か検証する, 2: 必須と既定値の組み合わせを検証する ]
# 引数: [ name: 引数名, kind: 型, required: 必須か, default: 既定値, choices: 許可値, help: 説明 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 未知の型、または必須かつ既定値ありの時 ]
# }
@dataclass(frozen=True)
class ArgumentSpec:
    name: str
    kind: str = "str"
    required: bool = False
    default: Any = None
    choices: tuple[Any, ...] = ()
    help: str = ""

    # {
    # 責務: [ __post_init__: 型名と必須・既定値の組み合わせを検証する ]
    # 処理: [ 1: 型名が許可された種別か確認する, 2: 必須かつ既定値ありを拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # エラー: [ ValueError: 未知の型、または必須かつ既定値ありの時 ]
    # }
    def __post_init__(self) -> None:
        if self.kind not in ARGUMENT_KINDS:
            raise ValueError(f"unknown argument kind: {self.kind!r}")
        if self.required and self.default is not None:
            raise ValueError(f"required argument {self.name!r} must not have a default")


# {
# 責務: [ CommandSpec: 1つのコマンドの定義（名前・グループ・説明・引数）を表す ]
# フィールド: [ name: ドット区切りのコマンド名（例 workflow.list）, group: 先頭のグループ名, summary: 1行の説明, arguments: 引数定義の列, mutating: 状態を変えるかどうか ]
# 処理: [ 1: 名前からグループを求める, 2: 引数名の重複を検証する ]
# 引数: [ name: コマンド名, summary: 説明, arguments: 引数定義の列, mutating: 状態を変えるか ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 名前が空、または引数名が重複する時 ]
# }
@dataclass(frozen=True)
class CommandSpec:
    name: str
    summary: str = ""
    arguments: tuple[ArgumentSpec, ...] = ()
    mutating: bool = False
    group: str = field(init=False, default="")

    # {
    # 責務: [ __post_init__: 名前を検証し、先頭のグループ名を設定する ]
    # 処理: [ 1: 空のセグメントを含む名前を拒否する, 2: 引数名の重複を拒否する, 3: 先頭セグメントをgroupへ設定する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # エラー: [ ValueError: 名前が不正、または引数名が重複する時 ]
    # }
    def __post_init__(self) -> None:
        if not self.name or any(not part for part in self.name.split(".")):
            raise ValueError(f"invalid command name: {self.name!r}")
        names = [argument.name for argument in self.arguments]
        if len(names) != len(set(names)):
            raise ValueError(f"duplicated argument names in {self.name!r}")
        # 先頭のグループ名（"system.status" なら "system"）
        object.__setattr__(self, "group", self.name.split(".", 1)[0])


# {
# 責務: [ CommandRegistry: 登録されたコマンドを名前で引けるように保持する ]
# フィールド: [ _commands: コマンド名から CommandSpec への対応 ]
# 処理: [ 1: 同名の重複登録を拒否する, 2: 名前でコマンドを引く, 3: 名前順に一覧を返す ]
# 引数: [ なし ]
# 戻り値: [ なし ]
# 補足: [ 登録の追加はコマンド群の追加だけで完結させ、中央の処理分岐を書き換えない ]
# }
class CommandRegistry:
    # {
    # 責務: [ __init__: 空のコマンド表を用意する ]
    # 処理: [ 1: 空の辞書を作る ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # 副作用: [ なし ]
    # }
    def __init__(self) -> None:
        # コマンド名から定義への対応（登録順に依存しない）
        self._commands: dict[str, CommandSpec] = {}

    # {
    # 責務: [ register: コマンド定義を登録する ]
    # 処理: [ 1: 同名のコマンドが既にあれば拒否する, 2: 定義を保持する ]
    # 引数: [ spec: 登録するコマンド定義 ]
    # 戻り値: [ なし ]
    # 副作用: [ _commands に定義を追加する ]
    # エラー: [ ValueError: 同名のコマンドが既に登録されている時 ]
    # }
    def register(self, spec: CommandSpec) -> None:
        if spec.name in self._commands:
            raise ValueError(f"duplicated command: {spec.name!r}")
        self._commands[spec.name] = spec

    # {
    # 責務: [ get: 名前からコマンド定義を取得する ]
    # 処理: [ 1: 名前で定義を探す, 2: 無ければUNKNOWN_COMMANDのエラーにする ]
    # 引数: [ name: コマンド名 ]
    # 戻り値: [ spec: 見つかったコマンド定義 ]
    # エラー: [ CliError: 未知のコマンドの時（code=UNKNOWN_COMMAND） ]
    # }
    def get(self, name: str) -> CommandSpec:
        spec = self._commands.get(name)
        if spec is None:
            raise CliError(ERROR_UNKNOWN_COMMAND, f"unknown command: {name}")
        return spec

    # {
    # 責務: [ names: 登録済みのコマンド名を名前順に返す ]
    # 処理: [ 1: 登録名を集める, 2: 昇順に並べる ]
    # 引数: [ なし ]
    # 戻り値: [ names: コマンド名の一覧 ]
    # }
    def names(self) -> list[str]:
        return sorted(self._commands)

    # {
    # 責務: [ specs: 登録済みのコマンド定義を名前順に返す ]
    # 処理: [ 1: 名前順に並べたコマンド定義を集める ]
    # 引数: [ なし ]
    # 戻り値: [ specs: コマンド定義の列 ]
    # }
    def specs(self) -> list[CommandSpec]:
        return [self._commands[name] for name in self.names()]


# {
# 責務: [ _coerce_value: 引数の値を定義された型へ変換する ]
# 処理: [ 1: strは文字列のみ許可する, 2: intは整数または10進の文字列を整数にする, 3: boolはbool値のみ許可する ]
# 引数: [ argument: 引数定義, value: 入力値 ]
# 戻り値: [ converted: 型変換後の値 ]
# エラー: [ CliError: 型が合わない時（code=INVALID_ARGUMENT） ]
# }
def _coerce_value(argument: ArgumentSpec, value: Any) -> Any:
    if argument.kind == "str":
        if isinstance(value, str):
            return value
    elif argument.kind == "int":
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lstrip("-").isdigit():
            return int(value)
    elif argument.kind == "bool":
        if isinstance(value, bool):
            return value
    raise CliError(
        ERROR_INVALID_ARGUMENT,
        f"argument {argument.name!r} must be {argument.kind}: {value!r}",
    )


# {
# 責務: [ validate_arguments: 入力された引数を定義に照らして検証し、既定値を補った辞書にする ]
# 処理: [ 1: 定義に無い引数を拒否する, 2: 必須の引数が無ければ拒否する, 3: 値を型へ変換し選択肢を確認する, 4: 省略された引数に既定値を入れる ]
# 引数: [ spec: コマンド定義, raw: 入力された引数名と値の対応 ]
# 戻り値: [ values: 検証と変換後の引数辞書（定義の順） ]
# エラー: [ CliError: 未知の引数、必須不足、型不一致、選択肢外の時（code=INVALID_ARGUMENT） ]
# 副作用: [ なし（入力の辞書を変更しない） ]
# }
def validate_arguments(spec: CommandSpec, raw: Mapping[str, Any]) -> dict[str, Any]:
    known = {argument.name: argument for argument in spec.arguments}
    for key in raw:
        if key not in known:
            raise CliError(ERROR_INVALID_ARGUMENT, f"unknown argument for {spec.name}: {key}")
    values: dict[str, Any] = {}
    for argument in spec.arguments:
        if argument.name not in raw or raw[argument.name] is None:
            if argument.required:
                raise CliError(
                    ERROR_INVALID_ARGUMENT, f"missing required argument: {argument.name}"
                )
            values[argument.name] = argument.default
            continue
        value = _coerce_value(argument, raw[argument.name])
        if argument.choices and value not in argument.choices:
            raise CliError(
                ERROR_INVALID_ARGUMENT,
                f"argument {argument.name!r} must be one of {list(argument.choices)}",
            )
        values[argument.name] = value
    return values


# {
# 責務: [ describe_commands: 登録済みコマンドを機械可読な一覧（capabilities用）にする ]
# 処理: [ 1: 名前順に各コマンド定義を走査する, 2: 名前・グループ・説明・変更有無・引数定義をdictにする ]
# 引数: [ registry: 登録済みのコマンド群 ]
# 戻り値: [ descriptions: コマンドごとの説明dictの列 ]
# }
def describe_commands(registry: CommandRegistry) -> list[dict[str, Any]]:
    descriptions: list[dict[str, Any]] = []
    for spec in registry.specs():
        descriptions.append(
            {
                "name": spec.name,
                "group": spec.group,
                "summary": spec.summary,
                "mutating": spec.mutating,
                "arguments": [
                    {
                        "name": argument.name,
                        "kind": argument.kind,
                        "required": argument.required,
                        "default": argument.default,
                        "choices": list(argument.choices),
                        "help": argument.help,
                    }
                    for argument in spec.arguments
                ],
            }
        )
    return descriptions


# {
# 責務: [ register_all: 複数のコマンド定義をまとめて登録する ]
# 処理: [ 1: 与えられた定義を順に登録する ]
# 引数: [ registry: 登録先, specs: 登録するコマンド定義の列 ]
# 戻り値: [ なし ]
# 副作用: [ registry に定義を追加する ]
# エラー: [ ValueError: 重複したコマンド名がある時 ]
# }
def register_all(registry: CommandRegistry, specs: Iterable[CommandSpec]) -> None:
    for spec in specs:
        registry.register(spec)
