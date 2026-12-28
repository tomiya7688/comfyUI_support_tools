from __future__ import annotations

import pathlib
import unittest

from comfyui_support_tools.shared.postprocess_geometry import Size
from comfyui_support_tools.shared.postprocess_processor_registry import (
    JUDGE,
    TRANSFORM,
    Processor,
    ProcessorError,
    ProcessorRegistry,
    ProcessPayload,
    StepOutcome,
    StepSpec,
    UnavailableProcessorError,
    UnknownProcessorError,
    run_pipeline,
)
from comfyui_support_tools.shared.postprocess_standard_processors import (
    register_standard_processors,
)


# {
#   責務: [PostProcessorRegistryTests: Processor Registry と段階実行が判定系・変換系・標準・ユーザー定義を同じAPIで扱うことを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PostProcessorRegistryTests(unittest.TestCase):
    # {
    #   責務: [_user_tag_add: テスト用のユーザー定義変換Processorを作る（標準と同じ Processor 型）]
    #   処理: [1: タグを1つ追加するapplyを持つTransform Processorを作る]
    #   引数: []
    #   戻り値: [processor: ユーザー定義相当のProcessor]
    # }
    @staticmethod
    def _user_tag_add() -> Processor:
        # {
        #   責務: [apply: 設定のタグを付与した新しいペイロードを返す（テスト用の変換処理）]
        #   処理: [1: 既存のタグに設定のタグを加える, 2: 寸法と特徴量を引き継いで返す]
        #   引数: [payload: 入力ペイロード, settings: tag を持つ検証済み設定]
        #   戻り値: [outcome: 変換結果（verdict なし）]
        # }
        def apply(payload: ProcessPayload, settings: object) -> StepOutcome:
            tags = set(payload.tags) | {settings["tag"]}  # type: ignore[index]
            return StepOutcome(payload=ProcessPayload(size=payload.size, tags=frozenset(tags)))

        return Processor(
            name="user_tag_add",
            kind=TRANSFORM,
            settings_schema={"tag": "str"},
            apply=apply,
        )

    # {
    #   責務: [_base_payload: テスト用の入力ペイロード（1000x500、タグ・特徴量付き）を作る]
    #   処理: [1: 寸法・タグ・特徴量を指定した ProcessPayload を作る]
    #   引数: []
    #   戻り値: [payload: 入力ペイロード]
    # }
    @staticmethod
    def _base_payload() -> ProcessPayload:
        return ProcessPayload(
            size=Size(width=1000, height=500),
            tags=frozenset({"1girl"}),
            features={"face_count": 1, "quality_score": 0.9, "similarity": 0.8},
        )

    # {
    #   責務: [test_judge_and_transform_share_one_api: 判定系と変換系が同じ run_pipeline で動き、判定はペイロードを変えないことを確認する]
    #   処理: [
    #     1: 標準の face_count（判定）と resize_fit（変換）を登録する,
    #     2: 同じ段階列で実行し、判定の verdict と変換後の寸法を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_judge_and_transform_share_one_api(self) -> None:
        registry = ProcessorRegistry()
        register_standard_processors(registry)
        run = run_pipeline(
            self._base_payload(),
            [
                StepSpec(name="face_count", settings={"min_count": 1, "max_count": 2}),
                StepSpec(name="resize_fit", settings={"box_width": 500, "box_height": 500}),
            ],
            registry,
        )
        self.assertEqual(run.records[0].verdict, True)
        self.assertIsNone(run.records[1].verdict)
        self.assertEqual(run.payload.size, Size(width=500, height=250))
        self.assertIsNone(run.stopped_at)

    # {
    #   責務: [test_standard_processor_can_be_removed_and_core_still_runs: 標準Processorを削除してもユーザー定義だけで段階実行が成立することを確認する]
    #   処理: [
    #     1: 標準を登録してから face_count を削除する,
    #     2: 削除後の face_count を指定すると未登録エラーになり、標準への代替は行わないことを確認する,
    #     3: 標準を全て外し、ユーザー定義だけの段階列が実行できることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_standard_processor_can_be_removed_and_core_still_runs(self) -> None:
        registry = ProcessorRegistry()
        register_standard_processors(registry)
        registry.unregister("face_count")
        with self.assertRaises(UnknownProcessorError):
            run_pipeline(
                self._base_payload(),
                [StepSpec(name="face_count", settings={"min_count": 1, "max_count": 2})],
                registry,
            )
        for name in registry.names():
            registry.unregister(name)
        registry.register(self._user_tag_add())
        run = run_pipeline(
            self._base_payload(),
            [StepSpec(name="user_tag_add", settings={"tag": "custom"})],
            registry,
        )
        self.assertEqual(run.payload.tags, frozenset({"1girl", "custom"}))

    # {
    #   責務: [test_user_defined_processor_mixes_with_standard_in_one_pipeline: ユーザー定義と標準を同じ段階列に混在できることを確認する]
    #   処理: [
    #     1: 標準の tag_condition と crop_cover、ユーザー定義の user_tag_add を登録する,
    #     2: 1つの段階列に混在させて実行し、結果のタグと寸法を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_user_defined_processor_mixes_with_standard_in_one_pipeline(self) -> None:
        registry = ProcessorRegistry()
        register_standard_processors(registry)
        registry.register(self._user_tag_add())
        run = run_pipeline(
            self._base_payload(),
            [
                StepSpec(name="user_tag_add", settings={"tag": "custom"}),
                StepSpec(name="tag_condition", settings={"required_tags": ["custom", "1girl"]}),
                StepSpec(name="crop_cover", settings={"width": 100, "height": 100}),
            ],
            registry,
        )
        self.assertEqual([record.verdict for record in run.records], [None, True, None])
        # 切り抜きは元画像内の矩形なので、1000x500 から比 1:1 の 500x500 になる
        self.assertEqual(run.payload.size, Size(width=500, height=500))

    # {
    #   責務: [test_stop_on_fail_stops_at_failed_judge: 判定系が不合格で stop_on_fail の時、その段で止まることを確認する]
    #   処理: [
    #     1: 類似度が下限未満の入力で similarity（stop_on_fail）と後続の変換を実行する,
    #     2: 後続の変換が実行されず、停止した段の名前が記録されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stop_on_fail_stops_at_failed_judge(self) -> None:
        registry = ProcessorRegistry()
        register_standard_processors(registry)
        run = run_pipeline(
            self._base_payload(),
            [
                StepSpec(name="similarity", settings={"min_similarity": 0.95}, stop_on_fail=True),
                StepSpec(name="letterbox", settings={"canvas_width": 64, "canvas_height": 64}),
            ],
            registry,
        )
        self.assertEqual(run.stopped_at, "similarity")
        self.assertEqual(len(run.records), 1)
        self.assertEqual(run.payload.size, Size(width=1000, height=500))

    # {
    #   責務: [test_settings_are_validated_against_schema: 未知・欠落・型違いの設定を拒否することを確認する]
    #   処理: [
    #     1: 未知の設定名、欠落、bool の整数、文字列1つのstr_listを指定し、いずれも ProcessorError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_settings_are_validated_against_schema(self) -> None:
        registry = ProcessorRegistry()
        register_standard_processors(registry)
        cases = (
            ("face_count", {"min_count": 1, "max_count": 2, "extra": 3}),
            ("face_count", {"min_count": 1}),
            ("face_count", {"min_count": True, "max_count": 2}),
            ("tag_condition", {"required_tags": "1girl"}),
        )
        for name, settings in cases:
            with self.subTest(name=name, settings=settings):
                with self.assertRaises(ProcessorError):
                    run_pipeline(
                        self._base_payload(), [StepSpec(name=name, settings=settings)], registry
                    )

    # {
    #   責務: [test_judge_cannot_change_payload_and_transform_cannot_return_verdict: 種別と結果の約束違反を拒否することを確認する]
    #   処理: [
    #     1: 判定系がペイロードを変える Processor を実行し ProcessorError を確認する,
    #     2: 変換系が verdict を返す Processor を実行し ProcessorError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_judge_cannot_change_payload_and_transform_cannot_return_verdict(self) -> None:
        # {
        #   責務: [bad_judge: 判定系なのにペイロードを変える不正な処理（テスト用）]
        #   処理: [1: 寸法を1x1に変えたペイロードと verdict を返す]
        #   引数: [payload: 入力ペイロード, settings: 検証済み設定]
        #   戻り値: [outcome: 不正な結果]
        # }
        def bad_judge(payload: ProcessPayload, settings: object) -> StepOutcome:
            return StepOutcome(payload=ProcessPayload(size=Size(width=1, height=1)), verdict=True)

        # {
        #   責務: [bad_transform: 変換系なのに verdict を返す不正な処理（テスト用）]
        #   処理: [1: 入力をそのまま返し、verdict を付ける]
        #   引数: [payload: 入力ペイロード, settings: 検証済み設定]
        #   戻り値: [outcome: 不正な結果]
        # }
        def bad_transform(payload: ProcessPayload, settings: object) -> StepOutcome:
            return StepOutcome(payload=payload, verdict=True)

        registry = ProcessorRegistry()
        registry.register(
            Processor(name="bad_judge", kind=JUDGE, settings_schema={}, apply=bad_judge)
        )
        registry.register(
            Processor(name="bad_transform", kind=TRANSFORM, settings_schema={}, apply=bad_transform)
        )
        with self.assertRaises(ProcessorError):
            run_pipeline(self._base_payload(), [StepSpec(name="bad_judge")], registry)
        with self.assertRaises(ProcessorError):
            run_pipeline(self._base_payload(), [StepSpec(name="bad_transform")], registry)

    # {
    #   責務: [test_unavailable_processor_is_reported_and_refused: 健全性が利用不可の Processor は状態に報告され、実行が拒否されることを確認する]
    #   処理: [
    #     1: 依存不足を返す health_check を持つ Processor を登録する,
    #     2: statuses に healthy=False と理由が出ることを確認する,
    #     3: 実行時に UnavailableProcessorError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unavailable_processor_is_reported_and_refused(self) -> None:
        registry = ProcessorRegistry()
        registry.register(
            Processor(
                name="needs_lib",
                kind=TRANSFORM,
                settings_schema={},
                apply=lambda payload, settings: StepOutcome(payload=payload),
                capability=frozenset({"transform"}),
                health_check=lambda: "依存ライブラリが未導入です",
            )
        )
        status = registry.statuses()[0]
        self.assertFalse(status.healthy)
        self.assertEqual(status.reason, "依存ライブラリが未導入です")
        with self.assertRaises(UnavailableProcessorError):
            run_pipeline(self._base_payload(), [StepSpec(name="needs_lib")], registry)

    # {
    #   責務: [test_registry_rejects_duplicate_and_invalid_registration: 重複登録と不正な宣言を拒否することを確認する]
    #   処理: [
    #     1: 同名の Processor を2回登録し ProcessorError を確認する,
    #     2: 未対応の種別と未対応の設定型を指定し ProcessorError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_registry_rejects_duplicate_and_invalid_registration(self) -> None:
        registry = ProcessorRegistry()
        register_standard_processors(registry)
        with self.assertRaises(ProcessorError):
            register_standard_processors(registry)
        with self.assertRaises(ProcessorError):
            Processor(
                name="x",
                kind="other",
                settings_schema={},
                apply=lambda p, s: StepOutcome(payload=p),
            )
        with self.assertRaises(ProcessorError):
            Processor(
                name="x",
                kind=JUDGE,
                settings_schema={"a": "dict"},
                apply=lambda p, s: StepOutcome(payload=p),
            )

    # {
    #   責務: [test_core_module_does_not_import_standard_processors: Core が標準Processorを直接 import していないことを確認する]
    #   処理: [
    #     1: Core モジュールのソースを読み、標準モジュールの import が無いことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_core_module_does_not_import_standard_processors(self) -> None:
        core = (
            pathlib.Path(__file__).resolve().parents[1]
            / "src"
            / "comfyui_support_tools"
            / "shared"
            / "postprocess_processor_registry.py"
        )
        self.assertNotIn("postprocess_standard_processors", core.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
