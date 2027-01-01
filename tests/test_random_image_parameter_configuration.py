import unittest
from types import SimpleNamespace

from scripts.tabs.random_image import RandomImageTab


# {
# 責務: [ _Value: テスト用の設定値を保持する単純なコンテナを表す ]
# フィールド: [ value: 保持する値 ]
# }
class _Value:
    # {
    # 責務: [ __init__: 設定値を保持する ]
    # 処理: [ 1: value を保持する ]
    # 引数: [ value: 保持する値 ]
    # 戻り値: [ ]
    # }
    def __init__(self, value):
        self.value = value

    # {
    # 責務: [ get: 保持している設定値を返す ]
    # 処理: [ 1: 保持している値を返す ]
    # 引数: [ ]
    # 戻り値: [ value: 保持している値 ]
    # }
    def get(self):
        return self.value


# {
# 責務: [ RandomImageParameterConfigurationTests: ランダム画像のパラメーター設定で、範囲と候補の仕様が GUI の値から組み立てられることを検証する ]
# フィールド: [ ]
# }
class RandomImageParameterConfigurationTests(unittest.TestCase):
    # {
    # 責務: [ test_builds_range_and_candidate_specs_from_gui_values: GUI の値から範囲と候補の仕様が組み立てられることを確認する ]
    # 処理: [ 1: GUI の設定値を用意する, 2: 仕様を組み立てる, 3: 範囲と候補の仕様を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_builds_range_and_candidate_specs_from_gui_values(self):
        tab = self._tab(
            cfg="4.5..8.0",
            steps_mode="range",
            steps_range="16..30",
            resolution_mode="candidate",
            resolution_candidates="512x768 | 768x1024",
            sampler_mode="candidate",
            sampler_candidates="Euler a|DPM++ 2M Karras",
        )
        self.assertEqual(RandomImageTab._generation_parameter_config(tab), {
            "cfg": {"mode": "range", "min": 4.5, "max": 8.0},
            "steps": {"mode": "range", "min": 16, "max": 30},
            "resolution": {"mode": "candidate", "values": [
                {"width": 512, "height": 768}, {"width": 768, "height": 1024},
            ]},
            "sampler": {"mode": "candidate", "values": ["Euler a", "DPM++ 2M Karras"]},
        })

    # {
    # 責務: [ test_fixed_choices_continue_to_use_existing_controls: 固定の選択肢が既存の操作部品をそのまま使うことを確認する ]
    # 処理: [ 1: 固定の選択肢を設定する, 2: 既存の部品が使われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_fixed_choices_continue_to_use_existing_controls(self):
        tab = self._tab()
        self.assertEqual(RandomImageTab._generation_parameter_config(tab), {
            "cfg": {"mode": "fixed", "value": 7.0},
            "steps": {"mode": "fixed", "value": 25},
            "resolution": {"mode": "fixed", "value": {"width": 960, "height": 1280}},
            "sampler": {"mode": "fixed", "value": "Euler a"},
        })

    # {
    # 責務: [ test_rejects_malformed_range_and_resolution_candidate: 不正な範囲と解像度の候補が拒否されることを確認する ]
    # 処理: [ 1: 不正な範囲と候補を指定する, 2: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_rejects_malformed_range_and_resolution_candidate(self):
        tab = self._tab(cfg="7..8..9")
        with self.assertRaisesRegex(ValueError, "CFGの範囲"):
            RandomImageTab._generation_parameter_config(tab)
        tab = self._tab(resolution_mode="candidate", resolution_candidates="512 by 768")
        with self.assertRaisesRegex(ValueError, "解像度候補の形式"):
            RandomImageTab._generation_parameter_config(tab)

    # {
    # 責務: [ _tab: テスト用の設定タブの模擬オブジェクトを組み立てる ]
    # 処理: [ 1: 設定値を模擬の変数に包む, 2: 名前空間として返す ]
    # 引数: [ cfg: CFG の値, steps_mode: ステップ数の方式, steps_range: ステップ数の範囲, resolution_mode: 解像度の方式, resolution_candidates: 解像度の候補, sampler_mode: サンプラーの方式, sampler_candidates: サンプラーの候補 ]
    # 戻り値: [ tab: 模擬の設定タブ ]
    # }
    @staticmethod
    def _tab(
        cfg="7", steps_mode="fixed", steps_range="", resolution_mode="fixed",
        resolution_candidates="", sampler_mode="fixed", sampler_candidates="",
    ):
        return SimpleNamespace(
            var_cfg_spec=_Value(cfg),
            var_steps_mode=_Value(steps_mode),
            var_steps_range=_Value(steps_range),
            var_steps=_Value(25),
            var_resolution_mode=_Value(resolution_mode),
            var_resolution_candidates=_Value(resolution_candidates),
            var_width=_Value(960),
            var_height=_Value(1280),
            var_sampler_mode=_Value(sampler_mode),
            var_sampler_candidates=_Value(sampler_candidates),
            var_sampler_index=_Value("Euler a"),
            _parse_range=RandomImageTab._parse_range,
        )


if __name__ == "__main__":
    unittest.main()
