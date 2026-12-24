"""Processor Registry: Processorの登録、決定的な一覧、名前による実行入口を提供する。

登録簿は名前で一意に管理し、標準とユーザー定義のProcessorを区別せず扱う。
"""

from typing import Any

from comfyui_support_tools.shared.postprocess.processor_contract import (
    PostProcessor,
    ProcessorSpec,
)


# {
# 責務: [ DuplicateProcessorError: 同じ宣言名のProcessorが既に登録されている時の例外 ]
# 補足: [ ValueErrorを継承し、入力値の不正として扱えるようにする ]
# フィールド: [ なし ]
# }
class DuplicateProcessorError(ValueError):
    """同じ名前のProcessorが既に登録されている時に送出する例外。"""


# {
# 責務: [ UnknownProcessorError: 登録されていない宣言名を参照・実行した時の例外 ]
# 補足: [ KeyErrorを継承し、対応表の参照失敗として扱えるようにする ]
# フィールド: [ なし ]
# }
class UnknownProcessorError(KeyError):
    """登録されていない名前でProcessorを参照・実行した時に送出する例外。"""


# {
# 責務: [ ProcessorRegistry: Processorを名前で登録し、一覧と実行の入口を提供する ]
# フィールド: [ _processors: 名前からProcessorへの対応表（登録順に依存しない） ]
# 処理: [ 1: 登録時に契約と重複を検証する, 2: 名前で参照を返す, 3: 名前順の一覧を返す, 4: 名前と入力型を確認してから実行する ]
# 補足: [ 宣言名が同じProcessorは1つだけ登録でき、一覧は名前順で決定的になる ]
# }
class ProcessorRegistry:
    # {
    # 責務: [ __init__: 空の登録簿を作る ]
    # 処理: [ 1: 名前からProcessorへの空の対応表を作る ]
    # 副作用: [ なし ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __init__(self) -> None:
        self._processors: dict[str, PostProcessor] = {}

    # {
    # 責務: [ register: Processorを宣言名で登録する ]
    # 処理: [ 1: 契約を満たすか確認する, 2: 宣言名の重複を拒否する, 3: 対応表へ追加する ]
    # 引数: [ processor: 登録するProcessor ]
    # 戻り値: [ なし ]
    # 副作用: [ 登録簿へProcessorを追加する ]
    # エラー: [ TypeError: PostProcessorの契約を満たさない時 / DuplicateProcessorError: 同名のProcessorが既にある時 ]
    # }
    def register(self, processor: PostProcessor) -> None:
        if not isinstance(processor, PostProcessor):
            raise TypeError(f"PostProcessorの契約を満たしていません: {processor!r}")
        name = processor.spec.name
        if name in self._processors:
            raise DuplicateProcessorError(f"同じ名前のProcessorが登録済みです: {name}")
        self._processors[name] = processor

    # {
    # 責務: [ get: 宣言名に対応するProcessorを返す ]
    # 処理: [ 1: 対応表で名前を探す, 2: 見つからなければ例外にする ]
    # 引数: [ name: Processorの宣言名 ]
    # 戻り値: [ processor: 登録されたProcessor ]
    # エラー: [ UnknownProcessorError: 登録されていない名前の時 ]
    # }
    def get(self, name: str) -> PostProcessor:
        try:
            return self._processors[name]
        except KeyError:
            raise UnknownProcessorError(f"未登録のProcessorです: {name}") from None

    # {
    # 責務: [ names: 登録済みのProcessor名を決定的な順序で返す ]
    # 処理: [ 1: 対応表の名前を集める, 2: 名前順に並べる ]
    # 戻り値: [ names: 名前順のタプル ]
    # 引数: [ なし ]
    # }
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._processors))

    # {
    # 責務: [ specs: 登録済みProcessorの宣言を名前順で返す ]
    # 処理: [ 1: 名前順に並べたProcessorの宣言を集める ]
    # 戻り値: [ specs: 名前順のProcessorSpecのタプル ]
    # 引数: [ なし ]
    # }
    def specs(self) -> tuple[ProcessorSpec, ...]:
        return tuple(self._processors[name].spec for name in self.names())

    # {
    # 責務: [ execute: 宣言名のProcessorへ入力を渡して処理結果を返す ]
    # 処理: [ 1: 名前から登録済みProcessorを引く, 2: 入力型が宣言に含まれるか確認する, 3: processへ入力を渡して結果を返す ]
    # 引数: [ name: Processorの宣言名, input_type: 入力値の型名, payload: 入力値 ]
    # 戻り値: [ output: Processorの処理結果 ]
    # 副作用: [ Processorの process を1回呼ぶ（Processor側の副作用は各Processorに従う） ]
    # エラー: [ UnknownProcessorError: 未登録の名前の時 / ValueError: 宣言されていない入力型の時 ]
    # 補足: [ 入力型が不一致の場合はprocessを呼ばずに拒否する ]
    # }
    def execute(self, name: str, input_type: str, payload: Any) -> Any:
        processor = self.get(name)
        if input_type not in processor.spec.input_types:
            raise ValueError(
                f"Processor {name} は入力型 {input_type} を受け付けません: "
                f"{sorted(processor.spec.input_types)}"
            )
        return processor.process(payload)
