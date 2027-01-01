"""GUI-independent txt2img command for a local ComfyUI API."""

from __future__ import annotations

import copy
import ipaddress
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)
import uuid

from comfyui_support_tools.shared.python_tls import create_certifi_context

MAX_WORKFLOW_BYTES = 10 * 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_IMAGE_BYTES = 100 * 1024 * 1024
MAX_TIMEOUT = 3600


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
# 責務: [ ComfyUIGenerateCommand: ComfyUIへworkflowを送信して先頭画像を保存し、保存先を返すコマンドを表す ]
# フィールド: [ _timeout: 既定のtimeout秒, _poll_interval: 履歴確認の間隔秒, _opener: プロキシなし・リダイレクト非追従・certifi TLSのHTTP opener ]
# 処理: [ 1: workflowを準備して入力値を適用する, 2: ComfyUIへ送信してprompt_idを得る, 3: 履歴から先頭画像の情報を待つ, 4: 画像を取得して保存する ]
# }
class ComfyUIGenerateCommand:
    """Submit an API-format workflow, save its first image, and expose its path."""

    # {
    #   責務: [__init__: proxyなしでComfyUI通信を行うopenerを初期化する]
    #   処理: [1: timeoutとpoll intervalを検証する, 2: certifi CA bundleを使うHTTPS openerを作成する]
    #   引数: [self: command instance, timeout: 実行timeout秒, poll_interval: polling間隔秒]
    #   戻り値: []
    # }
    def __init__(self, timeout: float = 1800.0, poll_interval: float = 0.5) -> None:
        self._validate_timeout(timeout)
        if isinstance(poll_interval, bool) or not isinstance(poll_interval, (int, float)) or poll_interval <= 0:
            raise ValueError("poll_interval must be greater than zero")
        self._timeout = timeout
        self._poll_interval = poll_interval
        self._opener = build_opener(
            ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=create_certifi_context())
        )

    # {
    # 責務: [ __call__: ComfyUIでworkflowを実行し先頭画像を1枚保存する ]
    # 処理: [ 1: workflowを読み込んで複製・検証する, 2: promptとnegative_promptを該当ノードへ適用する, 3: overridesを適用する, 4: api_urlとtimeoutを検証する, 5: 出力先を検証して作成する, 6: workflowを送信してprompt_idを得る, 7: 完了まで待って画像情報を得る, 8: 画像を取得する, 9: 画像を保存して結果を返す ]
    # 引数: [ inputs: workflow・workflow_path・prompt・negative_prompt・overrides・api_url・timeout・output_dirを含む入力値, _context: 文脈（未使用） ]
    # 戻り値: [ image: 保存した画像のパス文字列, prompt_id: ComfyUIのprompt ID, backend: 固定値 comfyui ]
    # 副作用: [ ComfyUIへHTTP要求を送り、出力先に画像ファイルを新規作成する ]
    # エラー: [ ValueError: 入力値やworkflowが不正な時, RuntimeError: ComfyUIのエラー・応答不正・画像取得失敗の時, TimeoutError: timeout内に完了しない時 ]
    # }
    def __call__(self, inputs: Mapping[str, Any], _context: Mapping[str, Any]) -> Mapping[str, Any]:
        workflow = self._workflow(inputs)
        prompt = self._required_text(inputs, "prompt")
        negative_prompt = inputs.get("negative_prompt", "")
        if not isinstance(negative_prompt, str):
            raise ValueError("negative_prompt must be text")
        self._apply_prompts(workflow, prompt, negative_prompt, inputs)
        self._apply_overrides(workflow, inputs.get("overrides", {}))
        api_url = self._validate_api_url(inputs.get("api_url", "http://127.0.0.1:8188"))
        timeout = inputs.get("timeout", self._timeout)
        self._validate_timeout(timeout)
        output_dir = self._output_directory(inputs.get("output_dir"))

        prompt_id = self._submit(api_url, workflow, timeout)
        image_info = self._wait_for_image(api_url, prompt_id, timeout)
        image_data = self._download_image(api_url, image_info, timeout)
        image_path = self._save_image(output_dir, image_info["filename"], prompt_id, image_data)
        return {"image": str(image_path), "prompt_id": prompt_id, "backend": "comfyui"}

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
    # 責務: [ _workflow: 入力値からAPI形式workflowを取得して複製し検証する ]
    # 処理: [ 1: workflow値がなければworkflow_pathからJSONを読み込む, 2: 絶対パス・非シンボリックリンク・サイズ上限を確認する, 3: UTF-8のJSONとして解析する, 4: 空でないmappingか確認する, 5: 深いコピーを作る, 6: 各ノードがclass_typeとinputsを持つか確認する, 7: コピーを返す ]
    # 引数: [ inputs: 入力値の辞書 ]
    # 戻り値: [ workflow: 検証済みの複製workflow ]
    # エラー: [ ValueError: 読込・形式・サイズが不正な時 ]
    # }
    @classmethod
    def _workflow(cls, inputs: Mapping[str, Any]) -> dict[str, Any]:
        value = inputs.get("workflow")
        if value is None:
            path_value = cls._required_text(inputs, "workflow_path")
            path = Path(path_value)
            if not path.is_absolute() or path.is_symlink() or not path.is_file():
                raise ValueError("workflow_path must be an existing absolute file, not a symbolic link")
            raw = path.read_bytes()
            if len(raw) > MAX_WORKFLOW_BYTES:
                raise ValueError("workflow file exceeds 10 MiB")
            try:
                value = json.loads(raw.decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError):
                raise ValueError("workflow file is not valid UTF-8 JSON") from None
        if not isinstance(value, Mapping) or not value:
            raise ValueError("workflow must be a non-empty ComfyUI API-format object")
        workflow = copy.deepcopy(dict(value))
        for node_id, node in workflow.items():
            if (
                not isinstance(node_id, str)
                or not isinstance(node, dict)
                or not isinstance(node.get("class_type"), str)
                or not isinstance(node.get("inputs"), dict)
            ):
                raise ValueError("workflow must contain API-format nodes with class_type and inputs")
        return workflow

    # {
    # 責務: [ _apply_prompts: 正・負のプロンプトを該当するCLIPTextEncodeノードへ書き込む ]
    # 処理: [ 1: text入力を持つCLIPTextEncodeノードを集める, 2: 正のノードIDを決める（指定がなければタイトルにnegativeを含まないもの）, 3: 負のノードIDを決める（指定がなければタイトルにnegativeを含むもの、無ければ正以外の先頭）, 4: 正のプロンプトを書き込む, 5: 負のプロンプトがあれば書き込む ]
    # 引数: [ workflow: 書き換え対象のworkflow, prompt: 正のプロンプト, negative_prompt: 負のプロンプト, inputs: prompt_node_ids等を含む入力値 ]
    # 戻り値: []
    # 副作用: [ workflow内のCLIPTextEncodeのtext入力を書き換える ]
    # エラー: [ ValueError: 指定されたノードIDが不正な時 ]
    # }
    @staticmethod
    def _apply_prompts(
        workflow: dict[str, Any],
        prompt: str,
        negative_prompt: str,
        inputs: Mapping[str, Any],
    ) -> None:
        clip_nodes = {
            node_id: node for node_id, node in workflow.items()
            if node["class_type"] == "CLIPTextEncode" and "text" in node["inputs"]
        }
        positive_ids = inputs.get("prompt_node_ids")
        negative_ids = inputs.get("negative_prompt_node_ids")
        if positive_ids is None:
            positive_ids = [
                node_id for node_id, node in clip_nodes.items()
                if "negative" not in str(node.get("_meta", {}).get("title", "")).lower()
            ]
        if negative_ids is None:
            negative_ids = [
                node_id for node_id, node in clip_nodes.items()
                if "negative" in str(node.get("_meta", {}).get("title", "")).lower()
            ]
            if not negative_ids:
                negative_ids = [node_id for node_id in clip_nodes if node_id not in positive_ids][0:1]
        ComfyUIGenerateCommand._assign_prompt_nodes(clip_nodes, positive_ids, prompt)
        if negative_prompt and negative_ids:
            ComfyUIGenerateCommand._assign_prompt_nodes(clip_nodes, negative_ids, negative_prompt)

    # {
    # 責務: [ _assign_prompt_nodes: 指定されたノードIDへプロンプトを書き込む ]
    # 処理: [ 1: IDが文字列の配列か確認する, 2: 空配列なら値の有無で成否を決める, 3: 各IDがCLIPTextEncodeのtext入力か確認する, 4: textへ値を書き込む ]
    # 引数: [ clip_nodes: CLIPTextEncodeノード群, node_ids: 対象ノードIDの配列, value: 書き込む文字列 ]
    # 戻り値: []
    # 副作用: [ clip_nodesの該当ノードのinputs.textを書き換える ]
    # エラー: [ ValueError: IDが不正、または対象が無いのに値がある時 ]
    # }
    @staticmethod
    def _assign_prompt_nodes(
        clip_nodes: Mapping[str, Any], node_ids: Any, value: str
    ) -> None:
        if not isinstance(node_ids, list) or not all(isinstance(item, str) for item in node_ids):
            raise ValueError("prompt_node_ids and negative_prompt_node_ids must be arrays of node IDs")
        if not node_ids:
            if value:
                raise ValueError("workflow has no matching CLIPTextEncode text input")
            return
        for node_id in node_ids:
            if node_id not in clip_nodes:
                raise ValueError(f"prompt node {node_id} is not a CLIPTextEncode text input")
            clip_nodes[node_id]["inputs"]["text"] = value

    # {
    # 責務: [ _apply_overrides: 指定されたノード入力値をworkflowへ上書きする ]
    # 処理: [ 1: overridesがmappingか確認する, 2: ノードIDと入力名が存在するか確認する, 3: 値を上書きする ]
    # 引数: [ workflow: 書き換え対象のworkflow, overrides: ノードIDから入力値mappingへの辞書 ]
    # 戻り値: []
    # 副作用: [ workflowの各ノードのinputsを書き換える ]
    # エラー: [ ValueError: 指定が不正、またはノードか入力名が存在しない時 ]
    # }
    @staticmethod
    def _apply_overrides(workflow: dict[str, Any], overrides: Any) -> None:
        if not isinstance(overrides, Mapping):
            raise ValueError("overrides must map node IDs to input mappings")
        for node_id, values in overrides.items():
            if node_id not in workflow or not isinstance(values, Mapping):
                raise ValueError(f"invalid workflow override for node {node_id}")
            for field, value in values.items():
                if field not in workflow[node_id]["inputs"]:
                    raise ValueError(f"workflow override input not found: {node_id}.{field}")
                workflow[node_id]["inputs"][field] = value

    # {
    # 責務: [ _output_directory: 絶対パスの出力先ディレクトリを検証して作成する ]
    # 処理: [ 1: 空でない文字列か確認する, 2: 絶対パスでシンボリックリンクでないか確認する, 3: 親を含めてディレクトリを作成する, 4: ディレクトリであることを確認する ]
    # 引数: [ value: 入力された出力先 ]
    # 戻り値: [ path: 出力先のPath ]
    # 副作用: [ 出力先ディレクトリを作成する ]
    # エラー: [ ValueError: 出力先が不正な時 ]
    # }
    @staticmethod
    def _output_directory(value: Any) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("output_dir must be an absolute directory")
        path = Path(value)
        if not path.is_absolute() or path.is_symlink():
            raise ValueError("output_dir must be an absolute directory, not a symbolic link")
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            raise ValueError("output_dir must be a directory")
        return path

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
    # 責務: [ _validate_api_url: api_urlがlocalhostまたはloopbackのHTTP(S)基底URLか検証する ]
    # 処理: [ 1: 文字列か確認する, 2: URLを分解してホストとポートを取り出す, 3: スキーム・認証情報・クエリ・フラグメント・パスを確認する, 4: ポート範囲を確認する, 5: scheme://netlocを返す ]
    # 引数: [ value: 入力されたapi_url ]
    # 戻り値: [ base_url: 検証済みのscheme://netloc ]
    # エラー: [ ValueError: 不正なURLの時 ]
    # }
    @staticmethod
    def _validate_api_url(value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("api_url must be a local ComfyUI HTTP(S) base URL")
        parsed = urlsplit(value.strip())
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
            or parsed.path not in {"", "/"}
        ):
            raise ValueError("ComfyUI api_url must be a localhost/loopback base URL without credentials or path")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("api_url contains an invalid port")
        return f"{parsed.scheme}://{parsed.netloc}"

    # {
    # 責務: [ _submit: workflowをComfyUIのpromptへ送信しprompt_idを得る ]
    # 処理: [ 1: /promptへPOSTで送信する, 2: 応答のprompt_idが非空文字列か確認する, 3: prompt_idを返す ]
    # 引数: [ base_url: ComfyUIの基底URL, workflow: 送信するAPI形式workflow, timeout: 通信timeout秒 ]
    # 戻り値: [ prompt_id: ComfyUIが採番したID ]
    # 副作用: [ ComfyUIへ生成ジョブを投入する ]
    # エラー: [ RuntimeError: prompt_idが無い時、または通信に失敗した時 ]
    # }
    def _submit(self, base_url: str, workflow: Mapping[str, Any], timeout: float) -> str:
        data = self._request_json(
            f"{base_url}/prompt", {"prompt": workflow}, timeout, method="POST"
        )
        prompt_id = data.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id.strip():
            raise RuntimeError("ComfyUI did not return a prompt_id")
        return prompt_id

    # {
    # 責務: [ _wait_for_image: 生成完了まで履歴を確認し、先頭画像の情報を返す ]
    # 処理: [ 1: 期限を計算する, 2: 期限内で履歴を取得する, 3: エラー状態なら失敗にする, 4: 出力の先頭画像のファイル名・サブフォルダ・種別を検証する, 5: 画像が無ければ間隔を空けて再確認する, 6: 期限切れならTimeoutErrorにする ]
    # 引数: [ base_url: ComfyUIの基底URL, prompt_id: 対象のprompt ID, timeout: 全体のtimeout秒 ]
    # 戻り値: [ image: filename・subfolder・typeを持つmapping ]
    # 副作用: [ ComfyUIへ履歴取得要求を繰り返し送り、poll_interval秒の間隔で待機する ]
    # エラー: [ RuntimeError: 生成エラーや画像メタデータ不正の時, TimeoutError: 期限内に完了しない時 ]
    # }
    def _wait_for_image(self, base_url: str, prompt_id: str, timeout: float) -> Mapping[str, str]:
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            history = self._request_json(f"{base_url}/history/{prompt_id}", None, min(timeout, 30))
            record = history.get(prompt_id)
            if isinstance(record, Mapping):
                status = record.get("status", {})
                if isinstance(status, Mapping) and status.get("status_str") == "error":
                    raise RuntimeError("ComfyUI reported a generation error")
                outputs = record.get("outputs", {})
                if isinstance(outputs, Mapping):
                    for output in outputs.values():
                        images = output.get("images", []) if isinstance(output, Mapping) else []
                        if images:
                            image = images[0]
                            if not isinstance(image, Mapping):
                                raise RuntimeError("ComfyUI returned invalid image metadata")
                            filename = image.get("filename")
                            subfolder = image.get("subfolder", "")
                            image_type = image.get("type", "output")
                            if not isinstance(filename, str) or Path(filename).name != filename:
                                raise RuntimeError("ComfyUI returned an unsafe image filename")
                            if not isinstance(subfolder, str) or not isinstance(image_type, str):
                                raise RuntimeError("ComfyUI returned invalid image metadata")
                            return {"filename": filename, "subfolder": subfolder, "type": image_type}
            time.sleep(min(self._poll_interval, max(0, deadline - time.monotonic())))
        raise TimeoutError(f"ComfyUI generation did not finish within {timeout} seconds")

    # {
    # 責務: [ _download_image: ComfyUIのviewエンドポイントから画像のバイト列を取得する ]
    # 処理: [ 1: 画像情報をクエリにする, 2: リダイレクトを追従しないopenerで取得する, 3: HTTPと通信のエラーを失敗に変換する, 4: 空または上限超過を確認する, 5: バイト列を返す ]
    # 引数: [ base_url: ComfyUIの基底URL, image: filename・subfolder・typeを持つmapping, timeout: 通信timeout秒 ]
    # 戻り値: [ data: 画像のバイト列 ]
    # エラー: [ RuntimeError: 取得失敗、空、または100 MiB超過の時 ]
    # }
    def _download_image(self, base_url: str, image: Mapping[str, str], timeout: float) -> bytes:
        query = urlencode(image)
        request = Request(f"{base_url}/view?{query}", headers={"Accept": "image/*"})
        try:
            with self._opener.open(request, timeout=min(timeout, 60)) as response:
                data = response.read(MAX_IMAGE_BYTES + 1)
        except HTTPError as error:
            code = error.code
            error.close()
            raise RuntimeError(f"ComfyUI image endpoint returned HTTP {code}; redirects are not followed") from None
        except (URLError, TimeoutError, OSError):
            raise RuntimeError("Could not retrieve generated image from ComfyUI") from None
        if not 0 < len(data) <= MAX_IMAGE_BYTES:
            raise RuntimeError("ComfyUI image response is empty or exceeds 100 MiB")
        return data

    # {
    # 責務: [ _request_json: ComfyUI APIへJSON要求を送り、JSON objectの応答を返す ]
    # 処理: [ 1: payloadがあればJSONへ直列化する, 2: 指定メソッドの要求を作る, 3: リダイレクトを追従しないopenerで送る, 4: HTTPと通信のエラーを失敗に変換する, 5: サイズ上限を確認する, 6: UTF-8のJSONとして解析しobjectか確認する, 7: 解析結果を返す ]
    # 引数: [ url: 送信先URL, payload: POST本文（GETの時はNone）, timeout: 通信timeout秒, method: HTTPメソッド ]
    # 戻り値: [ data: 解析したJSON object ]
    # エラー: [ RuntimeError: 通信失敗、サイズ超過、JSON不正の時 ]
    # }
    def _request_json(
        self, url: str, payload: Mapping[str, Any] | None, timeout: float, method: str = "GET"
    ) -> Mapping[str, Any]:
        body = None if payload is None else json.dumps(payload, allow_nan=False).encode("utf-8")
        request = Request(
            url,
            data=body,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method=method,
        )
        try:
            with self._opener.open(request, timeout=min(timeout, 60)) as response:
                raw = response.read(MAX_JSON_BYTES + 1)
        except HTTPError as error:
            code = error.code
            error.close()
            raise RuntimeError(f"ComfyUI API returned HTTP {code}; redirects are not followed") from None
        except (URLError, TimeoutError, OSError):
            raise RuntimeError("Could not reach ComfyUI API; check that it is running") from None
        if len(raw) > MAX_JSON_BYTES:
            raise RuntimeError("ComfyUI JSON response exceeds 4 MiB")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            raise RuntimeError("ComfyUI returned invalid JSON") from None
        if not isinstance(data, dict):
            raise RuntimeError("ComfyUI response must be a JSON object")
        return data

    # {
    # 責務: [ _save_image: 拡張子を検証して画像を新規ファイルとして保存する ]
    # 処理: [ 1: 拡張子を許可一覧で確認する, 2: prompt_idから安全な識別子を作る, 3: 元のファイル名と識別子から保存先を作る, 4: 排他的に新規作成して書き込む, 5: 同名がある時は一意な名前で書き込む, 6: 保存先を返す ]
    # 引数: [ directory: 保存先ディレクトリ, filename: ComfyUIのファイル名, prompt_id: prompt ID, data: 画像のバイト列 ]
    # 戻り値: [ path: 保存したファイルのPath ]
    # 副作用: [ 新規の画像ファイルを作成する ]
    # エラー: [ RuntimeError: 未対応の拡張子の時, OSError: 書込みに失敗した時 ]
    # }
    @staticmethod
    def _save_image(directory: Path, filename: str, prompt_id: str, data: bytes) -> Path:
        suffix = Path(filename).suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
            raise RuntimeError("ComfyUI returned an unsupported image extension")
        safe_id = "".join(char for char in prompt_id if char.isalnum() or char in "-_")[:80]
        destination = directory / f"{Path(filename).stem}_{safe_id or uuid.uuid4().hex}{suffix}"
        try:
            with destination.open("xb") as target:
                target.write(data)
        except FileExistsError:
            destination = directory / f"{Path(filename).stem}_{uuid.uuid4().hex}{suffix}"
            with destination.open("xb") as target:
                target.write(data)
        return destination
