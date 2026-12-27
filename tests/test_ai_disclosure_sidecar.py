"""Tests for the deterministic AI disclosure sidecar builder (opt-in, no personal data, repeatability)."""

import json
import unittest
from datetime import datetime, timedelta, timezone

from src.comfyui_support_tools.shared.ai_disclosure_sidecar import (
    SIDECAR_SCHEMA,
    SIDECAR_SCHEMA_VERSION,
    AiGenerationInfo,
    build_disclosure_sidecar,
    serialize_disclosure_sidecar,
)

_JST = timezone(timedelta(hours=9))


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
    generated_at: datetime = datetime(2026, 1, 2, 3, 4, 5, 678000, tzinfo=timezone.utc),
) -> AiGenerationInfo:
    return AiGenerationInfo(
        tool_name=tool_name,
        model_name=model_name,
        generated_at=generated_at,
        opt_in=opt_in,
    )


# {
# 責務: [ BuildDisclosureSidecarTest: build_disclosure_sidecarのopt-out、内容、個人情報、決定性を検証する ]
# フィールド: [ なし ]
# }
class BuildDisclosureSidecarTest(unittest.TestCase):
    # {
    # 責務: [ test_opt_out_creates_no_sidecar: opt-outでsidecarが作られないことを検証する ]
    # 処理: [ 1: opt-outの生成情報を作る, 2: build結果がNoneであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_opt_out_creates_no_sidecar(self) -> None:
        self.assertIsNone(build_disclosure_sidecar(_info(opt_in=False)))

    # {
    # 責務: [ test_opt_out_skips_validation: opt-outでは他の入力を検証せずNoneを返すことを検証する ]
    # 処理: [ 1: 不正なツール名のopt-out入力を作る, 2: build結果がNoneであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_opt_out_skips_validation(self) -> None:
        self.assertIsNone(build_disclosure_sidecar(_info(opt_in=False, tool_name="")))

    # {
    # 責務: [ test_opt_in_builds_expected_fields: opt-in時に各フィールドが期待どおりになることを検証する ]
    # 処理: [ 1: opt-inの生成情報からsidecarを作る, 2: schema・版数・AI生成フラグ・ツール名・モデル名・UTC日時を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_opt_in_builds_expected_fields(self) -> None:
        sidecar = build_disclosure_sidecar(_info())
        self.assertIsNotNone(sidecar)
        self.assertEqual(sidecar.schema, SIDECAR_SCHEMA)
        self.assertEqual(sidecar.schema_version, SIDECAR_SCHEMA_VERSION)
        self.assertTrue(sidecar.ai_generated)
        self.assertEqual(sidecar.generator_tool, "ComfyUI Support Tools")
        self.assertEqual(sidecar.model_name, "sample-model.safetensors")
        self.assertEqual(sidecar.generated_at_utc, "2026-01-02T03:04:05Z")

    # {
    # 責務: [ test_non_utc_time_is_converted_to_utc: タイムゾーン付き日時がUTCへ変換されることを検証する ]
    # 処理: [ 1: JST日時の生成情報からsidecarを作る, 2: UTCの秒単位文字列になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_utc_time_is_converted_to_utc(self) -> None:
        sidecar = build_disclosure_sidecar(
            _info(generated_at=datetime(2026, 1, 2, 12, 0, 0, tzinfo=_JST))
        )
        self.assertEqual(sidecar.generated_at_utc, "2026-01-02T03:00:00Z")

    # {
    # 責務: [ test_model_name_may_be_omitted: モデル名が未指定でもsidecarが作られることを検証する ]
    # 処理: [ 1: モデル名をNoneにした生成情報からsidecarを作る, 2: model_nameがNoneであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_model_name_may_be_omitted(self) -> None:
        sidecar = build_disclosure_sidecar(_info(model_name=None))
        self.assertIsNone(sidecar.model_name)

    # {
    # 責務: [ test_rejects_invalid_opt_in_type: opt-inが真偽値でない場合に拒否することを検証する ]
    # 処理: [ 1: 文字列のopt-inでbuildを呼ぶ, 2: ValueErrorが出ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_opt_in_type(self) -> None:
        with self.assertRaises(ValueError):
            build_disclosure_sidecar(_info(opt_in="yes"))

    # {
    # 責務: [ test_rejects_empty_tool_name: 空のツール名を拒否することを検証する ]
    # 処理: [ 1: 空白のみのツール名でbuildを呼ぶ, 2: ValueErrorが出ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_tool_name(self) -> None:
        with self.assertRaises(ValueError):
            build_disclosure_sidecar(_info(tool_name="   "))

    # {
    # 責務: [ test_rejects_naive_datetime: タイムゾーンの無い生成日時を拒否することを検証する ]
    # 処理: [ 1: タイムゾーン無しの日時でbuildを呼ぶ, 2: ValueErrorが出ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_naive_datetime(self) -> None:
        with self.assertRaises(ValueError):
            build_disclosure_sidecar(_info(generated_at=datetime(2026, 1, 2, 3, 4, 5)))

    # {
    # 責務: [ test_rejects_utc_overflow: UTCへ変換すると年の範囲を超える日時をValueErrorで拒否することを検証する ]
    # 処理: [ 1: 年1年・正のオフセットの生成日時でbuildを呼ぶ, 2: OverflowErrorではなくValueErrorが出ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_utc_overflow(self) -> None:
        with self.assertRaises(ValueError):
            build_disclosure_sidecar(
                _info(generated_at=datetime(1, 1, 1, 0, 0, tzinfo=timezone(timedelta(hours=9))))
            )

    # {
    # 責務: [ test_rejects_path_like_values: パスらしい文字を含むツール名・モデル名を拒否することを検証する ]
    # 処理: [ 1: Windowsパス・Unixホーム・ドライブ文字の各値でbuildを呼ぶ, 2: どれもValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_path_like_values(self) -> None:
        for value in (
            "C:\\Users\\alice\\models\\m.safetensors",
            "/home/alice/models/m.safetensors",
            "~alice/m",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_disclosure_sidecar(_info(model_name=value))
                with self.assertRaises(ValueError):
                    build_disclosure_sidecar(_info(tool_name=value))

    # {
    # 責務: [ test_sidecar_contains_no_personal_data: 出力JSONに入力に無いユーザー名・パスが含まれないことを検証する ]
    # 処理: [ 1: 有効な名称の異なる入力を複数作る, 2: 各出力JSONに個人情報語・パス区切りが無いことを確認する, 3: 文字列値にパスらしい記号が無いことを確認する, 4: キーが固定の集合だけであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_sidecar_contains_no_personal_data(self) -> None:
        inputs = (
            _info(),
            _info(tool_name="Tool Name", model_name=None),
            _info(tool_name="another-tool", model_name="org-model.safetensors"),
        )
        for info in inputs:
            text = serialize_disclosure_sidecar(build_disclosure_sidecar(info))
            for forbidden in ("Users", "home", "alice", "\\", "/"):
                with self.subTest(forbidden=forbidden, tool_name=info.tool_name):
                    self.assertNotIn(forbidden, text)
            data = json.loads(text)
            # 生成時刻（時:分:秒）は記号を含むため、名称フィールドだけを検査する
            for key in ("generator_tool", "model_name"):
                value = data[key]
                if value is None:
                    continue
                for forbidden in ("\\", "/", ":", "~"):
                    with self.subTest(key=key, forbidden=forbidden):
                        self.assertNotIn(forbidden, value)
            self.assertEqual(
                set(data.keys()),
                {
                    "schema",
                    "schema_version",
                    "ai_generated",
                    "generator_tool",
                    "model_name",
                    "generated_at_utc",
                },
            )

    # {
    # 責務: [ test_same_input_gives_same_output: 同じ入力から毎回同じsidecarと同じJSONが得られることを検証する ]
    # 処理: [ 1: 同じ生成情報から2回sidecarを作る, 2: 内容とJSON文字列が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output(self) -> None:
        first = build_disclosure_sidecar(_info())
        second = build_disclosure_sidecar(_info())
        self.assertEqual(first, second)
        self.assertEqual(
            serialize_disclosure_sidecar(first),
            serialize_disclosure_sidecar(second),
        )


if __name__ == "__main__":
    unittest.main()
