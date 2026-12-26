"""Post Process Pipeline の段階列検証モデルの単体テスト。"""

import unittest

from comfyui_support_tools.shared.post_process_pipeline_model import (
    ALWAYS_CONDITION,
    PipelineStage,
    PipelineValidationError,
    validate_pipeline,
)

KNOWN = frozenset({"upscale", "face_fix", "color_adjust", "watermark"})


# {
#   責務: [
#     PipelineModelTest: 段階列の検証（既知名・空条件・参照・循環・順序）を確認する
#   ]
#   処理: [
#     1: 正常な列は入力と同じ順番で返ることを確認する,
#     2: 空の名前・条件・参照先を生成時に拒否することを確認する,
#     3: 未知の段階名・未知の参照・重複・循環を validate_pipeline で拒否することを確認する
#   ]
#   フィールド: []
#   引数: []
#   戻り値: []
# }
class PipelineModelTest(unittest.TestCase):
    # {
    #   責務: [ test_valid_pipeline_keeps_list_order: 正常な列を列の順番のまま返す ]
    #   処理: [ 1: 3段階の列を検証する, 2: 返り値が入力と同じ順番か比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_pipeline_keeps_list_order(self):
        stages = [
            PipelineStage("color_adjust", ALWAYS_CONDITION),
            PipelineStage("upscale", "score>=0.5", depends_on=("color_adjust",)),
            PipelineStage("watermark", "tag:nsfw==false"),
        ]
        result = validate_pipeline(stages, KNOWN)
        self.assertEqual([s.name for s in result], ["color_adjust", "upscale", "watermark"])
        self.assertEqual(result, tuple(stages))

    # {
    #   責務: [ test_empty_pipeline_is_accepted: 段階が0件の列を有効として返す ]
    #   処理: [ 1: 空の列を検証する, 2: 空の tuple が返ることを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_pipeline_is_accepted(self):
        self.assertEqual(validate_pipeline([], KNOWN), ())

    # {
    #   責務: [ test_stage_rejects_empty_name: 空または空白だけの段階名を生成時に拒否する ]
    #   処理: [ 1: 空と空白の名前で段階を生成し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_empty_name(self):
        for name in ("", "   "):
            with self.subTest(name=name):
                with self.assertRaises(PipelineValidationError):
                    PipelineStage(name, ALWAYS_CONDITION)

    # {
    #   責務: [ test_stage_rejects_empty_condition: 空または空白だけの条件を生成時に拒否する ]
    #   処理: [ 1: 空と空白の条件で段階を生成し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_empty_condition(self):
        for condition in ("", "  \t"):
            with self.subTest(condition=condition):
                with self.assertRaises(PipelineValidationError):
                    PipelineStage("upscale", condition)

    # {
    #   責務: [ test_stage_rejects_empty_dependency_name: 空の参照先を生成時に拒否する ]
    #   処理: [ 1: 空文字を含む depends_on で段階を生成し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_empty_dependency_name(self):
        with self.assertRaises(PipelineValidationError):
            PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("",))

    # {
    #   責務: [ test_stage_normalizes_depends_on_to_tuple: depends_on をlistからtupleへ揃える ]
    #   処理: [ 1: list で生成する, 2: tuple になっていることを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_normalizes_depends_on_to_tuple(self):
        stage = PipelineStage("upscale", ALWAYS_CONDITION, depends_on=["face_fix"])
        self.assertEqual(stage.depends_on, ("face_fix",))

    # {
    #   責務: [ test_stage_rejects_duplicate_dependency_name: 同じ参照先が重複する段階を生成時に拒否する ]
    #   処理: [ 1: 同じ段階名を2回含む depends_on で段階を生成し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_duplicate_dependency_name(self):
        with self.assertRaisesRegex(PipelineValidationError, "重複"):
            PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("face_fix", "face_fix"))

    # {
    #   責務: [ test_stage_rejects_string_depends_on: 文字列の depends_on を生成時に拒否する ]
    #   処理: [ 1: 文字列で depends_on を渡して段階を生成し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_string_depends_on(self):
        with self.assertRaises(PipelineValidationError):
            PipelineStage("upscale", ALWAYS_CONDITION, depends_on="face_fix")

    # {
    #   責務: [ test_stage_rejects_non_iterable_depends_on: 反復できない depends_on を TypeError ではなく検査エラーで拒否する ]
    #   処理: [ 1: None と数値を depends_on にして段階を生成し、PipelineValidationError を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_non_iterable_depends_on(self):
        for depends_on in (None, 123):
            with self.subTest(depends_on=depends_on):
                with self.assertRaises(PipelineValidationError):
                    PipelineStage("upscale", ALWAYS_CONDITION, depends_on=depends_on)

    # {
    #   責務: [ test_stage_rejects_non_str_fields: 文字列でない名前・条件・参照先を生成時に拒否する ]
    #   処理: [ 1: 名前・条件・参照先の要素をそれぞれ非文字列にして段階を生成し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_rejects_non_str_fields(self):
        cases = [
            ("name", (None, ALWAYS_CONDITION, ())),
            ("name", (123, ALWAYS_CONDITION, ())),
            ("condition", ("upscale", None, ())),
            ("condition", ("upscale", 1, ())),
            ("depends_on", ("upscale", ALWAYS_CONDITION, (1,))),
        ]
        for field, (name, condition, depends_on) in cases:
            with self.subTest(field=field, value=(name, condition, depends_on)):
                with self.assertRaises(PipelineValidationError):
                    PipelineStage(name, condition, depends_on=depends_on)

    # {
    #   責務: [ test_rejects_unknown_stage_name: 既知の処理名以外の段階を拒否する ]
    #   処理: [ 1: 既知でない段階名を含む列を検証し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_unknown_stage_name(self):
        stages = [PipelineStage("unknown_proc", ALWAYS_CONDITION)]
        with self.assertRaisesRegex(PipelineValidationError, "未知の段階名"):
            validate_pipeline(stages, KNOWN)

    # {
    #   責務: [ test_rejects_unknown_dependency: 列にない段階への参照を拒否する ]
    #   処理: [ 1: 既知だが列にない段階を参照する列を検証し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_unknown_dependency(self):
        stages = [PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("watermark",))]
        with self.assertRaisesRegex(PipelineValidationError, "未知の段階"):
            validate_pipeline(stages, KNOWN)

    # {
    #   責務: [ test_rejects_duplicate_stage_names: 同じ段階名の重複を拒否する ]
    #   処理: [ 1: 同名の段階を2つ含む列を検証し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_duplicate_stage_names(self):
        stages = [
            PipelineStage("upscale", ALWAYS_CONDITION),
            PipelineStage("upscale", "score>=0.5"),
        ]
        with self.assertRaisesRegex(PipelineValidationError, "重複"):
            validate_pipeline(stages, KNOWN)

    # {
    #   責務: [ test_rejects_self_dependency: 自分自身を参照する段階を循環として拒否する ]
    #   処理: [ 1: 自己参照の段階を含む列を検証し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_self_dependency(self):
        stages = [PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("upscale",))]
        with self.assertRaisesRegex(PipelineValidationError, "循環"):
            validate_pipeline(stages, KNOWN)

    # {
    #   責務: [ test_rejects_two_stage_cycle: 2段階の相互参照を循環として拒否する ]
    #   処理: [ 1: 相互に参照する2段階を検証し、例外を確認する, 2: エラー文に循環の経路が含まれることを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_two_stage_cycle(self):
        stages = [
            PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("face_fix",)),
            PipelineStage("face_fix", ALWAYS_CONDITION, depends_on=("upscale",)),
        ]
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline(stages, KNOWN)
        self.assertIn("循環", str(ctx.exception))
        self.assertIn("upscale", str(ctx.exception))
        self.assertIn("face_fix", str(ctx.exception))

    # {
    #   責務: [ test_rejects_cycle_behind_acyclic_stage: 循環に属さない段階があっても循環を拒否する ]
    #   処理: [ 1: 正常な段階と3段階の循環を並べた列を検証し、例外を確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_cycle_behind_acyclic_stage(self):
        stages = [
            PipelineStage("color_adjust", ALWAYS_CONDITION),
            PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("face_fix",)),
            PipelineStage("face_fix", ALWAYS_CONDITION, depends_on=("watermark",)),
            PipelineStage("watermark", ALWAYS_CONDITION, depends_on=("upscale",)),
        ]
        with self.assertRaisesRegex(PipelineValidationError, "循環"):
            validate_pipeline(stages, KNOWN)

    # {
    #   責務: [ test_accepts_forward_reference_without_cycle: 後ろの段階への参照で循環がなければ受け付ける ]
    #   処理: [ 1: 先頭が後続の段階を参照する列を検証する, 2: 循環がないため例外が出ないことを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_accepts_forward_reference_without_cycle(self):
        stages = [
            PipelineStage("upscale", ALWAYS_CONDITION, depends_on=("face_fix",)),
            PipelineStage("face_fix", ALWAYS_CONDITION),
        ]
        result = validate_pipeline(stages, KNOWN)
        self.assertEqual([s.name for s in result], ["upscale", "face_fix"])

    # {
    #   責務: [ test_pipeline_validation_error_is_value_error: 検証例外が ValueError として扱えることを確認する ]
    #   処理: [ 1: 未知の段階名で例外を発生させ、ValueError として捕捉できることを確認する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pipeline_validation_error_is_value_error(self):
        with self.assertRaises(ValueError):
            validate_pipeline([PipelineStage("unknown_proc", ALWAYS_CONDITION)], KNOWN)


if __name__ == "__main__":
    unittest.main()
