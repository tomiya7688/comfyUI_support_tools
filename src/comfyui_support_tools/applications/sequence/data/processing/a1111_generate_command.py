"""GUI-independent txt2img command for the local WebUI 1111 API."""

from __future__ import annotations

import ipaddress
import math
from collections.abc import Callable, Mapping
from pathlib import Path
import uuid
from typing import Any
from urllib.parse import urlsplit

from scripts.backend.image_generation_backend_factory import create_image_generation_backend
from scripts.backend.text_to_image_request import TextToImageRequest

MAX_IMAGE_BYTES = 100 * 1024 * 1024
MAX_TIMEOUT = 3600


# {
# 責務: [ A1111GenerateCommand: WebUI 1111のtxt2imgで画像を1枚生成し保存先を返すコマンドを表す ]
# フィールド: [ _timeout: 既定の生成timeout秒, _request_post: HTTP POST関数（省略時はrequests.post） ]
# 処理: [ 1: timeoutを検証して保持する, 2: 入力値からtxt2img要求を組み立てて画像を生成し保存する ]
# }
class A1111GenerateCommand:
    """Generate one image with the existing backend adapter and expose its path."""

    # {
    # 責務: [ __init__: 既定timeoutとHTTP POST関数を設定する ]
    # 処理: [ 1: timeoutを検証する, 2: timeoutとrequest_postを保持する ]
    # 引数: [ timeout: 既定の生成timeout秒, request_post: HTTP POST関数（省略可） ]
    # 戻り値: []
    # }
    def __init__(
        self,
        timeout: float = 1800.0,
        request_post: Callable[..., Any] | None = None,
    ) -> None:
        self._validate_timeout(timeout)
        self._timeout = timeout
        self._request_post = request_post

    # {
    # 責務: [ __call__: 入力値を検証してWebUI 1111で画像を1枚生成し保存する ]
    # 処理: [ 1: promptを検証する, 2: api_urlをlocalhostまたはloopbackのHTTP(S)基底URLとして検証する, 3: timeoutを検証する, 4: txt2img要求の各値を検証して組み立てる, 5: 出力先ディレクトリを検証して作成する, 6: backendで画像を生成する, 7: 応答の有無と大きさを確認する, 8: 画像形式から拡張子を決めて保存する, 9: 保存結果を返す ]
    # 引数: [ inputs: prompt・api_url・timeout・output_dir等を含む入力値, _context: 文脈（未使用） ]
    # 戻り値: [ image: 保存した画像のパス文字列, prompt: 前後の空白を除いたprompt, backend: 固定値 a1111 ]
    # 副作用: [ output_dirを作成し、画像ファイルを新規作成する（既存は上書きしない） ]
    # エラー: [ ValueError: 入力値が不正な時, RuntimeError: 画像が返らない・大きすぎる・未対応形式の時 ]
    # }
    def __call__(self, inputs: Mapping[str, Any], _context: Mapping[str, Any]) -> Mapping[str, Any]:
        prompt = self._required_text(inputs, "prompt")
        api_url = self._validate_api_url(inputs.get("api_url", "http://127.0.0.1:7860"))
        timeout = inputs.get("timeout", self._timeout)
        self._validate_timeout(timeout)
        request = self._generation_request(inputs, prompt)
        output_dir = self._output_directory(inputs.get("output_dir"))
        backend = create_image_generation_backend(
            "a1111",
            f"{api_url}/sdapi/v1/txt2img",
            math.ceil(timeout),
            request_post=self._post_function(),
        )
        image_data = backend.generate(request)
        if image_data is None:
            raise RuntimeError("WebUI 1111 did not return a generated image")
        if len(image_data) > MAX_IMAGE_BYTES:
            raise RuntimeError("WebUI 1111 image response exceeds 100 MiB")
        extension = self._image_extension(image_data)
        image_path = self._save_image(output_dir, extension, image_data)
        return {"image": str(image_path), "prompt": prompt, "backend": "a1111"}

    # {
    # 責務: [ _post_function: 生成要求に使うHTTP POST関数を返す ]
    # 処理: [ 1: 注入されたrequest_postがあればそれを返す, 2: なければrequestsを読み込んでrequests.postを返す ]
    # 引数: []
    # 戻り値: [ post: HTTP POST呼び出し可能オブジェクト ]
    # }
    def _post_function(self) -> Callable[..., Any]:
        if self._request_post is not None:
            return self._request_post
        import requests

        return requests.post

    # {
    # 責務: [ _generation_request: 入力値からtxt2img要求TextToImageRequestを組み立てる ]
    # 処理: [ 1: negative_promptとcheckpointを検証する, 2: sampler・use_model_vae・enable_hr・hr_upscalerを検証する, 3: 数値と整数の範囲を検証して要求を作る ]
    # 引数: [ inputs: 入力値の辞書, prompt: 検証済みのprompt ]
    # 戻り値: [ request: txt2img要求 ]
    # エラー: [ ValueError: 値の型や範囲が不正な時 ]
    # }
    @staticmethod
    def _generation_request(inputs: Mapping[str, Any], prompt: str) -> TextToImageRequest:
        negative = inputs.get("negative_prompt", "")
        if not isinstance(negative, str):
            raise ValueError("negative_prompt must be text")
        checkpoint = A1111GenerateCommand._required_text(inputs, "checkpoint")
        sampler = inputs.get("sampler", "Euler a")
        if not isinstance(sampler, str) or not sampler.strip():
            raise ValueError("sampler must be a non-empty string")
        use_model_vae = inputs.get("use_model_vae", True)
        if not isinstance(use_model_vae, bool):
            raise ValueError("use_model_vae must be a boolean")
        enable_hr = inputs.get("enable_hr", False)
        if not isinstance(enable_hr, bool):
            raise ValueError("enable_hr must be a boolean")
        hr_upscaler = inputs.get("hr_upscaler", "")
        if not isinstance(hr_upscaler, str):
            raise ValueError("hr_upscaler must be text")
        return TextToImageRequest(
            prompt=prompt,
            negative=negative,
            checkpoint=checkpoint,
            steps=A1111GenerateCommand._integer(inputs, "steps", 24, 1, 150),
            cfg=A1111GenerateCommand._number(inputs, "cfg", 6.5, 0, 50),
            sampler=sampler.strip(),
            width=A1111GenerateCommand._multiple_of_eight(inputs, "width", 512),
            height=A1111GenerateCommand._multiple_of_eight(inputs, "height", 512),
            use_model_vae=use_model_vae,
            save_images=False,
            enable_hr=enable_hr,
            hr_scale=A1111GenerateCommand._number(inputs, "hr_scale", 1.5, 1, 4),
            hr_upscaler=hr_upscaler.strip(),
            hr_second_pass_steps=A1111GenerateCommand._integer(inputs, "hr_second_pass_steps", 20, 0, 150),
            denoising_strength=A1111GenerateCommand._number(inputs, "denoising_strength", 0.7, 0, 1),
        )

    # {
    # 責務: [ _required_text: 必須の非空文字列を入力値から取り出す ]
    # 処理: [ 1: 値を取り出す, 2: 文字列で空白以外を含むか確認する, 3: 前後の空白を除いて返す ]
    # 引数: [ inputs: 入力値の辞書, name: キー名 ]
    # 戻り値: [ text: 前後の空白を除いた文字列 ]
    # エラー: [ ValueError: 値が非空文字列でない時 ]
    # }
    @staticmethod
    def _required_text(inputs: Mapping[str, Any], name: str) -> str:
        value = inputs.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
        return value.strip()

    # {
    # 責務: [ _integer: 範囲内の整数を入力値から取り出す ]
    # 処理: [ 1: 既定値付きで値を取り出す, 2: bool以外の整数で範囲内か確認する, 3: 整数を返す ]
    # 引数: [ inputs: 入力値の辞書, name: キー名, default: 省略時の値, minimum: 最小値, maximum: 最大値 ]
    # 戻り値: [ value: 検証済みの整数 ]
    # エラー: [ ValueError: 整数でない時、または範囲外の時 ]
    # }
    @staticmethod
    def _integer(inputs: Mapping[str, Any], name: str, default: int, minimum: int, maximum: int) -> int:
        value = inputs.get(name, default)
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
        return value

    # {
    # 責務: [ _number: 範囲内の有限な数値を入力値から取り出す ]
    # 処理: [ 1: 既定値付きで値を取り出す, 2: bool以外の有限な数値か確認する, 3: 範囲内か確認する, 4: floatにして返す ]
    # 引数: [ inputs: 入力値の辞書, name: キー名, default: 省略時の値, minimum: 最小値, maximum: 最大値 ]
    # 戻り値: [ value: 検証済みの数値（float） ]
    # エラー: [ ValueError: 数値でない、有限でない、範囲外の時 ]
    # }
    @staticmethod
    def _number(inputs: Mapping[str, Any], name: str, default: float, minimum: float, maximum: float) -> float:
        value = inputs.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number between {minimum} and {maximum}")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be a finite number between {minimum} and {maximum}")
        return float(value)

    # {
    # 責務: [ _multiple_of_eight: 64以上4096以下で8の倍数の整数を入力値から取り出す ]
    # 処理: [ 1: 64以上4096以下の整数として検証する, 2: 8の倍数か確認する, 3: 値を返す ]
    # 引数: [ inputs: 入力値の辞書, name: キー名, default: 省略時の値 ]
    # 戻り値: [ value: 検証済みの整数 ]
    # エラー: [ ValueError: 整数でない、範囲外、8の倍数でない時 ]
    # }
    @classmethod
    def _multiple_of_eight(cls, inputs: Mapping[str, Any], name: str, default: int) -> int:
        value = cls._integer(inputs, name, default, 64, 4096)
        if value % 8:
            raise ValueError(f"{name} must be a multiple of 8")
        return value

    # {
    # 責務: [ _validate_timeout: 生成timeoutが有効な秒数か検証する ]
    # 処理: [ 1: bool・非数値・有限でない値を除外する, 2: 0より大きく上限以下か確認する ]
    # 引数: [ value: 検証する秒数 ]
    # 戻り値: []
    # エラー: [ ValueError: 範囲外の時 ]
    # }
    @staticmethod
    def _validate_timeout(value: Any) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"timeout must be between 0 and {MAX_TIMEOUT} seconds")
        if not 0 < value <= MAX_TIMEOUT:
            raise ValueError(f"timeout must be between 0 and {MAX_TIMEOUT} seconds")

    # {
    # 責務: [ _validate_api_url: api_urlがlocalhostまたはloopbackのHTTP(S)基底URLか検証する ]
    # 処理: [ 1: 文字列か確認する, 2: URLを分解してホストとポートを取り出す, 3: スキーム・認証情報・クエリ・フラグメント・パスを確認する, 4: ポート範囲を確認する, 5: scheme://netlocを返す ]
    # 引数: [ value: 入力されたapi_url ]
    # 戻り値: [ base_url: 検証済みのscheme://netloc ]
    # エラー: [ ValueError: 不正なURLの時 ]
    # }
    @staticmethod
    def _validate_api_url(value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("WebUI 1111 api_url must be a localhost/loopback base URL")
        parsed = urlsplit(value.strip())
        try:
            host = parsed.hostname or ""
            local_host = host.lower() == "localhost" or (
                bool(host) and ipaddress.ip_address(host).is_loopback
            )
            port = parsed.port
        except ValueError:
            local_host = False
            port = None
        if (
            parsed.scheme not in {"http", "https"}
            or not local_host
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/", "/sdapi/v1/txt2img"}
        ):
            raise ValueError("WebUI 1111 api_url must be a localhost/loopback base URL")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("api_url contains an invalid port")
        return f"{parsed.scheme}://{parsed.netloc}"

    # {
    # 責務: [ _output_directory: 絶対パスの出力先ディレクトリを検証して作成する ]
    # 処理: [ 1: 空でない文字列か確認する, 2: 絶対パスでシンボリックリンクでないか確認する, 3: 親を含めてディレクトリを作成する, 4: ディレクトリであることを確認する ]
    # 引数: [ value: 入力された出力先 ]
    # 戻り値: [ directory: 出力先のPath ]
    # 副作用: [ 出力先ディレクトリを作成する ]
    # エラー: [ ValueError: 出力先が不正な時 ]
    # }
    @staticmethod
    def _output_directory(value: Any) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("output_dir must be an absolute directory")
        directory = Path(value)
        if not directory.is_absolute() or directory.is_symlink():
            raise ValueError("output_dir must be an absolute directory, not a symbolic link")
        directory.mkdir(parents=True, exist_ok=True)
        if not directory.is_dir():
            raise ValueError("output_dir must be a directory")
        return directory

    # {
    # 責務: [ _image_extension: 画像のバイト列の先頭から拡張子を決める ]
    # 処理: [ 1: 空でないbytesか確認する, 2: PNG・JPEG・WebPの先頭バイトで形式を判定する, 3: 対応する拡張子を返す ]
    # 引数: [ data: 画像のバイト列 ]
    # 戻り値: [ extension: .png・.jpg・.webpのいずれか ]
    # エラー: [ RuntimeError: 空または未対応の形式の時 ]
    # }
    @staticmethod
    def _image_extension(data: bytes) -> str:
        if not isinstance(data, bytes) or not data:
            raise RuntimeError("WebUI 1111 returned an empty or invalid image")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if data.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return ".webp"
        raise RuntimeError("WebUI 1111 returned an unsupported image format")

    # {
    # 責務: [ _save_image: 画像を一意なファイル名で新規保存する ]
    # 処理: [ 1: a1111_とUUIDと拡張子から保存先を作る, 2: 排他的に新規作成して書き込む, 3: 保存先を返す ]
    # 引数: [ directory: 保存先ディレクトリ, extension: 拡張子, data: 画像のバイト列 ]
    # 戻り値: [ path: 保存したファイルのPath ]
    # 副作用: [ 新規の画像ファイルを作成する ]
    # エラー: [ OSError: 作成または書込みに失敗した時 ]
    # }
    @staticmethod
    def _save_image(directory: Path, extension: str, data: bytes) -> Path:
        destination = directory / f"a1111_{uuid.uuid4().hex}{extension}"
        with destination.open("xb") as output:
            output.write(data)
        return destination
