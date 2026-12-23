"""Tests for the deterministic AI disclosure sidecar verifier (opt-in state, JSON shape, field values)."""

import json
import unittest
from datetime import datetime, timezone

from src.comfyui_support_tools.shared.ai_disclosure_check import (
    SidecarCheckIssue,
    SidecarCheckResult,
    verify_disclosure_sidecar,
)
from src.comfyui_support_tools.shared.ai_disclosure_sidecar import (
    AiGenerationInfo,
    build_disclosure_sidecar,
    serialize_disclosure_sidecar,
)


# {
# 責務: [ _info: テスト用に生成情報を作る ]
# 処理: [ 1: 引数からAiGenerationInfoを作る ]
# 引数: [ opt_in: opt-inの状態, tool_name: 生成ツール名, model_name: モデル名, generated_at: 生成日時 ]
# 戻り値: [ AiGenerationInfo: 作成した生成情報 ]
# }
def _info(
    opt_in: bool = True,
    tool_name: str = "ComfyUI Support Tools",
    model_name: str | None = "sample-model.safetensors",
) -> AiGenerationInfo:
    return AiGenerationInfo(
        tool_name=tool_name,
        model_name=model_name,
        generated_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
        opt_in=opt_in,
    )


# {
# 責務: [ _valid_text: opt-inの生成情報から作った正しいsidecarのJSON文字列を返す ]
# 処理: [ 1: 生成情報からsidecarを作る, 2: JSON文字列へ変換する ]
# 引数: [ info: 生成情報（opt-in有効であること） ]
# 戻り値: [ str: 正しいsidecarのJSON文字列 ]
# }
def _valid_text(info: AiGenerationInfo | None = None) -> str:
    sidecar = build_disclosure_sidecar(info or _info())
    assert sidecar is not None
    return serialize_disclosure_sidecar(sidecar)


_MISSING = object()


# {
# 責務: [ _edited: 正しいsidecarのJSONを辞書にしてから一部を書き換え、JSON文字列にし直す ]
# 処理: [ 1: JSONを辞書にする, 2: 指定のキーを書き換える（削除も可）, 3: JSON文字列にする ]
# 引数: [ changes: 書き換えるキーと値（値がMISSINGなら削除する） ]
# 戻り値: [ str: 書き換えたJSON文字列 ]
# }
def _edited(**changes: object) -> str:
    data = json.loads(_valid_text())
    for key, value in changes.items():
        if value is _MISSING:
            del data[key]
        else:
            data[key] = value
    return json.dumps(data)


# {
# 責務: [ VerifyDisclosureSidecarTest: sidecar検証の判定（opt-in状態・JSON形状・値の一致）を確認する ]
# フィールド: [ なし（テストメソッドのみを持つ） ]
# 処理: [ 1: 各 test_ メソッドが判定の組み合わせを個別に確認する ]
# }
class VerifyDisclosureSidecarTest(unittest.TestCase):
    # {
    # 責務: [ assertIssues: 不整合のコードとフィールドの組が検証順で一致することを確認する ]
    # 処理: [ 1: 結果がNGであることを確認する, 2: 組の列が期待値と検証順で一致することを確認する ]
    # 引数: [ result: 検証結果, expected: 期待する（コード, フィールド）の列 ]
    # 戻り値: [ なし ]
    # }
    def assertIssues(self, result: SidecarCheckResult, expected: list[tuple[str, str]]) -> None:
        # 不整合のコードとフィールドの組が、検証順で一致することを確認する
        self.assertFalse(result.ok)
        self.assertEqual(
            [(issue.code, issue.field) for issue in result.issues],
            expected,
        )

    # {
    # 責務: [ test_opt_out_without_sidecar_is_ok: opt-outでsidecarが無いのは正しい状態 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_opt_out_without_sidecar_is_ok(self) -> None:
        # opt-outでsidecarが無いのは正しい状態
        result = verify_disclosure_sidecar(_info(opt_in=False), None)
        self.assertTrue(result.ok)
        self.assertEqual(result.issues, ())

    # {
    # 責務: [ test_opt_out_with_sidecar_is_unexpected: opt-outなのにsidecarがあれば不整合 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_opt_out_with_sidecar_is_unexpected(self) -> None:
        # opt-outなのにsidecarがあれば不整合
        result = verify_disclosure_sidecar(_info(opt_in=False), _valid_text())
        self.assertIssues(result, [("unexpected_sidecar", "")])

    # {
    # 責務: [ test_opt_in_without_sidecar_is_missing: opt-inなのにsidecarが無ければ不整合 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_opt_in_without_sidecar_is_missing(self) -> None:
        # opt-inなのにsidecarが無ければ不整合
        result = verify_disclosure_sidecar(_info(), None)
        self.assertIssues(result, [("missing_sidecar", "")])

    # {
    # 責務: [ test_matching_sidecar_is_ok: 生成情報から作ったsidecarは整合する ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_matching_sidecar_is_ok(self) -> None:
        # 生成情報から作ったsidecarは整合する
        result = verify_disclosure_sidecar(_info(), _valid_text())
        self.assertTrue(result.ok)
        self.assertEqual(result.issues, ())

    # {
    # 責務: [ test_matching_sidecar_without_model_name_is_ok: モデル名が未指定（null）の場合も整合する ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_matching_sidecar_without_model_name_is_ok(self) -> None:
        # モデル名が未指定（null）の場合も整合する
        info = _info(model_name=None)
        result = verify_disclosure_sidecar(info, _valid_text(info))
        self.assertTrue(result.ok)

    # {
    # 責務: [ test_invalid_json_is_reported: JSONとして読めない文字列は不整合 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_json_is_reported(self) -> None:
        # JSONとして読めない文字列は不整合
        result = verify_disclosure_sidecar(_info(), "{ not json")
        self.assertIssues(result, [("invalid_json", "")])

    # {
    # 責務: [ test_non_object_json_is_reported: JSONでもオブジェクトでなければ不整合 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_object_json_is_reported(self) -> None:
        # JSONでもオブジェクトでなければ不整合
        result = verify_disclosure_sidecar(_info(), "[1, 2, 3]")
        self.assertIssues(result, [("not_object", "")])

    # {
    # 責務: [ test_duplicate_key_is_reported: 同じキーが2回あれば、後の値で上書きせず不整合にする ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_key_is_reported(self) -> None:
        # 同じキーが2回あれば、後の値で上書きせず不整合にする
        text = '{"schema": "x", "schema": "comfyui-support-tools.ai-disclosure-sidecar"}'
        result = verify_disclosure_sidecar(_info(), text)
        self.assertIssues(result, [("duplicate_key", "")])

    # {
    # 責務: [ test_missing_field_is_reported: 必須フィールドが無ければ不整合（フィールド名だけを報告する） ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_missing_field_is_reported(self) -> None:
        # 必須フィールドが無ければ不整合（フィールド名だけを報告する）
        result = verify_disclosure_sidecar(_info(), _edited(generator_tool=_MISSING))
        self.assertIssues(result, [("missing_field", "generator_tool")])

    # {
    # 責務: [ test_extra_field_is_reported: 期待しないフィールドがあれば不整合（自由形式の項目を許さない） ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_extra_field_is_reported(self) -> None:
        # 期待しないフィールドがあれば不整合（自由形式の項目を許さない）
        result = verify_disclosure_sidecar(_info(), _edited(prompt="secret text"))
        self.assertIssues(result, [("extra_field", "prompt")])

    # {
    # 責務: [ test_mismatched_tool_name_is_reported: 生成ツール名が生成情報と違えば不整合。値そのものは報告に含めない ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_mismatched_tool_name_is_reported(self) -> None:
        # 生成ツール名が生成情報と違えば不整合。値そのものは報告に含めない
        result = verify_disclosure_sidecar(_info(), _edited(generator_tool="Other Tool"))
        self.assertIssues(result, [("mismatch", "generator_tool")])
        self.assertNotIn("Other Tool", repr(result))

    # {
    # 責務: [ test_bool_is_not_accepted_as_int: JSONのtrueは整数1と同じ扱いにしない（型も一致が必要） ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_bool_is_not_accepted_as_int(self) -> None:
        # JSONのtrueは整数1と同じ扱いにしない（型も一致が必要）
        result = verify_disclosure_sidecar(_info(), _edited(schema_version=True))
        self.assertIssues(result, [("mismatch", "schema_version")])

    # {
    # 責務: [ test_ai_generated_must_be_true: ai_generated が文字列 "true" などでは一致しない ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_ai_generated_must_be_true(self) -> None:
        # ai_generated が文字列 "true" などでは一致しない
        result = verify_disclosure_sidecar(_info(), _edited(ai_generated="true"))
        self.assertIssues(result, [("mismatch", "ai_generated")])

    # {
    # 責務: [ test_model_name_mismatch_is_reported: モデル名が違えば不整合 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_model_name_mismatch_is_reported(self) -> None:
        # モデル名が違えば不整合
        result = verify_disclosure_sidecar(_info(), _edited(model_name="another-model"))
        self.assertIssues(result, [("mismatch", "model_name")])

    # {
    # 責務: [ test_generated_time_mismatch_is_reported: 生成日時（UTC文字列）が違えば不整合 ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_generated_time_mismatch_is_reported(self) -> None:
        # 生成日時（UTC文字列）が違えば不整合
        result = verify_disclosure_sidecar(
            _info(), _edited(generated_at_utc="2026-01-02T03:04:06Z")
        )
        self.assertIssues(result, [("mismatch", "generated_at_utc")])

    # {
    # 責務: [ test_multiple_issues_keep_fixed_order: 複数の不整合は、期待フィールド順・余分なキーはキー名順で並ぶ ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_multiple_issues_keep_fixed_order(self) -> None:
        # 複数の不整合は、期待フィールド順・余分なキーはキー名順で並ぶ
        result = verify_disclosure_sidecar(
            _info(),
            _edited(
                schema=_MISSING,
                generator_tool="Other",
                zzz=1,
                aaa=2,
            ),
        )
        self.assertIssues(
            result,
            [
                ("missing_field", "schema"),
                ("mismatch", "generator_tool"),
                ("extra_field", "aaa"),
                ("extra_field", "zzz"),
            ],
        )

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力には常に同じ結果を返す ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self) -> None:
        # 同じ入力には常に同じ結果を返す
        text = _edited(generator_tool="Other")
        self.assertEqual(
            verify_disclosure_sidecar(_info(), text),
            verify_disclosure_sidecar(_info(), text),
        )

    # {
    # 責務: [ test_invalid_generation_info_raises: 生成情報が規則に反すれば、検証の前に ValueError を伝える ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_generation_info_raises(self) -> None:
        # 生成情報が規則に反すれば、検証の前に ValueError を伝える
        with self.assertRaises(ValueError):
            verify_disclosure_sidecar(_info(tool_name=""), _valid_text())

    # {
    # 責務: [ test_issue_is_immutable_value: 不整合の報告は不変のデータとして比較できる ]
    # 処理: [ 1: テスト用の入力を作る, 2: verify_disclosure_sidecar を呼ぶ, 3: 結果を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_issue_is_immutable_value(self) -> None:
        # 不整合の報告は不変のデータとして比較できる
        self.assertEqual(
            SidecarCheckIssue("mismatch", "model_name"),
            SidecarCheckIssue("mismatch", "model_name"),
        )


if __name__ == "__main__":
    unittest.main()
