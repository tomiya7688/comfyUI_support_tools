
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tabbed Tools GUI

各種ツールを Tkinter のタブでまとめて扱う単一ファイル版です。
flat_file_copy、random_image_creater、tag_deleter、start_webui、text_marger
などの主要処理をこのファイルに内包しています。

Stable Diffusion 本体、ffmpeg、7-Zip、Pillow、requests は別途必要です。
"""
from __future__ import annotations

import atexit
import base64
import contextlib
import io
import json
import os
import queue
import random
import re
import secrets
import signal
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from .backend.backend_runtime_profile import create_backend_runtime_profile
from .backend.generation_backend_catalog import ChoiceMap, GenerationModelRoots

try:
    import psutil
    _HAS_PSUTIL = True
except Exception:
    _HAS_PSUTIL = False

try:
    import requests
except Exception:
    requests = None


# =========================
# 共通部品
# =========================

APP_DIR = Path(__file__).resolve().parent.parent
USER_DATA_DIR = APP_DIR / "user_data"
USER_INPUT_DIR = USER_DATA_DIR / "input"
COMMON_CONFIG_DIR = USER_INPUT_DIR / "config" / "common"
USER_DATA_FILE = COMMON_CONFIG_DIR / "paths.json"
LEGACY_USER_DATA_FILE = USER_DATA_DIR / "paths.json"


# {
#   責務: [
#     _default_user_paths: 指定したアプリ配置場所に対する既定パスを構築する
#   ]
#   処理: [
#     1: アプリ配置場所をPathとして正規化する
#     2: 各機能の既定パスを構築して返す
#   ]
#   引数: [
#     app_dir: 既定値の起点。省略時は現在のAPP_DIRを使用する
#   ]
#   戻り値: [
#     user_paths: 設定キーと既定パスの対応
#   ]
# }
def _default_user_paths(app_dir=None):
    """Build portable defaults relative to the checked-out application folder."""
    app_dir = Path(APP_DIR if app_dir is None else app_dir)
    return {
        "sd_root": str(app_dir),
        "models_root": str(app_dir / "user_data" / "input" / "models"),
        "checkpoints": str(app_dir / "user_data" / "input" / "models" / "checkpoints"),
        "comfy_flows": str(app_dir / "user_data" / "input" / "models" / "flows"),
        "wildcards": str(app_dir / "wildcards"),
        "a1111_dir": str(app_dir / "external" / "stable-diffusion-webui"),
        "comfyui_dir": str(app_dir / "external" / "ComfyUI"),
        "pixai_tagger_dir": str(app_dir / "external" / "pixai_tagger" / "pixai-tagger-v0.9-demo"),
        "taggui_dir": str(app_dir / "external" / "taggui"),
        "taggui_exe": str(app_dir / "external" / "taggui-v1.34.0-windows" / "taggui.exe"),
        "webui_api_url": "http://127.0.0.1:7860",
        "comfyui_api_url": "http://127.0.0.1:8188",
        "pixai_api_url": "http://127.0.0.1:7861/pixai/v1/interrogate",
        "flat_copy_input_dir": "",
        "flat_copy_output_dir": "",
        "text_merger_folder": "",
        "screenshot_input_dir": "",
        "screenshot_output_dir": "",
        "zipper_input_dir": "",
        "zipper_output_dir": "",
        "seven_zip_exe": "",
        "images_to_webp_input_dir": "",
        "ffmpeg_input_file": "",
        "ffmpeg_output_file": "",
        "random_img2img_input_dir": "",
        "youtube_downloader_dir": str(app_dir / "external" / "youtubez_downloader"),
        "nuno_touka_dir": str(app_dir / "nuno" / "_touka"),
    }


# {
#   責務: [利用者設定のパスを既定値へ重ねて読み込む]
#   処理: [1: 既定値を作る, 2: user_dataのpaths.json（無ければ旧位置）を読む, 3: 読込失敗や非dictは空設定とする, 4: 旧キーinput_modelsをmodels_rootへ移す, 5: checkpointsとcomfy_flowsをmodels_root基準で補う]
#   引数: [なし]
#   戻り値: [dict: 解決済みのパス設定]
# }
def _load_user_paths():
    defaults = _default_user_paths()
    try:
        source_path = USER_DATA_FILE if USER_DATA_FILE.is_file() else LEGACY_USER_DATA_FILE
        with source_path.open("r", encoding="utf-8") as source:
            values = json.load(source)
        if not isinstance(values, dict):
            values = {}
    except (FileNotFoundError, OSError, ValueError):
        values = {}
    result = {**defaults, **values}
    if "models_root" not in values and "input_models" in values:
        result["models_root"] = values["input_models"]
    if "checkpoints" not in values:
        result["checkpoints"] = str(Path(result["models_root"]) / "checkpoints")
    if "comfy_flows" not in values:
        result["comfy_flows"] = str(Path(result["models_root"]) / "flows")
    return result


USER_PATHS = _load_user_paths()


# {
#   責務: [環境変数・設定値・既定値の順に従ってPathを解決する]
#   処理: [1: 環境変数があればそれを使う, 2: 無ければUSER_PATHSのkeyを使い、なければfallbackを使う, 3: ~を展開して絶対pathにする]
#   引数: [key: USER_PATHSの設定キー, environment_key: 上書き用の環境変数名, fallback: 既定のpath文字列]
#   戻り値: [Path: 解決後の絶対path]
# }
def _configured_path(key, environment_key, fallback):
    return Path(os.environ.get(environment_key, USER_PATHS.get(key, fallback))).expanduser().resolve()


SD_ROOT = _configured_path("sd_root", "KADOKA_TOOLS_SD_ROOT", str(APP_DIR))


# {
#   責務: [コマンドライン引数から--backendの指定を取り出す]
#   処理: [1: sys.argvを先頭から走査する, 2: '--backend X'と'--backend=X'の両形式を読む, 3: 小文字化と空白除去をする]
#   引数: [なし]
#   戻り値: [str: backend ID（指定が無ければ空文字）]
# }
def _backend_from_command_line():
    for index, value in enumerate(sys.argv):
        if value == "--backend" and index + 1 < len(sys.argv):
            return sys.argv[index + 1].strip().lower()
        if value.startswith("--backend="):
            return value.split("=", 1)[1].strip().lower()
    return ""


# {
#   責務: [--api-only指定の有無を判定する]
#   処理: [1: sys.argvに'--api-only'があるか確認する]
#   引数: [なし]
#   戻り値: [bool: 指定があればTrue]
# }
def _api_only_from_command_line():
    return any(value == "--api-only" for value in sys.argv)


_backend_environment = os.environ.get("KADOKA_TOOLS_BACKEND", "").strip().lower()
_backend_argument = _backend_from_command_line()
API_ONLY_MODE = _api_only_from_command_line() or os.environ.get("KADOKA_TOOLS_API_ONLY", "").strip() == "1"
BACKEND_SELECTION_REQUIRED = not (_backend_environment or _backend_argument)
A1111_DIR = _configured_path("a1111_dir", "KADOKA_TOOLS_A1111_DIR", str(SD_ROOT / "external" / "stable-diffusion-webui"))
COMFYUI_DIR = _configured_path("comfyui_dir", "KADOKA_TOOLS_COMFYUI_DIR", str(SD_ROOT / "external" / "ComfyUI"))
_runtime_profile = create_backend_runtime_profile(
    _backend_argument or _backend_environment,
    A1111_DIR,
    COMFYUI_DIR,
    os.environ.get("KADOKA_TOOLS_RUNTIME_DIR"),
)
RUNTIME_BACKEND = _runtime_profile.backend
RUNTIME_DIR = _runtime_profile.runtime_directory
BACKEND_DISPLAY_NAME = _runtime_profile.display_name
USER_INPUT_DIR = _configured_path("input_root", "KADOKA_TOOLS_INPUT_ROOT", str(USER_INPUT_DIR))
INPUT_MODELS_DIR = _configured_path("input_models", "KADOKA_TOOLS_INPUT_MODELS", str(USER_INPUT_DIR / "models"))
MODELS_DIR = _configured_path("models_root", "KADOKA_TOOLS_MODELS_ROOT", str(INPUT_MODELS_DIR))
LEGACY_MODELS_DIR = APP_DIR / "models"
CHECKPOINTS_DIR = _configured_path("checkpoints", "KADOKA_TOOLS_CHECKPOINTS_DIR", str(MODELS_DIR / "checkpoints"))
LEGACY_CHECKPOINTS_DIRS = (LEGACY_MODELS_DIR / "checkpoints", APP_DIR / "checkpoints")
COMFY_FLOWS_DIR = _configured_path("comfy_flows", "KADOKA_TOOLS_COMFY_FLOWS_DIR", str(MODELS_DIR / "flows"))
WILDCARDS_DIR = _configured_path("wildcards", "KADOKA_TOOLS_WILDCARDS_DIR", str(SD_ROOT / "wildcards"))
PIXAI_TAGGER_DIR = _configured_path("pixai_tagger_dir", "KADOKA_TOOLS_PIXAI_TAGGER_DIR", str(SD_ROOT / "external" / "pixai_tagger" / "pixai-tagger-v0.9-demo"))
TAGGUI_DIR = _configured_path("taggui_dir", "KADOKA_TOOLS_TAGGUI_DIR", str(SD_ROOT / "external" / "taggui"))
TAGGUI_PACKAGED_EXE = _configured_path("taggui_exe", "KADOKA_TOOLS_TAGGUI_EXE", str(SD_ROOT / "external" / "taggui-v1.34.0-windows" / "taggui.exe"))
YOUTUBE_DOWNLOADER_DIR = _configured_path("youtube_downloader_dir", "KADOKA_TOOLS_YOUTUBE_DOWNLOADER_DIR", r"I:\scripts\youtubez_downloader")
NUNO_TOUKA_DIR = _configured_path("nuno_touka_dir", "KADOKA_TOOLS_NUNO_TOUKA_DIR", r"K:\sd\nuno\_touka")
PIXAI_TAGGER_API_URL = str(USER_PATHS.get("pixai_api_url", "http://127.0.0.1:7861/pixai/v1/interrogate"))
PIXAI_TAGGER_MODEL = "deepghs/pixai-tagger-v0.9-onnx"


# {
#   責務: [Pillowを使用時だけ読み込む]
#   処理: [1: PIL.Imageをimportする, 2: 失敗時はRuntimeErrorへ変換する]
#   引数: [なし]
#   戻り値: [module: PIL.Image module]
#   エラー: [RuntimeError: Pillowを読み込めない場合]
#   補足: [WebUIの依存関係更新とDLLロックの競合を避けるため遅延importする]
# }
def _load_pillow_image():
    """WebUIの依存関係更新とDLLロックが競合しないよう、Pillowは使用時だけ読む。"""
    try:
        from PIL import Image as pillow_image
    except Exception as exc:
        raise RuntimeError("Pillow がインポートできません") from exc
    return pillow_image

MODEL_FILE_SUFFIXES = {".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".onnx"}


# {
#   責務: [候補一覧を大小文字を無視して重複排除する]
#   処理: [1: Noneを除く, 2: 文字列化して前後の空白を除く, 3: casefoldで重複を判定する, 4: 初出の順序を保つ]
#   引数: [values: 候補の反復可能オブジェクト]
#   戻り値: [list[str]: 重複を除いた候補]
# }
def _unique_choices(values):
    result = []
    seen = set()
    for value in values:
        if value is None:
            continue
        value = str(value).strip()
        key = value.casefold()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


# {
#   責務: [フォルダ以下のモデルfileを相対pathの一覧にする]
#   処理: [1: フォルダが無ければ空を返す, 2: rglobでfileを名前順に集める, 3: MODEL_FILE_SUFFIXESに一致するものだけ残す, 4: keep_suffix=Falseなら拡張子を除く]
#   引数: [root: 走査先のフォルダ, keep_suffix: 拡張子を残すか]
#   戻り値: [list[str]: POSIX形式の相対path]
#   補足: [走査中のOSErrorは空の結果として扱う]
# }
def _scan_model_files(root, *, keep_suffix=True):
    root = Path(root)
    if not root.is_dir():
        return []
    result = []
    try:
        paths = sorted(
            (path for path in root.rglob("*") if path.is_file()),
            key=lambda path: path.as_posix().casefold(),
        )
    except OSError:
        return result
    for path in paths:
        if path.suffix.lower() not in MODEL_FILE_SUFFIXES:
            continue
        relative = path.relative_to(root)
        if not keep_suffix:
            relative = relative.with_suffix("")
        result.append(relative.as_posix())
    return result


# {
#   責務: [フォルダ以下のworkflow JSONを相対pathの一覧にする]
#   処理: [1: フォルダが無ければ空を返す, 2: *.jsonを名前順に集める, 3: fileだけを残す]
#   引数: [root: 走査先のフォルダ]
#   戻り値: [list[str]: POSIX形式の相対path]
#   補足: [OSErrorは空の結果として扱う]
# }
def _scan_flow_files(root):
    root = Path(root)
    if not root.is_dir():
        return []
    try:
        return [path.relative_to(root).as_posix() for path in sorted(root.rglob("*.json"), key=lambda p: p.as_posix().casefold()) if path.is_file()]
    except OSError:
        return []


# {
#   責務: [指定workflowを設定フォルダ、次に旧位置の順で解決する]
#   処理: [1: 絶対pathならそのまま返す, 2: COMFY_FLOWS_DIRにあれば採用する, 3: 旧flowsフォルダにあれば採用する, 4: どちらも無ければ設定側のpathを返す]
#   引数: [flow_name: workflow名またはpath]
#   戻り値: [Path: 解決後のpath]
# }
def resolve_comfy_flow_path(flow_name):
    """Resolve a workflow from the configured root, then its legacy location."""
    path = Path(flow_name)
    if path.is_absolute():
        return path
    configured = COMFY_FLOWS_DIR / path
    if configured.is_file():
        return configured
    legacy = LEGACY_MODELS_DIR / "flows" / path
    return legacy if legacy.is_file() else configured


# {
#   責務: [flow_checkpoint_choices: 選択workflow内で指定された主モデル候補を返す]
#   処理: [1: 設定済みbackend catalogからworkflowモデル入力を取得する, 2: checkpointとUNet入力だけを順序保持で返す]
#   引数: [flow_name: 解決対象のworkflow名またはパス]
#   戻り値: [list[str]: workflowに記載されたcheckpointとUNet名]
# }
def flow_checkpoint_choices(flow_name):
    if not flow_name:
        return []
    path = resolve_comfy_flow_path(flow_name)
    try:
        fields = create_configured_generation_backend_catalog().workflow_model_inputs(path)
    except (OSError, ValueError, KeyError):
        return []
    return _unique_choices([
        str(field.get("value", "")).strip()
        for field in fields
        if field.get("id", "").rsplit(":", 1)[-1] in {"ckpt_name", "unet_name"}
        and str(field.get("value", "")).strip()
    ])


# {
#   責務: [base_model_choices: 選択中backendの主モデル候補をcatalogへ問い合わせる]
#   処理: [1: 選択中backendのGenerationBackendCatalogを生成する, 2: 候補mappingを渡して主モデル名を返す]
#   引数: [choices: checkpoint等を含む候補mapping]
#   戻り値: [list[str]: 選択中backendで主モデルとして利用可能な候補]
# }
def base_model_choices(choices):
    catalog = create_configured_generation_backend_catalog()
    return catalog.primary_model_choices(choices)


# {
#   責務: [image_to_image_profile: 選択backend用のImg2Img既定値を構成して返す]
#   処理: [共通パス設定とbackend設定をprofile factoryへ渡す]
#   引数: []
#   戻り値: [ImageToImageProfile: Img2Imgタブの既定値]
# }
def image_to_image_profile():
    from .backend.generation_backend_registry import create_generation_profile
    from .backend.generation_profile_inputs import GenerationProfileInputs

    return create_generation_profile(
        RUNTIME_BACKEND,
        "image_to_image",
        GenerationProfileInputs(
            a1111_api_url=str(USER_PATHS.get("webui_api_url", "http://127.0.0.1:7860")),
            comfyui_api_url=str(USER_PATHS.get("comfyui_api_url", "http://127.0.0.1:8188")),
            a1111_directory=A1111_DIR,
            runtime_directory=RUNTIME_DIR,
            date_folder="",
            pixai_tagger_url=PIXAI_TAGGER_API_URL,
        )
    )


# {
#   責務: [create_configured_image_generation_profile: 選択backend用のRandom Image既定値を構築する]
#   処理: [backend・API URL・実行先・日付フォルダをprofile factoryへ渡す]
#   引数: [date_folder: 生成画像の保存先に使う日付フォルダ名]
#   戻り値: [ImageGenerationProfile: 選択済みbackendの生成既定値]
# }
def create_configured_image_generation_profile(date_folder):
    from .backend.generation_backend_registry import create_generation_profile
    from .backend.generation_profile_inputs import GenerationProfileInputs

    return create_generation_profile(
        RUNTIME_BACKEND,
        "image_generation",
        GenerationProfileInputs(
            a1111_api_url=str(USER_PATHS.get("webui_api_url", "http://127.0.0.1:7860")),
            comfyui_api_url=str(USER_PATHS.get("comfyui_api_url", "http://127.0.0.1:8188")),
            a1111_directory=A1111_DIR,
            runtime_directory=RUNTIME_DIR,
            date_folder=date_folder,
            pixai_tagger_url=PIXAI_TAGGER_API_URL,
        )
    )


# {
#   責務: [create_configured_last_settings_store: 選択中backend用の設定保存storeを構築する]
#   処理: [実行時backendと注入された設定JSON pathをLastSettingsStoreへ渡す]
#   引数: [path: versioned設定documentの保存先]
#   戻り値: [LastSettingsStore: backend別設定を扱う純Python store]
# }
def create_configured_last_settings_store(path):
    from .widgets.last_settings_store import LastSettingsStore

    return LastSettingsStore(RUNTIME_BACKEND, path)


# {
#   責務: [create_configured_image_generation_backend: 選択済みbackendの画像生成adapterを生成する]
#   処理: [実行時backend設定とHTTP接続関数をbackend factoryへ渡す]
#   引数: [api_url: 生成API URL, timeout: API timeout秒]
#   戻り値: [ImageGenerationBackend: 選択済みbackend adapter]
#   エラー: [RuntimeError: requestsが利用できない場合]
# }
def create_configured_image_generation_backend(api_url, timeout):
    if requests is None:
        raise RuntimeError("requests がインストールされていません")

    from .backend.image_generation_backend_factory import create_image_generation_backend

    return create_image_generation_backend(
        RUNTIME_BACKEND,
        api_url,
        timeout,
        request_post=requests.post,
    )


# {
#   責務: [create_configured_generation_backend_catalog: 選択済みbackendの生成候補catalogを生成する]
#   処理: [実行時backend設定をgeneration catalog factoryへ渡して共通契約を返す]
#   引数: []
#   戻り値: [GenerationBackendCatalog: 選択済みbackendの候補取得・capability契約]
# }
def create_configured_generation_backend_catalog():
    from .backend.generation_backend_catalog_factory import create_generation_backend_catalog

    return create_generation_backend_catalog(RUNTIME_BACKEND)


# {
#   責務: [create_configured_backend_launch_spec: 選択済みbackendのローカル起動設定を構築する]
#   処理: [実行時backend, API URL, checkpoint directory, shared models directoryを起動設定factoryへ渡す]
#   引数: []
#   戻り値: [BackendLaunchSpec: 起動script・health URL・port・flags]
# }
def create_configured_backend_launch_spec():
    from .backend.backend_launch_spec import create_backend_launch_spec

    return create_backend_launch_spec(
        RUNTIME_BACKEND,
        str(USER_PATHS.get("webui_api_url", "http://127.0.0.1:7860")),
        str(USER_PATHS.get("comfyui_api_url", "http://127.0.0.1:8188")),
        CHECKPOINTS_DIR,
        MODELS_DIR,
    )


# {
#   責務: [configured_backend_api_health_checks: API疎通確認に使う全generation backend URLを返す]
#   処理: [1: A1111とComfyUIの起動specを構築する, 2: 表示名とbackend固有health URLを返す]
#   引数: []
#   戻り値: [list[tuple[str, str]]: API表示名と疎通確認URLの組]
# }
def configured_backend_api_health_checks():
    from .backend.backend_launch_spec import create_backend_api_health_checks

    return create_backend_api_health_checks(
        str(USER_PATHS.get("webui_api_url", "http://127.0.0.1:7860")),
        str(USER_PATHS.get("comfyui_api_url", "http://127.0.0.1:8188")),
        CHECKPOINTS_DIR,
        MODELS_DIR,
    )


# {
#   責務: [configured_backend_runtime_directory: 指定backendの外部runtime配置を解決する]
#   処理: [1: 共通runtime profileへbackend IDを渡す, 2: 解決されたruntime directoryを返す]
#   引数: [backend: 起動するbackend ID]
#   戻り値: [Path: backend runtimeのroot directory]
#   エラー: [ValueError: 未対応backendが指定された場合]
# }
def configured_backend_runtime_directory(backend):
    try:
        profile = create_backend_runtime_profile(
            backend,
            A1111_DIR,
            COMFYUI_DIR,
            fallback_backend=None,
        )
        return profile.runtime_directory
    except ValueError as error:
        raise ValueError(f"未対応のバックエンドです: {backend}") from error


# {
#   責務: [_local_backend_choices: 選択中backend catalogからローカル候補を取得する]
#   処理: [1: 共通パス設定をGenerationModelRoots contractへまとめる, 2: 選択中catalogへ走査関数とともに渡す]
#   引数: []
#   戻り値: [ChoiceMap: 選択中backendのローカル生成候補]
# }
def _local_backend_choices():
    catalog = create_configured_generation_backend_catalog()
    roots = GenerationModelRoots(
        checkpoints=CHECKPOINTS_DIR,
        legacy_checkpoints=LEGACY_CHECKPOINTS_DIRS,
        models=MODELS_DIR,
        legacy_models=LEGACY_MODELS_DIR,
        runtime=RUNTIME_DIR,
        a1111_runtime=A1111_DIR,
        comfy_flows=COMFY_FLOWS_DIR,
    )
    return catalog.local_choices(roots, _scan_model_files, _scan_flow_files, _unique_choices)


# {
#   責務: [load_backend_choices: 現在のgeneration catalogから共通候補一覧を返す]
#   処理: [ローカル候補を取得し, 必要ならAPI候補と警告を統合する]
#   引数: [api_url: API候補の取得先, query_api: 起動中APIを問い合わせるか]
#   戻り値: [tuple[ChoiceMap, list[str]]: 統合候補とAPI取得時の警告]
# }
def load_backend_choices(api_url: str = "", query_api: bool = False) -> tuple[ChoiceMap, list[str]]:
    """ローカルのモデル候補に、起動中APIの正確な登録名を統合する。"""
    local = _local_backend_choices()
    api_choices = {"checkpoints": [], "unets": [], "loras": [], "vaes": [], "upscalers": [], "samplers": [], "flows": []}
    warnings = []
    if query_api:
        if requests is None:
            warnings.append("requests が未インストールのためAPI候補を取得できません")
        else:
            base_url = api_url.strip().rstrip("/")
            if not base_url:
                warnings.append("API URLが空です")
            else:
                catalog = create_configured_generation_backend_catalog()
                queried_choices, query_warnings = catalog.query_choices(base_url, requests.get)
                for key in ("checkpoints", "unets", "loras", "vaes", "upscalers", "samplers"):
                    api_choices[key].extend(queried_choices[key])
                warnings.extend(query_warnings)

    merged = {
        key: _unique_choices(api_choices[key] + local[key])
        for key in ("checkpoints", "unets", "loras", "vaes", "upscalers", "samplers", "flows")
    }
    return merged, warnings


# {
#   責務: [Tagger応答からtag一覧を取り出す]
#   処理: [1: caption・tagsの候補keyを順に確認する, 2: 文字列はカンマ区切り、listは文字列化、dictはtagのキーまたは値を取る, 3: どれにも当たらなければ例外にする]
#   引数: [result: Tagger応答（dict・str・list）]
#   戻り値: [list[str]: 空白を除いたtag]
#   エラー: [RuntimeError: 未対応の応答形式の場合]
# }
def extract_tagger_tags(result):
    caption = result.get("caption", result) if isinstance(result, dict) else result
    if isinstance(caption, str):
        return [tag.strip() for tag in caption.split(",") if tag.strip()]
    if isinstance(caption, list):
        return [str(tag).strip() for tag in caption if str(tag).strip()]
    if isinstance(caption, dict):
        tag_data = caption.get("tag", caption)
        if isinstance(tag_data, str):
            return [tag.strip() for tag in tag_data.split(",") if tag.strip()]
        if isinstance(tag_data, dict):
            return [str(tag).strip() for tag in tag_data if str(tag).strip()]
    if isinstance(result, dict):
        tag_data = result.get("tags", {}).get("tag", {})
        if isinstance(tag_data, dict):
            return [str(tag).strip() for tag in tag_data if str(tag).strip()]
    raise RuntimeError(f"未対応のTagger応答形式です: {str(result)[:300]}")




# {
#   責務: [関数をdaemon threadで実行し、例外をlogboxへ出す]
#   処理: [1: 内部のrunnerでfuncを実行する, 2: 例外はlogboxへ出し、それも失敗したらprintへ出す, 3: daemon threadを開始する]
#   引数: [logbox: log()を持つ出力先, func: 実行する関数, args: funcへ渡す位置引数, kwargs: funcへ渡すキーワード引数]
#   戻り値: [None]
#   副作用: [threadを開始する]
# }
def _safe_thread(logbox, func, *args, **kwargs):
    # {
    #   責務: [_safe_threadで実行される本体のラッパー]
    #   処理: [1: funcを呼ぶ, 2: 例外をlogboxへ出す]
    #   引数: [なし]
    #   戻り値: [None]
    # }
    def runner():
        try:
            func(*args, **kwargs)
        except Exception as exc:
            try:
                logbox.log(f'❌ エラー発生: {type(exc).__name__}: {exc}')
            except Exception:
                print(f'ERROR: {type(exc).__name__}: {exc}')
    import threading
    threading.Thread(target=runner, daemon=True).start()
