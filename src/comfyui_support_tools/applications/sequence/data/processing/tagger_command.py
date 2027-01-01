"""GUI-independent Tagger HTTP command for local sequence steps."""

from __future__ import annotations

import base64
from dataclasses import asdict
from io import BytesIO
import ipaddress
import json
from pathlib import Path
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from PIL import Image

from comfyui_support_tools.applications.sequence.data.processing.tagger_result_writer import (
    TaggerResultWriter,
)
from comfyui_support_tools.shared.contracts.tagger_backend import resolve_backend
from comfyui_support_tools.shared.python_tls import create_certifi_context
from comfyui_support_tools.shared.tag_result_normalizer import parse_tag_result

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_TIMEOUT = 600


# {
# 責務: [ _NoRedirect: HTTPリダイレクトを追従しないハンドラを表す ]
# フィールド: []
# 処理: [ 1: リダイレクト要求を受けたら追従せず止める ]
# }
class _NoRedirect(HTTPRedirectHandler):
    # {
    # 責務: [ redirect_request: リダイレクト要求を追従せずNoneを返す ]
    # 処理: [ 1: 受け取ったリダイレクト要求を破棄する, 2: Noneを返して標準のリダイレクト処理を止める ]
    # 引数: [ req: 元の要求, fp: 応答本体, code: HTTPステータス, msg: ステータスメッセージ, headers: 応答ヘッダ, newurl: 転送先URL ]
    # 戻り値: [ None: 追従しないことを示す値 ]
    # }
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# {
# 責務: [ TaggerCommand: ローカルのTagger HTTP APIへ画像を送り、タグ結果と指定された出力を返すコマンドを表す ]
# フィールド: [ _result_writer: テキストとメタデータを書き出す書き出し器, _timeout: 既定のtimeout秒, _opener: プロキシなし・リダイレクト非追従・certifi TLSのHTTP opener ]
# 処理: [ 1: 入力値を検証する, 2: 画像を読み込み検証する, 3: Taggerへ送信して結果を解析する, 4: 指定があればテキストとメタデータを書き出す, 5: タグ・キャプション等の結果を返す ]
# }
class TaggerCommand:
    """Send one image to a compatible Tagger service running on this machine."""

    # {
    # 責務: [ __init__: ローカルのTagger通信クライアントを既定timeoutとTLS設定で準備する ]
    # 処理: [ 1: 書き出し器を作る, 2: timeoutを検証して保持する, 3: プロキシなし・リダイレクト非追従・certifi TLSのopenerを作る ]
    # 引数: [ timeout: 要求timeout秒 ]
    # 戻り値: []
    # エラー: [ ValueError: timeoutが0以下、または上限超過の時 ]
    # }
    def __init__(self, timeout: float = 60.0) -> None:
        self._result_writer = TaggerResultWriter()
        self._validate_timeout(timeout)
        self._timeout = timeout
        self._opener = build_opener(
            ProxyHandler({}),
            _NoRedirect(),
            HTTPSHandler(context=create_certifi_context()),
        )

    # {
    # 責務: [ __call__: 画像のタグ付けを実行し、結果と指定された出力のパスを返す ]
    # 処理: [ 1: image・model・backendを検証する, 2: urlをlocalhostまたはloopbackのURLとして検証する, 3: threshold・character_threshold・timeoutを検証する, 4: txt_output・metadata_outputのパスを検証する, 5: 画像を読み込み検証する, 6: Taggerへ送信する, 7: 応答を解析して正規化する, 8: タグ文字列と結果mappingを組み立てる, 9: 出力先が同一でないか確認する, 10: 指定があればテキストとメタデータを書き出す, 11: 結果を返す ]
    # 引数: [ inputs: image・model・backend・url・threshold・character_threshold・timeout・txt_output・metadata_outputを含む入力値, _context: 文脈（未使用） ]
    # 戻り値: [ outputs: backend・model・tags・tag_text・caption・caption_text・rating・metadata・resultを含むmapping、書き出した場合はtxt_path・metadata_pathを追加 ]
    # 副作用: [ 指定されたtxt_output・metadata_outputのファイルを新規作成または置き換える ]
    # エラー: [ ValueError: 入力値・画像・出力先が不正な時, RuntimeError: Taggerへの通信や応答が不正な時 ]
    # }
    def __call__(self, inputs: Mapping[str, Any], _context: Mapping[str, Any]) -> Mapping[str, Any]:
        image_path = self._required_text(inputs, "image")
        model = self._required_text(inputs, "model")
        backend_id = inputs.get("backend", "auto_http")
        url = self._validate_url(inputs.get("url"), backend_id)
        threshold = self._threshold(inputs.get("threshold", 0.35), "threshold")
        character_threshold = self._threshold(
            inputs.get("character_threshold", 0.85), "character_threshold"
        )
        timeout = inputs.get("timeout", self._timeout)
        self._validate_timeout(timeout)
        txt_value = inputs.get("txt_output")
        metadata_value = inputs.get("metadata_output")
        txt_output = (
            self._result_writer.validate_path(txt_value, "txt_output")
            if txt_value is not None
            else None
        )
        metadata_output = (
            self._result_writer.validate_path(metadata_value, "metadata_output")
            if metadata_value is not None
            else None
        )
        image = self._read_image(Path(image_path))
        backend = resolve_backend(backend_id, url)
        payload = {
            "image": base64.b64encode(image).decode("ascii"),
            "model": model,
            "threshold": threshold,
        }
        if backend.supports_character_threshold:
            payload["character_threshold"] = character_threshold
        raw_result = self._post_json(url, payload, timeout)
        result = parse_tag_result(
            raw_result, threshold, character_threshold, backend.id, url, model
        )
        normalized = self._normalized_mapping(result)
        tags = (
            *result.content_tags,
            *result.character_tags,
            *result.copyright_tags,
        )
        tag_text = ", ".join(tags)
        if (
            txt_output is not None
            and metadata_output is not None
            and txt_output.resolve(strict=False) == metadata_output.resolve(strict=False)
        ):
            raise ValueError("txt_output and metadata_output must be different paths")
        outputs = {
            "backend": result.backend,
            "model": result.model,
            "tags": list(tags),
            "tag_text": tag_text,
            "caption": result.caption,
            "caption_text": result.caption or tag_text,
            "rating": result.rating,
            "metadata": normalized,
            "result": normalized,
        }

        if txt_output is not None:
            self._result_writer.write_text(txt_output, tag_text)
            outputs["txt_path"] = str(txt_output)
        if metadata_output is not None:
            self._result_writer.write_metadata(metadata_output, normalized)
            outputs["metadata_path"] = str(metadata_output)
        return outputs

    # {
    # 責務: [ _required_text: 必須の非空文字列を入力値から取り出す ]
    # 処理: [ 1: 値を取り出す, 2: 文字列で空白以外を含むか確認する, 3: 前後の空白を除いて返す ]
    # 引数: [ inputs: 入力値の辞書, key: キー名 ]
    # 戻り値: [ text: 前後の空白を除いた文字列 ]
    # エラー: [ ValueError: 値が非空文字列でない時 ]
    # }
    @staticmethod
    def _required_text(inputs: Mapping[str, Any], key: str) -> str:
        value = inputs.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be a non-empty string")
        return value.strip()

    # {
    # 責務: [ _threshold: 0以上1以下の閾値を検証して返す ]
    # 処理: [ 1: bool・非数値を除外する, 2: 0以上1以下か確認する, 3: floatにして返す ]
    # 引数: [ value: 閾値, name: 項目名（エラーメッセージ用） ]
    # 戻り値: [ threshold: 検証済みの閾値（float） ]
    # エラー: [ ValueError: 数値でない、または範囲外の時 ]
    # }
    @staticmethod
    def _threshold(value: Any, name: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
        return float(value)

    # {
    # 責務: [ _validate_timeout: timeoutが有効な秒数か検証する ]
    # 処理: [ 1: bool・非数値を除外する, 2: 0より大きく上限以下か確認する ]
    # 引数: [ value: 検証する秒数 ]
    # 戻り値: []
    # エラー: [ ValueError: 範囲外の時 ]
    # }
    @staticmethod
    def _validate_timeout(value: Any) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= MAX_TIMEOUT:
            raise ValueError(f"timeout must be between 0 and {MAX_TIMEOUT} seconds")

    # {
    # 責務: [ _validate_url: Taggerのendpoint URLがloopback向けの有効な形式か検証する ]
    # 処理: [ 1: 文字列か確認し前後の空白を除く, 2: URLを分解してホストとポートを取り出す, 3: スキーム・認証情報・クエリ・フラグメントを確認する, 4: ポート範囲を確認する, 5: backend_idに対応するbackendを解決して検証する, 6: 検証済みURLを返す ]
    # 引数: [ value: 入力されたURL, backend_id: 使用するbackend ID ]
    # 戻り値: [ endpoint: 検証済みのURL ]
    # エラー: [ ValueError: URLが不正、またはbackendが解決できない時 ]
    # }
    @staticmethod
    def _validate_url(value: Any, backend_id: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("url must be a local HTTP(S) Tagger endpoint URL")
        endpoint = value.strip()
        parsed = urlsplit(endpoint)
        try:
            port = parsed.port
            host = parsed.hostname or ""
            local_host = host.lower() == "localhost" or (
                bool(host) and ipaddress.ip_address(host).is_loopback
            )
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
        ):
            raise ValueError("Tagger URL must target localhost/loopback without credentials, query, or fragment")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("url contains an invalid port")
        resolve_backend(backend_id, endpoint)
        return endpoint

    # {
    # 責務: [ _read_image: 画像ファイルを検証し、条件を満たすバイト列を返す ]
    # 処理: [ 1: 絶対パスの通常ファイルか確認する, 2: 読込前のサイズと更新時刻を記録する, 3: 上限内のバイト列を読む, 4: 読込前後で変化していないか確認する, 5: 画像を開いてピクセル数・フレーム数・整合性を確認する, 6: バイト列を返す ]
    # 引数: [ path: 画像ファイルのPath ]
    # 戻り値: [ data: 検証済み画像のバイト列 ]
    # 副作用: [ 画像ファイルを読み込む（変更はしない） ]
    # エラー: [ ValueError: 画像が不正、大きすぎる、または読込中に変化した時 ]
    # }
    @staticmethod
    def _read_image(path: Path) -> bytes:
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise ValueError("image must be an existing absolute file, not a symbolic link")
        before = path.stat()
        if not 0 < before.st_size <= MAX_IMAGE_BYTES:
            raise ValueError("image must be between 1 byte and 20 MiB")
        with path.open("rb") as source:
            data = source.read(MAX_IMAGE_BYTES + 1)
        after = path.stat()
        if (
            len(data) != before.st_size
            or after.st_size != before.st_size
            or after.st_mtime_ns != before.st_mtime_ns
        ):
            raise ValueError("image changed while it was being read")
        try:
            with Image.open(BytesIO(data)) as image:
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise ValueError("image exceeds 40 megapixels")
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("animated or multi-frame images are not supported")
                image.verify()
        except (ValueError, OSError):
            raise ValueError("image is invalid, too large, or has multiple frames") from None
        return data

    # {
    # 責務: [ _post_json: Tagger APIへJSON要求を送り、解析済みの応答を返す ]
    # 処理: [ 1: payloadをJSONへ直列化する, 2: POSTの要求を作る, 3: リダイレクトを追従しないopenerで送る, 4: HTTPと通信のエラーを失敗に変換する, 5: サイズ上限を確認する, 6: 非標準の数値定数を拒否してJSONとして解析する, 7: 解析結果を返す ]
    # 引数: [ url: 送信先URL, payload: 送信する辞書, timeout: 通信timeout秒 ]
    # 戻り値: [ data: 解析したJSON値 ]
    # エラー: [ RuntimeError: 通信失敗、サイズ超過、JSON不正の時 ]
    # }
    def _post_json(self, url: str, payload: Mapping[str, Any], timeout: float) -> Any:
        request = Request(
            url,
            data=json.dumps(payload, allow_nan=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            code = error.code
            error.close()
            raise RuntimeError(f"Tagger API returned HTTP {code}; redirects are not followed") from None
        except (URLError, TimeoutError, OSError):
            raise RuntimeError("Could not reach Tagger API; check the URL and service") from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise RuntimeError("Tagger API response exceeds 1 MiB")
        try:
            return json.loads(raw.decode("utf-8"), parse_constant=self._reject_json_constant)
        except (UnicodeError, json.JSONDecodeError, ValueError):
            raise RuntimeError("Tagger API returned invalid JSON") from None

    # {
    # 責務: [ _reject_json_constant: JSONのNaNやInfinity等の非標準定数を拒否する ]
    # 処理: [ 1: 受け取った定数名で例外を発生させる ]
    # 引数: [ value: JSON定数名 ]
    # 戻り値: []
    # エラー: [ ValueError: 常に発生する（非標準定数のため） ]
    # }
    @staticmethod
    def _reject_json_constant(value: str) -> None:
        raise ValueError(f"Invalid JSON constant: {value}")

    # {
    # 責務: [ _normalized_mapping: 解析済み結果をJSON保存可能なdictへ変換する ]
    # 処理: [ 1: dataclassをdictへ変換する, 2: タグ系の並びをlistにする, 3: スコア系の並びをlistにする, 4: dictを返す ]
    # 引数: [ result: 解析済みのタグ結果 ]
    # 戻り値: [ values: 正規化したdict ]
    # }
    @staticmethod
    def _normalized_mapping(result: Any) -> dict[str, Any]:
        values = asdict(result)
        for key in ("content_tags", "character_tags", "copyright_tags"):
            values[key] = list(values[key])
        for key in ("content_scores", "character_scores", "rating_scores"):
            values[key] = list(values[key])
        return values
