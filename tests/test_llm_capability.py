"""Tests for the pure LLM Capability declaration, registry, and matching logic."""

import unittest

from comfyui_support_tools.shared.llm_capability.backend_registry import (
    BackendDeclaration,
    BackendType,
    LLMBackendRegistry,
)
from comfyui_support_tools.shared.llm_capability.capability_contract import (
    CapabilityDeclaration,
    CapabilityKind,
    CapabilityRequirement,
)
from comfyui_support_tools.shared.llm_capability.capability_matcher import (
    CapabilityRejectedError,
    match_backend,
    match_backends,
    resolve_backend,
)


# {
#   責務: [LLMCapabilityTests: Capability宣言・backend登録・適合判定の純粋ロジックを検証する]
#   フィールド: []
#   処理: [宣言の正規化と拒否、登録順序、適合判定の理由付き拒否、Built-in/External同一APIでの選択を確認する]
# }
class LLMCapabilityTests(unittest.TestCase):
    # {
    #   責務: [_chat: 文字列入出力と文脈長を持つchat宣言を作る]
    #   処理: [1: 入力text・出力textと指定の文脈長を持つCapabilityDeclarationを返す]
    #   引数: [context_length: 宣言する文脈長]
    #   戻り値: [CapabilityDeclaration: chat宣言]
    # }
    def _chat(self, context_length: int = 4096) -> CapabilityDeclaration:
        return CapabilityDeclaration(
            kind=CapabilityKind.CHAT,
            inputs={"text"},
            outputs={"text"},
            constraints={"context_length": context_length},
        )

    # {
    #   責務: [_backend: 指定idと配置種別のbackend宣言を作る]
    #   処理: [1: 与えられたCapabilityを持つBackendDeclarationを返す]
    #   引数: [
    #     backend_id: backendの識別子
    #     backend_type: Built-in / Externalの区分
    #     capabilities: 宣言するCapabilityの組
    #   ]
    #   戻り値: [BackendDeclaration: 作成したbackend宣言]
    # }
    def _backend(
        self,
        backend_id: str,
        backend_type: BackendType,
        capabilities: tuple[CapabilityDeclaration, ...],
    ) -> BackendDeclaration:
        return BackendDeclaration(
            backend_id=backend_id,
            backend_type=backend_type,
            capabilities=capabilities,
        )

    # {
    #   責務: [test_declaration_normalizes_names_and_constraints: 宣言の入出力と制約が正規化されることを検証する]
    #   処理: [1: 重複と空白を含む入力で宣言を作る, 2: 集合とname順タプルへの正規化結果を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_declaration_normalizes_names_and_constraints(self) -> None:
        declaration = CapabilityDeclaration(
            kind="chat",
            inputs=[" text ", "text"],
            outputs=("text",),
            constraints={"max_tokens": 512, "context_length": 4096},
        )
        self.assertEqual(declaration.kind, CapabilityKind.CHAT)
        self.assertEqual(declaration.inputs, frozenset({"text"}))
        self.assertEqual(declaration.outputs, frozenset({"text"}))
        self.assertEqual(
            declaration.constraints,
            (("context_length", 4096), ("max_tokens", 512)),
        )
        self.assertEqual(declaration.constraint_value("context_length"), 4096)
        self.assertIsNone(declaration.constraint_value("top_p"))

    # {
    #   責務: [test_declaration_rejects_invalid_values: 不正な種別・入出力・制約値を拒否することを検証する]
    #   処理: [1: 未知種別・空名・負の値・bool値で宣言を作る, 2: いずれもValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_declaration_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            CapabilityDeclaration(kind="unknown_kind")
        with self.assertRaises(ValueError):
            CapabilityDeclaration(kind=CapabilityKind.CHAT, inputs=[""])
        with self.assertRaises(ValueError):
            CapabilityDeclaration(kind=CapabilityKind.CHAT, constraints={"context_length": -1})
        # bool は整数の部分型だが、制約値としては拒否する
        with self.assertRaises(ValueError):
            CapabilityDeclaration(kind=CapabilityKind.CHAT, constraints={"streaming": True})

    # {
    #   責務: [test_declaration_rejects_string_names_and_stripped_duplicate_constraints: 文字列の入出力とstrip後に重複する制約名を拒否することを検証する]
    #   処理: [1: 単独文字列のinputs/outputsを渡す, 2: 前後空白の違いだけで同名になる制約を渡す, 3: いずれもValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_declaration_rejects_string_names_and_stripped_duplicate_constraints(self) -> None:
        # 文字列は反復されて1文字ずつの集合になるため、inputs/outputs の単独文字列は拒否する
        with self.assertRaises(ValueError):
            CapabilityDeclaration(kind=CapabilityKind.CHAT, inputs="text")
        with self.assertRaises(ValueError):
            CapabilityDeclaration(kind=CapabilityKind.CHAT, outputs="text")
        with self.assertRaises(ValueError):
            CapabilityRequirement(kind=CapabilityKind.CHAT, required_inputs="text")
        with self.assertRaises(ValueError):
            CapabilityRequirement(kind=CapabilityKind.CHAT, required_outputs="text")
        # "a" と " a" は strip 後に同名となるため、重複として拒否する
        with self.assertRaises(ValueError):
            CapabilityDeclaration(
                kind=CapabilityKind.CHAT,
                constraints=[("a", 1), (" a", 2)],
            )
        with self.assertRaises(ValueError):
            CapabilityRequirement(
                kind=CapabilityKind.CHAT,
                min_constraints=[("a", 1), (" a", 2)],
            )

    # {
    #   責務: [test_backend_rejects_empty_id_and_duplicate_kind: backend宣言の空ID・Capability種別重複を拒否することを検証する]
    #   処理: [1: 空白のみのIDを渡す, 2: 同種別のCapabilityを2件渡す, 3: いずれもValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_backend_rejects_empty_id_and_duplicate_kind(self) -> None:
        with self.assertRaises(ValueError):
            self._backend(" ", BackendType.BUILTIN, (self._chat(),))
        with self.assertRaises(ValueError):
            self._backend("dup", BackendType.EXTERNAL, (self._chat(), self._chat(8192)))

    # {
    #   責務: [test_registry_lists_backends_in_deterministic_id_order: 登録簿の一覧がbackend_id昇順になることを検証する]
    #   処理: [1: 登録順を崩して3件登録する, 2: 一覧がID昇順になることを確認する, 3: IDでの取得と未登録時のKeyErrorを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_registry_lists_backends_in_deterministic_id_order(self) -> None:
        registry = LLMBackendRegistry()
        registry.register(self._backend("ollama-external", BackendType.EXTERNAL, (self._chat(),)))
        registry.register(self._backend("llamacpp-builtin", BackendType.BUILTIN, (self._chat(),)))
        registry.register(self._backend("alpha", BackendType.BUILTIN, ()))

        ids = [backend.backend_id for backend in registry.list_backends()]
        self.assertEqual(ids, ["alpha", "llamacpp-builtin", "ollama-external"])
        self.assertEqual(registry.get_backend("ollama-external").backend_type, BackendType.EXTERNAL)
        with self.assertRaises(KeyError):
            registry.get_backend("missing")

    # {
    #   責務: [test_registry_rejects_duplicate_backend_id: 同じbackend_idの二重登録を拒否することを検証する]
    #   処理: [1: 同じIDで2件登録する, 2: 2件目がValueErrorになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_registry_rejects_duplicate_backend_id(self) -> None:
        registry = LLMBackendRegistry()
        registry.register(self._backend("same", BackendType.BUILTIN, ()))
        with self.assertRaises(ValueError):
            registry.register(self._backend("same", BackendType.EXTERNAL, ()))

    # {
    #   責務: [test_match_accepts_when_all_requirements_are_met: 全要求を満たすbackendが受理されることを検証する]
    #   処理: [1: 入出力と制約が要求以上のbackendを用意する, 2: 判定を行う, 3: 受理と理由なしを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_match_accepts_when_all_requirements_are_met(self) -> None:
        backend = self._backend("llamacpp-builtin", BackendType.BUILTIN, (self._chat(8192),))
        requirement = CapabilityRequirement(
            kind=CapabilityKind.CHAT,
            required_inputs={"text"},
            required_outputs={"text"},
            min_constraints={"context_length": 4096},
        )
        result = match_backend(backend, requirement)
        self.assertTrue(result.accepted)
        self.assertEqual(result.reasons, ())
        self.assertEqual(result.backend_id, "llamacpp-builtin")

    # {
    #   責務: [test_match_reports_each_unmet_reason: 満たさない要求ごとに理由が出ることを検証する]
    #   処理: [1: 入力・出力・制約の不足を持つbackendを用意する, 2: 判定を行う, 3: 不足ごとの理由が4件揃うことを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_match_reports_each_unmet_reason(self) -> None:
        backend = self._backend("ollama-external", BackendType.EXTERNAL, (self._chat(2048),))
        requirement = CapabilityRequirement(
            kind=CapabilityKind.CHAT,
            required_inputs={"text", "image"},
            required_outputs={"json"},
            min_constraints={"context_length": 4096, "max_tokens": 128},
        )
        result = match_backend(backend, requirement)
        self.assertFalse(result.accepted)
        self.assertEqual(len(result.reasons), 4)
        joined = " / ".join(result.reasons)
        self.assertIn("image", joined)
        self.assertIn("json", joined)
        self.assertIn("context_length", joined)
        self.assertIn("max_tokens", joined)

    # {
    #   責務: [test_match_rejects_missing_capability_kind: 宣言の無い種別が理由付きで拒否されることを検証する]
    #   処理: [1: chatのみ宣言したbackendへstructured_outputを要求する, 2: 判定を行う, 3: 種別未宣言の理由を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_match_rejects_missing_capability_kind(self) -> None:
        backend = self._backend("alpha", BackendType.BUILTIN, (self._chat(),))
        requirement = CapabilityRequirement(kind=CapabilityKind.STRUCTURED_OUTPUT)
        result = match_backend(backend, requirement)
        self.assertFalse(result.accepted)
        self.assertEqual(len(result.reasons), 1)
        self.assertIn("structured_output", result.reasons[0])

    # {
    #   責務: [test_match_backends_keeps_registry_order: 全backend判定が登録簿の順序を保つことを検証する]
    #   処理: [1: 登録順と異なるIDを持つ2件を登録する, 2: 全件判定を行う, 3: ID順と可否の対応を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_match_backends_keeps_registry_order(self) -> None:
        registry = LLMBackendRegistry()
        registry.register(self._backend("b-external", BackendType.EXTERNAL, (self._chat(),)))
        registry.register(self._backend("a-builtin", BackendType.BUILTIN, ()))
        requirement = CapabilityRequirement(kind=CapabilityKind.CHAT)
        results = match_backends(registry, requirement)
        self.assertEqual([result.backend_id for result in results], ["a-builtin", "b-external"])
        self.assertEqual([result.accepted for result in results], [False, True])

    # {
    #   責務: [test_resolve_selects_first_compatible_backend_regardless_of_type: Built-inとExternalを同一APIで選べることを検証する]
    #   処理: [1: 不適合のBuilt-inと適合のExternalを登録する, 2: 要求で解決する, 3: Externalが選ばれることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_resolve_selects_first_compatible_backend_regardless_of_type(self) -> None:
        registry = LLMBackendRegistry()
        # Built-inは要求を満たさず、Externalが選ばれることを確認する（同一APIで切替）
        registry.register(self._backend("builtin-small", BackendType.BUILTIN, (self._chat(1024),)))
        registry.register(
            self._backend("external-large", BackendType.EXTERNAL, (self._chat(8192),))
        )
        requirement = CapabilityRequirement(
            kind=CapabilityKind.CHAT, min_constraints={"context_length": 4096}
        )
        selected = resolve_backend(registry, requirement)
        self.assertEqual(selected.backend_id, "external-large")
        self.assertEqual(selected.backend_type, BackendType.EXTERNAL)

    # {
    #   責務: [test_resolve_rejects_with_reasons_when_no_backend_matches: 適合backendが無い場合に理由付きで拒否されることを検証する]
    #   処理: [1: 制約不足のbackendを1件登録する, 2: 解決を試みる, 3: 例外メッセージに理由が含まれることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_resolve_rejects_with_reasons_when_no_backend_matches(self) -> None:
        registry = LLMBackendRegistry()
        registry.register(self._backend("alpha", BackendType.BUILTIN, (self._chat(1024),)))
        requirement = CapabilityRequirement(
            kind=CapabilityKind.CHAT, min_constraints={"context_length": 4096}
        )
        with self.assertRaises(CapabilityRejectedError) as context:
            resolve_backend(registry, requirement)
        self.assertIn("alpha", str(context.exception))
        self.assertIn("context_length", str(context.exception))
        self.assertFalse(context.exception.results[0].accepted)

    # {
    #   責務: [test_resolve_rejects_when_registry_is_empty: 登録backendが0件の場合に拒否されることを検証する]
    #   処理: [1: 空の登録簿で解決を試みる, 2: 結果が空で0件の理由が出ることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_resolve_rejects_when_registry_is_empty(self) -> None:
        with self.assertRaises(CapabilityRejectedError) as context:
            resolve_backend(LLMBackendRegistry(), CapabilityRequirement(kind=CapabilityKind.CHAT))
        self.assertEqual(context.exception.results, ())
        self.assertIn("0件", str(context.exception))


if __name__ == "__main__":
    unittest.main()
