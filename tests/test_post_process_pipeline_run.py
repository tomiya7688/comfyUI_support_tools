"""Post Process Pipeline の登録簿・プリセット・選択・段階実行の単体テスト。"""

import json
import unittest

from comfyui_support_tools.shared.post_process_pipeline_model import (
    PipelineStage,
    PipelineValidationError,
)
from comfyui_support_tools.shared.post_process_pipeline_preset import (
    ProcessorEntry,
    build_registry,
    make_preset,
    preset_from_json,
    preset_to_json,
    resolve_preset,
)
from comfyui_support_tools.shared.post_process_pipeline_run import (
    OUTCOME_FAILED,
    OUTCOME_NOT_RUN,
    OUTCOME_RAN,
    OUTCOME_REJECTED,
    OUTCOME_SKIPPED,
    STATUS_COMPLETED,
    STATUS_STOPPED,
    RunState,
    StageResult,
    evaluate_condition,
    parse_condition,
    run_pipeline,
    validate_stage_conditions,
)

# 標準処理と利用者定義処理を混在させた登録簿
REGISTRY = build_registry(
    [
        ProcessorEntry("upscale", "standard"),
        ProcessorEntry("face_fix", "standard"),
        ProcessorEntry("my_grain", "user"),
    ]
)


# {
#   責務: [
#     PostProcessPipelineTest: 登録簿・プリセット保存読込・選択・段階実行の振る舞いを確認する
#   ]
#   処理: [
#     1: 標準と利用者定義の処理を混在させて検証・保存・復元できることを確認する,
#     2: 生成ごと・機能ごと・既定の順にプリセットが選ばれることを確認する,
#     3: 条件・reject・失敗により停止理由付きで実行結果が返ることを確認する
#   ]
#   フィールド: []
#   引数: []
#   戻り値: []
# }
class PostProcessPipelineTest(unittest.TestCase):
    # {
    #   責務: [test_registry_accepts_standard_and_user_processors: 標準と利用者定義の処理を同じ登録簿に混在させられることを確認する]
    #   処理: [1: 両方の出自が登録簿に残ることを確認する, 2: 同じ名前の併存を拒否することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_registry_accepts_standard_and_user_processors(self) -> None:
        self.assertEqual(REGISTRY["upscale"].origin, "standard")
        self.assertEqual(REGISTRY["my_grain"].origin, "user")
        with self.assertRaises(PipelineValidationError):
            build_registry([ProcessorEntry("x", "standard"), ProcessorEntry("x", "user")])

    # {
    #   責務: [test_processor_entry_rejects_bad_values: 不正な処理名・出自を拒否することを確認する]
    #   処理: [1: 空の名前を拒否する, 2: 未対応の出自を拒否する]
    #   引数: []
    #   戻り値: []
    # }
    def test_processor_entry_rejects_bad_values(self) -> None:
        with self.assertRaises(PipelineValidationError):
            ProcessorEntry("  ", "standard")
        with self.assertRaises(PipelineValidationError):
            ProcessorEntry("x", "plugin")

    # {
    #   責務: [test_preset_round_trip_keeps_mixed_stages: 混在した段階列のプリセットが保存と復元で同じ内容に戻ることを確認する]
    #   処理: [1: 保存したJSONを復元して段階列が一致することを確認する, 2: JSONにバージョンが入ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_round_trip_keeps_mixed_stages(self) -> None:
        preset = make_preset(
            "夜景用",
            [
                PipelineStage("upscale", "always"),
                PipelineStage("my_grain", "score>=0.5", ("upscale",)),
                PipelineStage("face_fix", "tag:face"),
            ],
            REGISTRY,
        )
        text = preset_to_json(preset)
        self.assertEqual(json.loads(text)["version"], 1)
        restored = preset_from_json(text, REGISTRY)
        self.assertEqual(restored, preset)

    # {
    #   責務: [test_preset_from_json_rejects_broken_input: 壊れた保存データを拒否することを確認する]
    #   処理: [1: JSONの誤り・配列でない段階・未知のバージョン・未知の処理名を拒否する]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_from_json_rejects_broken_input(self) -> None:
        base = {"version": 1, "name": "p", "stages": [{"name": "upscale", "condition": "always"}]}
        broken = [
            "{not json",
            json.dumps([1, 2]),
            json.dumps({**base, "version": 2}),
            json.dumps({**base, "stages": "upscale"}),
            json.dumps({**base, "stages": [{"name": "unknown", "condition": "always"}]}),
            json.dumps({**base, "name": ""}),
        ]
        for text in broken:
            with self.subTest(text=text[:40]):
                with self.assertRaises(PipelineValidationError):
                    preset_from_json(text, REGISTRY)

    # {
    #   責務: [test_preset_from_json_rejects_bool_version: JSON の true が版1として通らないことを確認する]
    #   処理: [1: 版が true のプリセットを拒否する, 2: 版が false のプリセットを拒否する]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_from_json_rejects_bool_version(self) -> None:
        base = {"version": 1, "name": "p", "stages": [{"name": "upscale", "condition": "always"}]}
        for version in (True, False):
            with self.subTest(version=version):
                with self.assertRaises(PipelineValidationError):
                    preset_from_json(json.dumps({**base, "version": version}), REGISTRY)

    # {
    #   責務: [test_resolve_preset_prefers_generation_then_function_then_default: 選択の優先順位を確認する]
    #   処理: [1: 生成ごとの指定が最優先されることを確認する, 2: 次に機能ごと、最後に既定が使われることを確認する, 3: 存在しない名前を拒否する]
    #   引数: []
    #   戻り値: []
    # }
    def test_resolve_preset_prefers_generation_then_function_then_default(self) -> None:
        presets = {
            name: make_preset(name, [PipelineStage("upscale", "always")], REGISTRY)
            for name in ("default", "by_function", "by_generation")
        }
        bindings = {"function:retouch": "by_function", "generation:g1": "by_generation"}
        self.assertEqual(
            resolve_preset(bindings, presets, "g1", "retouch", "default").name, "by_generation"
        )
        self.assertEqual(
            resolve_preset(bindings, presets, "g2", "retouch", "default").name, "by_function"
        )
        self.assertEqual(resolve_preset(bindings, presets, None, None, "default").name, "default")
        with self.assertRaises(PipelineValidationError):
            resolve_preset({"function:x": "missing"}, presets, None, "x", "default")

    # {
    #   責務: [test_condition_parsing_and_evaluation: 条件の解釈と評価を確認する]
    #   処理: [1: スコア・タグ・参照の各条件が状態に応じて真偽になることを確認する, 2: 不正な条件を拒否する]
    #   引数: []
    #   戻り値: []
    # }
    def test_condition_parsing_and_evaluation(self) -> None:
        state = RunState(score=0.6, tags={"face"}, outcomes={"upscale": OUTCOME_RAN})
        self.assertTrue(evaluate_condition("always", state))
        self.assertTrue(evaluate_condition("score>=0.5", state))
        self.assertFalse(evaluate_condition("score>0.6", state))
        self.assertTrue(evaluate_condition("score<0.7", state))
        self.assertTrue(evaluate_condition("tag:face", state))
        self.assertTrue(evaluate_condition("tag:!hand", state))
        self.assertTrue(evaluate_condition("ran:upscale", state))
        self.assertFalse(evaluate_condition("score>=0.5", RunState()))
        for bad in ("score>=abc", "score>=nan", "tag:", "ran:", "when me"):
            with self.subTest(condition=bad):
                with self.assertRaises(PipelineValidationError):
                    parse_condition(bad)

    # {
    #   責務: [test_ran_condition_requires_dependency: ran の参照が depends_on に無い段階を実行前に拒否することを確認する]
    #   処理: [1: depends_on に無い参照を validate_stage_conditions で拒否する]
    #   引数: []
    #   戻り値: []
    # }
    def test_ran_condition_requires_dependency(self) -> None:
        with self.assertRaises(PipelineValidationError):
            validate_stage_conditions([PipelineStage("face_fix", "ran:upscale")])

    # {
    #   責務: [test_run_completes_and_passes_output_to_next_stage: 全段階を完了し、出力が次段へ渡ることを確認する]
    #   処理: [1: 各段階が入力を受けて出力を返すことを確認する, 2: 出自付きの記録が残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_run_completes_and_passes_output_to_next_stage(self) -> None:
        seen: list[tuple[str, object]] = []

        # {
        #   責務: [executor: テスト用の段階処理を表す]
        #   処理: [段階名と入力を受け、テストごとに決めた結果を返す]
        #   引数: [name: 段階名, value: 入力]
        #   戻り値: [StageResult: 段階の結果]
        # }
        def executor(name: str, value: object) -> StageResult:
            seen.append((name, value))
            return StageResult(output=f"{value}>{name}")

        report = run_pipeline(
            [PipelineStage("upscale", "always"), PipelineStage("my_grain", "always")],
            REGISTRY,
            executor,
            "img",
        )
        self.assertEqual(report.status, STATUS_COMPLETED)
        self.assertEqual(report.output, "img>upscale>my_grain")
        self.assertEqual([r.origin for r in report.records], ["standard", "user"])
        self.assertEqual(seen[1], ("my_grain", "img>upscale"))

    # {
    #   責務: [test_run_skips_unmet_condition_and_updates_score_tags: 条件を満たさない段階を飛ばし、スコアとタグで後段の条件が変わることを確認する]
    #   処理: [1: 初期スコアが低く飛ばされることを確認する, 2: 前段の結果でタグが付くと後段が実行されることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_run_skips_unmet_condition_and_updates_score_tags(self) -> None:
        # {
        #   責務: [executor: テスト用の段階処理を表す]
        #   処理: [段階名と入力を受け、テストごとに決めた結果を返す]
        #   引数: [name: 段階名, value: 入力]
        #   戻り値: [StageResult: 段階の結果]
        # }
        def executor(name: str, value: object) -> StageResult:
            if name == "upscale":
                return StageResult(output=value, score=0.9, tags=("face",))
            return StageResult(output=value)

        report = run_pipeline(
            [
                PipelineStage("my_grain", "score>=0.5"),
                PipelineStage("upscale", "always"),
                PipelineStage("face_fix", "tag:face"),
            ],
            REGISTRY,
            executor,
            "img",
            initial_score=0.1,
        )
        outcomes = {r.name: r.outcome for r in report.records}
        self.assertEqual(outcomes["my_grain"], OUTCOME_SKIPPED)
        self.assertEqual(outcomes["face_fix"], OUTCOME_RAN)
        self.assertEqual(report.status, STATUS_COMPLETED)

    # {
    #   責務: [test_reject_stops_pipeline_with_reason: reject で停止し、停止理由と未実行の段階が報告されることを確認する]
    #   処理: [1: reject の段階名と理由が停止理由に入ることを確認する, 2: 後続段階が not_run になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_reject_stops_pipeline_with_reason(self) -> None:
        # {
        #   責務: [executor: テスト用の段階処理を表す]
        #   処理: [段階名と入力を受け、テストごとに決めた結果を返す]
        #   引数: [name: 段階名, value: 入力]
        #   戻り値: [StageResult: 段階の結果]
        # }
        def executor(name: str, value: object) -> StageResult:
            if name == "face_fix":
                return StageResult(output=value, rejected=True, reason="顔が崩れています")
            return StageResult(output=value)

        report = run_pipeline(
            [
                PipelineStage("upscale", "always"),
                PipelineStage("face_fix", "always"),
                PipelineStage("my_grain", "always"),
            ],
            REGISTRY,
            executor,
            "img",
        )
        self.assertEqual(report.status, STATUS_STOPPED)
        self.assertEqual(report.stopped_by, "face_fix")
        self.assertIn("顔が崩れています", report.stop_reason)
        outcomes = [r.outcome for r in report.records]
        self.assertEqual(outcomes, [OUTCOME_RAN, OUTCOME_REJECTED, OUTCOME_NOT_RUN])

    # {
    #   責務: [test_executor_exception_is_reported_as_failure: 段階の例外が停止理由として報告され、呼び出し元へ投げられないことを確認する]
    #   処理: [1: 例外を投げる段階が failed になることを確認する, 2: 例外が run_pipeline から外へ出ないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_executor_exception_is_reported_as_failure(self) -> None:
        # {
        #   責務: [executor: テスト用の段階処理を表す]
        #   処理: [段階名と入力を受け、テストごとに決めた結果を返す]
        #   引数: [name: 段階名, value: 入力]
        #   戻り値: [StageResult: 段階の結果]
        # }
        def executor(name: str, value: object) -> StageResult:
            raise RuntimeError("boom")

        report = run_pipeline([PipelineStage("upscale", "always")], REGISTRY, executor, "img")
        self.assertEqual(report.status, STATUS_STOPPED)
        self.assertEqual(report.records[0].outcome, OUTCOME_FAILED)
        self.assertIn("boom", report.stop_reason)

    # {
    #   責務: [test_run_rejects_unregistered_processor: 登録簿に無い処理を実行前に拒否することを確認する]
    #   処理: [1: 登録簿に無い段階名で PipelineValidationError になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_run_rejects_unregistered_processor(self) -> None:
        with self.assertRaises(PipelineValidationError):
            run_pipeline(
                [PipelineStage("ghost", "always")],
                REGISTRY,
                lambda name, value: StageResult(output=value),
                "img",
            )


if __name__ == "__main__":
    unittest.main()
