"""Post Process Processor契約・Registryの単体テスト（第1段階の純粋ロジック）。"""

import unittest

from comfyui_support_tools.shared.postprocess.processor_contract import (
    PostProcessor,
    ProcessorSpec,
)
from comfyui_support_tools.shared.postprocess.processor_registry import (
    DuplicateProcessorError,
    ProcessorRegistry,
    UnknownProcessorError,
)


# {
# 責務: [ _FakeProcessor: テスト用のProcessorとして宣言と呼出し回数を持つ ]
# フィールド: [ _spec: 宣言, calls: process が呼ばれた回数, _result: 返す処理結果 ]
# 処理: [ 1: 宣言を公開する, 2: 呼出しを数えて固定の結果を返す ]
# }
class _FakeProcessor:
    # {
    # 責務: [ __init__: テスト用Processorの宣言と返り値を設定する ]
    # 処理: [ 1: 宣言を保持する, 2: 呼出し回数を0にする, 3: 返す結果を保持する ]
    # 引数: [ spec: 宣言, result: process が返す値 ]
    # 副作用: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, spec: ProcessorSpec, result: object = "ok") -> None:
        self._spec = spec
        self.calls = 0
        self._result = result

    # {
    # 責務: [ spec: テスト用Processorの宣言を返す ]
    # 処理: [ 1: 保持している宣言を返す ]
    # 戻り値: [ spec: 宣言 ]
    # 引数: [ なし ]
    # }
    @property
    def spec(self) -> ProcessorSpec:
        return self._spec

    # {
    # 責務: [ process: 呼出しを数えて固定の結果を返す ]
    # 処理: [ 1: 呼出し回数を1増やす, 2: 固定の結果を返す ]
    # 引数: [ payload: 入力値（使わない） ]
    # 戻り値: [ result: 固定の処理結果 ]
    # 副作用: [ 呼出し回数を変更する ]
    # }
    def process(self, payload: object) -> object:
        self.calls += 1
        return self._result


# {
# 責務: [ _spec: テスト用の宣言を作る ]
# 処理: [ 1: 名前と入力型・出力型を指定して宣言を返す ]
# 引数: [ name: 宣言名, inputs: 入力型, outputs: 出力型 ]
# 戻り値: [ spec: ProcessorSpec ]
# }
def _spec(
    name: str, inputs: tuple[str, ...] = ("image",), outputs: tuple[str, ...] = ("image",)
) -> ProcessorSpec:
    return ProcessorSpec(name=name, version="1", input_types=inputs, output_types=outputs)


# {
# 責務: [ ProcessorSpecTest: 宣言の必須項目検証と正規化を確認する ]
# 処理: [ 1: 空の名前・版・型を拒否する, 2: 型の列を集合へ正規化する ]
# フィールド: [ なし ]
# }
class ProcessorSpecTest(unittest.TestCase):
    # {
    # 責務: [ test_rejects_empty_name_or_version: 名前と版の空を拒否することを確認する ]
    # 処理: [ 1: 空白だけの名前を拒否する, 2: 空の版を拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_name_or_version(self) -> None:
        with self.assertRaises(ValueError):
            ProcessorSpec(name="  ", version="1", input_types={"image"}, output_types={"image"})
        with self.assertRaises(ValueError):
            ProcessorSpec(name="p", version="", input_types={"image"}, output_types={"image"})

    # {
    # 責務: [ test_rejects_empty_or_invalid_types: 型の空・非文字列を拒否することを確認する ]
    # 処理: [ 1: 入力型が空の時に拒否する, 2: 出力型に非文字列が混じる時に拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_or_invalid_types(self) -> None:
        with self.assertRaises(ValueError):
            ProcessorSpec(name="p", version="1", input_types=set(), output_types={"score"})
        with self.assertRaises(ValueError):
            ProcessorSpec(name="p", version="1", input_types={"image"}, output_types={1})

    # {
    # 責務: [ test_normalizes_types_to_frozenset: 型の列が集合へ正規化されることを確認する ]
    # 処理: [ 1: 重複を含む列を渡す, 2: frozensetとして重複なしで保持されることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_normalizes_types_to_frozenset(self) -> None:
        spec = ProcessorSpec(
            name="p", version="1", input_types=["image", "image"], output_types=["score"]
        )
        self.assertEqual(spec.input_types, frozenset({"image"}))
        self.assertIsInstance(spec.output_types, frozenset)


# {
# 責務: [ ProcessorRegistryTest: 登録簿の登録・重複拒否・一覧・実行入口を確認する ]
# 処理: [ 1: 標準とユーザー定義を同じ契約で登録する, 2: 重複・未登録・入力型不一致を拒否する ]
# フィールド: [ なし ]
# }
class ProcessorRegistryTest(unittest.TestCase):
    # {
    # 責務: [ test_names_and_specs_are_deterministic: 登録順によらず名前順の一覧になることを確認する ]
    # 処理: [ 1: 逆順で登録する, 2: 名前と宣言が名前順で返ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_names_and_specs_are_deterministic(self) -> None:
        registry = ProcessorRegistry()
        registry.register(_FakeProcessor(_spec("resize")))
        registry.register(_FakeProcessor(_spec("face_count", outputs=("score",))))
        registry.register(_FakeProcessor(_spec("crop")))
        self.assertEqual(registry.names(), ("crop", "face_count", "resize"))
        self.assertEqual([s.name for s in registry.specs()], ["crop", "face_count", "resize"])

    # {
    # 責務: [ test_rejects_duplicate_name: 同じ宣言名の二重登録を拒否し、既存を残すことを確認する ]
    # 処理: [ 1: 同名のProcessorを登録する, 2: DuplicateProcessorErrorになることを確認する, 3: 元のProcessorが残ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_duplicate_name(self) -> None:
        registry = ProcessorRegistry()
        original = _FakeProcessor(_spec("resize"), result="first")
        registry.register(original)
        with self.assertRaises(DuplicateProcessorError):
            registry.register(_FakeProcessor(_spec("resize"), result="second"))
        self.assertIs(registry.get("resize"), original)

    # {
    # 責務: [ test_rejects_object_without_contract: 契約を満たさないオブジェクトの登録を拒否することを確認する ]
    # 処理: [ 1: specとprocessを持たないオブジェクトを登録する, 2: TypeErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_object_without_contract(self) -> None:
        registry = ProcessorRegistry()
        with self.assertRaises(TypeError):
            registry.register(object())  # type: ignore[arg-type]
        self.assertEqual(registry.names(), ())

    # {
    # 責務: [ test_unknown_name_raises: 未登録名の参照と実行が例外になることを確認する ]
    # 処理: [ 1: 空の登録簿でgetする, 2: 同じ名前でexecuteする, 3: どちらもUnknownProcessorErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_name_raises(self) -> None:
        registry = ProcessorRegistry()
        with self.assertRaises(UnknownProcessorError):
            registry.get("missing")
        with self.assertRaises(UnknownProcessorError):
            registry.execute("missing", "image", b"")

    # {
    # 責務: [ test_execute_calls_processor_for_declared_input: 宣言済みの入力型で処理結果が返ることを確認する ]
    # 処理: [ 1: 判定系（スコアのみ返す）と変換系（画像を返す）を登録する, 2: 宣言済みの入力型で順に実行する, 3: 結果と呼出し回数を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_execute_calls_processor_for_declared_input(self) -> None:
        registry = ProcessorRegistry()
        scorer = _FakeProcessor(_spec("quality", outputs=("score",)), result={"score": 0.9})
        converter = _FakeProcessor(_spec("resize", outputs=("image",)), result="image-out")
        registry.register(scorer)
        registry.register(converter)
        self.assertEqual(registry.execute("quality", "image", "in"), {"score": 0.9})
        self.assertEqual(registry.execute("resize", "image", "in"), "image-out")
        self.assertEqual((scorer.calls, converter.calls), (1, 1))

    # {
    # 責務: [ test_execute_rejects_undeclared_input_type: 宣言外の入力型をprocessを呼ばずに拒否することを確認する ]
    # 処理: [ 1: imageのみ受けるProcessorを登録する, 2: textで実行する, 3: ValueErrorかつ呼出し0回を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_execute_rejects_undeclared_input_type(self) -> None:
        registry = ProcessorRegistry()
        processor = _FakeProcessor(_spec("resize"))
        registry.register(processor)
        with self.assertRaises(ValueError):
            registry.execute("resize", "text", "x")
        self.assertEqual(processor.calls, 0)


# {
# 責務: [ ProcessorContractTest: Protocolが宣言と処理の両方を要求することを確認する ]
# 処理: [ 1: 契約を満たすFakeProcessorを判定する, 2: specのみのオブジェクトを判定する ]
# フィールド: [ なし ]
# }
class ProcessorContractTest(unittest.TestCase):
    # {
    # 責務: [ test_runtime_check_requires_spec_and_process: 契約の判定が宣言と処理の両方を見ることを確認する ]
    # 処理: [ 1: 契約を満たすオブジェクトがPostProcessorと判定されることを確認する, 2: processのないオブジェクトが判定されないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_runtime_check_requires_spec_and_process(self) -> None:
        self.assertIsInstance(_FakeProcessor(_spec("p")), PostProcessor)

        # {
        # 責務: [ _SpecOnly: 宣言だけを持ち処理を持たないテスト用オブジェクト ]
        # フィールド: [ なし ]
        # }
        class _SpecOnly:
            # {
            # 責務: [ spec: テスト用に宣言だけを返す ]
            # 処理: [ 1: 固定の宣言を返す ]
            # 戻り値: [ spec: 宣言 ]
            # 引数: [ なし ]
            # }
            @property
            def spec(self) -> ProcessorSpec:
                return _spec("only-spec")

        self.assertNotIsInstance(_SpecOnly(), PostProcessor)


if __name__ == "__main__":
    unittest.main()
