"""Random Imageのoptional機能の有効/無効を、共通のFeatureOption解決で決める。"""

from __future__ import annotations

from collections.abc import Mapping

from comfyui_support_tools.shared.contracts.feature_option import (
    FeatureOption,
    resolve_feature_options,
)

# optional機能のID -> 保存済み設定(フラットなpresetキー)。既存presetのキーは変えない。
OPTIONAL_FEATURE_KEYS = {
    "random_image.nsfw_mosaic": "enable_nsfw_mosaic",
    "random_image.prompt_correction": "enable_prompt_correction",
    "random_image.failure_isolation": "enable_failure_isolation",
}


# {
#   責務: [resolve_random_image_options: 保存済み設定・アプリ単位・実行単位の上書きから、optional機能の有効/無効を決める]
#   処理: [1: 機能ごとにFeatureOptionを作る, 2: アプリ単位と実行単位の上書きがあれば渡す, 3: resolve_feature_optionsで1つのmappingへ解決する]
#   引数: [values: 保存済み設定のmapping, per_run: 実行単位の上書きmapping(空でもよい), application: アプリ単位の上書きmapping(空でもよい)]
#   戻り値: [dict[str, bool]: 機能IDから有効フラグへのmapping]
#   補足: [既定値は全てOFF。保存済みの値が無い機能はOFFになる。Tk変数は参照しない]
# }
def resolve_random_image_options(
    values: Mapping[str, object],
    per_run: Mapping[str, object] | None = None,
    application: Mapping[str, object] | None = None,
) -> dict[str, bool]:
    run_overrides = per_run or {}
    app_overrides = application or {}
    options = {}
    for feature_id, key in OPTIONAL_FEATURE_KEYS.items():
        saved = values.get(key)
        app_value = app_overrides.get(feature_id)
        run_value = run_overrides.get(feature_id)
        options[feature_id] = FeatureOption(
            feature_id=feature_id,
            default_enabled=False,
            global_value=bool(saved) if saved is not None else None,
            application_override=bool(app_value) if app_value is not None else None,
            per_run_override=bool(run_value) if run_value is not None else None,
        )
    return resolve_feature_options(options)
