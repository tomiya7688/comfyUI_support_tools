"""標準Processorと外部Processorを同じ契約で登録・実行するための実行基盤。

PostProcessor は describe（manifest）・health・process・cancel の共通契約を持つ。
ProcessorRegistry へ登録すれば Core を変更せずに段階へ組み込め、
run_pipeline は標準と外部の処理器を同じ段階列として実行する。
処理器の失敗は ProcessResult の失敗として返し、Core へ例外を伝播させない。
"""

from __future__ import annotations

import os
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from comfyui_support_tools.shared.post_processor_manifest import ProcessorManifest


# {
#   責務: [PostProcessorRuntimeError: 登録・段階構成の誤りを呼び出し元へ伝える]
#   フィールド: []
#   処理: [ValueErrorを継承し、処理器の実行失敗（ProcessResult）と区別して扱えるようにする]
#   補足: [処理器の実行中の失敗はこの例外にしない]
# }
class PostProcessorRuntimeError(ValueError):
    pass


# {
#   責務: [ProcessRequest: 処理器へ渡す入力・出力のパスと設定を不変の値として表す]
#   フィールド: [
#     input_path: 入力ファイルのパス（明示的に渡す）,
#     output_path: 出力ファイルのパス（明示的に渡す）,
#     settings: 設定値の辞書
#   ]
#   処理: [生成時にパスが空でない文字列か確認する]
#   補足: [ユーザー環境のPythonやvenvは暗黙に使わず、パスと設定だけを渡す]
# }
@dataclass(frozen=True)
class ProcessRequest:
    input_path: str
    output_path: str
    settings: Mapping[str, object] = field(default_factory=dict)

    # {
    #   責務: [__post_init__: 入出力パスが空でない文字列か確認する]
    #   処理: [1: 入力パスを確認する, 2: 出力パスを確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [PostProcessorRuntimeError: パスが文字列でない、または空の場合]
    # }
    def __post_init__(self) -> None:
        for name in ("input_path", "output_path"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise PostProcessorRuntimeError(f"{name} は空でない文字列で指定してください")


# {
#   責務: [ProcessResult: 処理器1回分の結果（成否・出力・警告・エラー）を不変の値として表す]
#   フィールド: [
#     ok: 成功したか,
#     processor: 処理器名,
#     output_path: 出力ファイルのパス（失敗時は空）,
#     warnings: 警告メッセージの列,
#     error: 失敗理由（成功時は空）
#   ]
#   処理: [値を保持するだけで、判定や実行は行わない]
#   補足: [失敗も例外ではなくこの値で返す]
# }
@dataclass(frozen=True)
class ProcessResult:
    ok: bool
    processor: str
    output_path: str = ""
    warnings: tuple[str, ...] = ()
    error: str = ""


# {
#   責務: [ProcessorHealth: 処理器の稼働状態を表す]
#   フィールド: [ok: 利用可能か, detail: 状態の説明]
#   処理: [値を保持するだけで、確認は各処理器の health が行う]
#   補足: [なし]
# }
@dataclass(frozen=True)
class ProcessorHealth:
    ok: bool
    detail: str = ""


# {
#   責務: [PostProcessor: 標準・外部の全Processorが従う共通契約（describe・health・process・cancel）を定める]
#   フィールド: [
#     _manifest: 処理器の宣言,
#     _cancel_requested: 処理中のキャンセル要求を表すイベント
#   ]
#   処理: [process で設定を検証してから _execute を呼び、例外を失敗結果に変える]
#   補足: [サブクラスは _execute と必要に応じて health・_on_cancel を実装する]
# }
class PostProcessor(ABC):
    # {
    #   責務: [__init__: 処理器の宣言とキャンセル用のイベントを保持する]
    #   処理: [1: manifest を保持する, 2: キャンセル用のイベントを作る]
    #   引数: [manifest: 処理器の宣言]
    #   戻り値: []
    # }
    def __init__(self, manifest: ProcessorManifest) -> None:
        self._manifest = manifest
        self._cancel_requested = threading.Event()

    # {
    #   責務: [manifest: 処理器の宣言を読み取り専用で返す]
    #   処理: [保持している manifest を返す]
    #   引数: []
    #   戻り値: [manifest: 処理器の宣言]
    # }
    @property
    def manifest(self) -> ProcessorManifest:
        return self._manifest

    # {
    #   責務: [process: 設定を検証して処理を実行し、結果を返す（例外は投げない）]
    #   処理: [1: キャンセル状態を初期化する, 2: 設定を検証し既定値を補う, 3: _execute を呼ぶ, 4: 例外は失敗結果に変える]
    #   引数: [request: 入出力パスと設定]
    #   戻り値: [result: 処理結果（成功または失敗）]
    # }
    def process(self, request: ProcessRequest) -> ProcessResult:
        self._cancel_requested.clear()
        try:
            settings = self._manifest.resolve_settings(request.settings)
        except Exception as exc:
            return self._failure(f"設定が不正です: {exc}")
        try:
            return self._execute(request, settings)
        except Exception as exc:
            return self._failure(f"処理中に例外が発生しました: {type(exc).__name__}: {exc}")

    # {
    #   責務: [cancel: 実行中の処理にキャンセルを要求する]
    #   処理: [1: キャンセル要求のフラグを立てる, 2: サブクラスの _on_cancel を呼ぶ]
    #   引数: []
    #   戻り値: []
    #   補足: [開始前の cancel は次の process 開始時に消える。処理中の cancel だけを有効とする]
    # }
    def cancel(self) -> None:
        self._cancel_requested.set()
        self._on_cancel()

    # {
    #   責務: [health: 処理器が利用可能かを確認する]
    #   処理: [既定では利用可能として返す]
    #   引数: []
    #   戻り値: [health: 稼働状態]
    # }
    def health(self) -> ProcessorHealth:
        return ProcessorHealth(ok=True)

    # {
    #   責務: [_execute: 検証済みの設定で処理本体を実行する（サブクラスが実装する）]
    #   処理: [サブクラスで入力を処理し、出力ファイルを作って結果を返す]
    #   引数: [request: 入出力パスと設定, settings: 検証と既定値補完が済んだ設定]
    #   戻り値: [result: 処理結果]
    # }
    @abstractmethod
    def _execute(self, request: ProcessRequest, settings: Mapping[str, object]) -> ProcessResult:
        raise NotImplementedError

    # {
    #   責務: [_on_cancel: 実行中の処理を中断する（既定では何もしない）]
    #   処理: [サブクラスが必要に応じて外部プロセスや通信を止める]
    #   引数: []
    #   戻り値: []
    # }
    def _on_cancel(self) -> None:
        return None

    # {
    #   責務: [_failure: 失敗結果を作る]
    #   処理: [処理器名と理由を持つ失敗の ProcessResult を返す]
    #   引数: [error: 失敗理由]
    #   戻り値: [result: 失敗結果]
    # }
    def _failure(self, error: str) -> ProcessResult:
        return ProcessResult(ok=False, processor=self._manifest.name, error=error)


# {
#   責務: [CallablePostProcessor: Python関数で実装された標準Processorを共通契約に載せる]
#   フィールド: [_func: 入力・出力パスと設定を受けて出力を書く関数]
#   処理: [関数を呼び、出力ファイルの存在を確認して結果にする]
#   補足: [関数は出力ファイルを書く責任を持つ。戻り値は使わない]
# }
class CallablePostProcessor(PostProcessor):
    # {
    #   責務: [__init__: 処理関数と宣言を保持する]
    #   処理: [1: 親クラスへ manifest を渡す, 2: 処理関数を保持する]
    #   引数: [manifest: 処理器の宣言, func: (input_path, output_path, settings) を受ける関数]
    #   戻り値: []
    # }
    def __init__(
        self,
        manifest: ProcessorManifest,
        func: Callable[[str, str, Mapping[str, object]], None],
    ) -> None:
        super().__init__(manifest)
        self._func = func

    # {
    #   責務: [_execute: 処理関数を呼び出して結果を作る]
    #   処理: [1: 関数を呼ぶ, 2: 出力ファイルがあれば成功、なければ失敗にする]
    #   引数: [request: 入出力パスと設定, settings: 検証済みの設定]
    #   戻り値: [result: 処理結果]
    # }
    def _execute(self, request: ProcessRequest, settings: Mapping[str, object]) -> ProcessResult:
        self._func(request.input_path, request.output_path, settings)
        return _result_for_output(self._manifest.name, request.output_path)


# {
#   責務: [_result_for_output: 出力ファイルの存在を確かめて成功か失敗の結果を作る]
#   処理: [1: 出力パスがファイルとして存在するか確認する, 2: 存在すれば成功、無ければ失敗の結果を返す]
#   引数: [processor: 処理器名, output_path: 出力パス]
#   戻り値: [result: 処理結果]
# }
def _result_for_output(processor: str, output_path: str) -> ProcessResult:
    if os.path.isfile(output_path):
        return ProcessResult(ok=True, processor=processor, output_path=output_path)
    return ProcessResult(
        ok=False, processor=processor, error=f"出力ファイルが作られていません: {output_path}"
    )


# {
#   責務: [ProcessorRegistry: 標準・外部の処理器を名前で登録・解除・参照する]
#   フィールド: [_items: 処理器名から処理器への対応]
#   処理: [登録時に型と名前の重複を確認し、解除で取り除く]
#   補足: [登録に Core の変更は要らない。呼び出し側が処理器を渡すだけでよい]
# }
class ProcessorRegistry:
    # {
    #   責務: [__init__: 空の登録簿を作る]
    #   処理: [処理器名の辞書を空で作る]
    #   引数: []
    #   戻り値: []
    # }
    def __init__(self) -> None:
        self._items: dict[str, PostProcessor] = {}

    # {
    #   責務: [register: 処理器を名前で登録する]
    #   処理: [1: PostProcessor か確認する, 2: 同名の登録がないか確認する, 3: 登録する]
    #   引数: [processor: 登録する処理器]
    #   戻り値: []
    #   エラー: [PostProcessorRuntimeError: 型違い、または同名の処理器が登録済みの場合]
    # }
    def register(self, processor: PostProcessor) -> None:
        if not isinstance(processor, PostProcessor):
            raise PostProcessorRuntimeError("PostProcessor の実装だけを登録できます")
        name = processor.manifest.name
        if name in self._items:
            raise PostProcessorRuntimeError(f"同名の処理器が登録済みです: {name!r}")
        self._items[name] = processor

    # {
    #   責務: [unregister: 登録済みの処理器を名前で解除する]
    #   処理: [1: 登録があるか確認する, 2: 登録から取り除く]
    #   引数: [name: 処理器名]
    #   戻り値: []
    #   エラー: [PostProcessorRuntimeError: 未登録の名前の場合]
    # }
    def unregister(self, name: str) -> None:
        if name not in self._items:
            raise PostProcessorRuntimeError(f"未登録の処理器です: {name!r}")
        del self._items[name]

    # {
    #   責務: [get: 登録済みの処理器を名前で取得する]
    #   処理: [1: 登録があるか確認する, 2: 処理器を返す]
    #   引数: [name: 処理器名]
    #   戻り値: [processor: 登録済みの処理器]
    #   エラー: [PostProcessorRuntimeError: 未登録の名前の場合]
    # }
    def get(self, name: str) -> PostProcessor:
        if name not in self._items:
            raise PostProcessorRuntimeError(f"未登録の処理器です: {name!r}")
        return self._items[name]

    # {
    #   責務: [describe: 登録済み処理器の宣言を能力発見用の一覧にする]
    #   処理: [登録順に各処理器の宣言を辞書にして返す]
    #   引数: []
    #   戻り値: [descriptions: 宣言の辞書の列]
    # }
    def describe(self) -> list[dict[str, object]]:
        return [processor.manifest.to_description() for processor in self._items.values()]


# {
#   責務: [PipelineStep: 段階1件（処理器名と設定）を不変の値として表す]
#   フィールド: [processor: 登録済みの処理器名, settings: その段階の設定値]
#   処理: [値を保持するだけで、登録の確認は run_pipeline が行う]
#   補足: [なし]
# }
@dataclass(frozen=True)
class PipelineStep:
    processor: str
    settings: Mapping[str, object] = field(default_factory=dict)


# {
#   責務: [PipelineRun: 段階列の実行結果（成否・段階ごとの結果・最終出力）を表す]
#   フィールド: [
#     ok: 全段階が成功したか,
#     steps: 実行した段階ごとの結果,
#     final_output_path: 最終出力のパス（失敗時は空）
#   ]
#   処理: [値を保持するだけで、実行は run_pipeline が行う]
#   補足: [なし]
# }
@dataclass(frozen=True)
class PipelineRun:
    ok: bool
    steps: tuple[ProcessResult, ...]
    final_output_path: str = ""


# {
#   責務: [validate_chain: 段階の入出力型が前後で繋がるか確認する]
#   処理: [1: 隣り合う処理器の出力型と次の入力型を比べる, 2: 不一致があれば拒否する]
#   引数: [processors: 実行順の処理器の列]
#   戻り値: []
#   エラー: [PostProcessorRuntimeError: 出力型と入力型が一致しない段階がある場合]
# }
def validate_chain(processors: Sequence[PostProcessor]) -> None:
    for previous, following in zip(processors, processors[1:], strict=False):
        out_type = previous.manifest.spec.output_type
        in_type = following.manifest.spec.input_type
        if out_type != in_type:
            raise PostProcessorRuntimeError(
                f"型が繋がりません: {previous.manifest.name!r}({out_type}) -> "
                f"{following.manifest.name!r}({in_type})"
            )


# {
#   責務: [run_safely: 処理器を1回実行し、例外や不正な戻り値を失敗結果に変える]
#   処理: [1: process を呼ぶ, 2: 例外は失敗結果にする, 3: 戻り値が ProcessResult か確認する, 4: 成功なのに出力が無ければ失敗にする]
#   引数: [processor: 実行する処理器, request: 入出力パスと設定]
#   戻り値: [result: 処理結果（Core へ例外を伝えない）]
# }
def run_safely(processor: PostProcessor, request: ProcessRequest) -> ProcessResult:
    name = processor.manifest.name
    try:
        result = processor.process(request)
    except Exception as exc:
        return ProcessResult(
            ok=False, processor=name, error=f"処理器が例外を送出しました: {type(exc).__name__}"
        )
    if not isinstance(result, ProcessResult):
        return ProcessResult(ok=False, processor=name, error="処理器の戻り値が不正です")
    if result.ok and not os.path.isfile(request.output_path):
        return ProcessResult(
            ok=False, processor=name, error=f"出力ファイルが作られていません: {request.output_path}"
        )
    return result


# {
#   責務: [run_pipeline: 登録済みの標準・外部処理器を段階順に実行する]
#   処理: [
#     1: 段階の処理器名を登録簿から解決する,
#     2: 入出力型の繋がりを確認する,
#     3: 段階ごとに出力を作業ディレクトリへ書き、次段の入力にする,
#     4: 失敗した段階で止めて結果を返す
#   ]
#   引数: [
#     registry: 処理器の登録簿,
#     steps: 実行順の段階列,
#     input_path: 最初の入力ファイルのパス,
#     work_dir: 段階の出力を置く既存のディレクトリ
#   ]
#   戻り値: [run: 段階列の実行結果]
#   エラー: [PostProcessorRuntimeError: 段階が空、未登録の処理器、型の繋がらない段階、存在しない作業ディレクトリ]
# }
def run_pipeline(
    registry: ProcessorRegistry,
    steps: Sequence[PipelineStep],
    input_path: str,
    work_dir: str,
) -> PipelineRun:
    if not steps:
        raise PostProcessorRuntimeError("段階が1つもありません")
    if not os.path.isdir(work_dir):
        raise PostProcessorRuntimeError(f"作業ディレクトリがありません: {work_dir}")
    processors = [registry.get(step.processor) for step in steps]
    validate_chain(processors)
    results: list[ProcessResult] = []
    current = input_path
    for index, (step, processor) in enumerate(zip(steps, processors, strict=True)):
        suffix = os.path.splitext(current)[1]
        output = os.path.join(work_dir, f"{index:02d}_{step.processor}{suffix}")
        request = ProcessRequest(input_path=current, output_path=output, settings=step.settings)
        result = run_safely(processor, request)
        results.append(result)
        if not result.ok:
            return PipelineRun(ok=False, steps=tuple(results))
        current = output
    return PipelineRun(ok=True, steps=tuple(results), final_output_path=current)
