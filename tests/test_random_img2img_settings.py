import unittest

from scripts.tabs.random_img2img import (
    FEATURE_ID,
    PRESET_KEYS,
    RandomImg2ImgTab,
    settings_from_preset,
)


# {
#   責務: [_FakeVar: Tk variableのgetだけを持つテスト用の代替値]
#   フィールド: [なし: 保持する値はinit引数の1つだけ]
#   処理: [get呼び出しで固定値を返し, set呼び出しで値を差し替える]
# }
class _FakeVar:
    # {
    #   責務: [__init__: テスト用variableの初期値を保持する]
    #   処理: [引数の値を内部に保存する]
    #   引数: [self: _FakeVar instance, value: 初期値]
    #   戻り値: []
    # }
    def __init__(self, value):
        self._value = value

    # {
    #   責務: [get: 保持している値を返す]
    #   処理: [内部値をそのまま返す]
    #   引数: [self: _FakeVar instance]
    #   戻り値: [object: 保持している値]
    # }
    def get(self):
        return self._value

    # {
    #   責務: [set: 保持している値を差し替える]
    #   処理: [内部値を新しい値で置き換える]
    #   引数: [self: _FakeVar instance, value: 新しい値]
    #   戻り値: []
    # }
    def set(self, value):
        self._value = value


# {
#   責務: [_FakeTab: Tk無しでRandomImg2ImgTabの設定メソッドを呼ぶためのテスト用tab]
#   フィールド: [なし: 設定variableは各テストがインスタンス属性として持つ]
#   処理: [実クラスのsettingsと_setting_variablesを借用し, 代替varを参照させる]
# }
class _FakeTab:
    settings = RandomImg2ImgTab.settings
    _setting_variables = RandomImg2ImgTab._setting_variables

    # {
    #   責務: [__init__: 全設定keyに対応するテスト用variableを作る]
    #   処理: [PRESET_KEYSとuse_taggerの各keyに代替varを割り当てる]
    #   引数: [self: _FakeTab instance, overrides: 初期値を上書きするmapping]
    #   戻り値: []
    # }
    def __init__(self, overrides=None):
        defaults = {key: f"{key}-value" for key in PRESET_KEYS}
        defaults["use_tagger"] = True
        defaults.update(overrides or {})
        for name, value in defaults.items():
            setattr(self, name, _FakeVar(value))


# {
#   責務: [RandomImg2ImgSettingsTests: Random Img2Img設定の変換と保存形式を検証する]
#   フィールド: [なし: 各テストが必要な入力を個別に作る]
#   処理: [GUI生成なしでsettings snapshot, preset読込の既定値, 平坦なpreset keyを検証する]
# }
class RandomImg2ImgSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_settings_uses_stable_feature_id_and_flat_keys: 設定が安定IDと平坦なpreset keyを持つことを検証する]
    #   処理: [_FakeTabから設定を作り, feature_idとvalues keyの一覧を比較する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_settings_uses_stable_feature_id_and_flat_keys(self):
        settings = _FakeTab().settings()

        self.assertEqual(settings.feature_id, "generation.random_img2img")
        self.assertEqual(FEATURE_ID, "generation.random_img2img")
        self.assertEqual(tuple(settings.values.keys()), (*PRESET_KEYS, "use_tagger"))
        self.assertFalse(any(isinstance(value, dict) for value in settings.values.values()))

    # {
    #   責務: [test_settings_snapshot_is_independent_of_later_variable_changes: 取得後のvariable変更がsnapshotへ影響しないことを検証する]
    #   処理: [設定を取得後にvariableを書き換え, 以前のsnapshotの値が保たれることを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_settings_snapshot_is_independent_of_later_variable_changes(self):
        tab = _FakeTab({"steps": "25"})
        snapshot = tab.settings()

        tab.steps.set("40")

        self.assertEqual(snapshot.values["steps"], "25")
        self.assertEqual(tab.settings().values["steps"], "40")

    # {
    #   責務: [test_to_dict_gives_legacy_flat_preset_mapping: 保存用dictが旧save_presetと同じ平坦mappingであることを検証する]
    #   処理: [to_dictのvaluesを取り出し, 旧_preset_valuesと同じkey集合と値の型を比較する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_to_dict_gives_legacy_flat_preset_mapping(self):
        values = _FakeTab({"use_tagger": False}).settings().to_dict()["values"]

        self.assertEqual(set(values), {*PRESET_KEYS, "use_tagger"})
        self.assertIs(values["use_tagger"], False)
        self.assertEqual(values["loops"], "loops-value")

    # {
    #   責務: [test_settings_from_preset_applies_saved_flat_values: 保存済みpresetの値が設定へ反映されることを検証する]
    #   処理: [全keyを持つpresetと現在値からsettings_from_presetを呼び, 保存値が優先されることを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_settings_from_preset_applies_saved_flat_values(self):
        current = _FakeTab().settings().values
        preset = {key: f"saved-{key}" for key in PRESET_KEYS}
        preset["use_tagger"] = False

        loaded = settings_from_preset(preset, current)

        self.assertEqual(loaded.values["steps"], "saved-steps")
        self.assertIs(loaded.values["use_tagger"], False)

    # {
    #   責務: [test_settings_from_preset_keeps_current_values_for_missing_keys: 欠けたpreset keyは現在値を残し, use_taggerは既定でTrueになることを検証する]
    #   処理: [一部keyだけのpresetを読み込み, 欠けたkeyの現在値とuse_taggerの既定値を確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_settings_from_preset_keeps_current_values_for_missing_keys(self):
        current = _FakeTab({"use_tagger": False, "cfg": "7.0"}).settings().values

        loaded = settings_from_preset({"steps": "30"}, current)

        self.assertEqual(loaded.values["steps"], "30")
        self.assertEqual(loaded.values["cfg"], "7.0")
        self.assertIs(loaded.values["use_tagger"], True)


if __name__ == "__main__":
    unittest.main()
