"""HTTP Tagger adapter used by the new Media Action.

It preserves the existing PixAI contract and the common /tagger/v1 contract.
No proxy discovery, redirects, server startup, Python runtime sharing or app imports.
"""
import base64
from io import BytesIO
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from PIL import Image

from comfyui_support_tools.shared.contracts.tagger_backend import resolve_backend
from comfyui_support_tools.shared.python_tls import create_certifi_context

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024


# {
# 責務: [ リダイレクトを追跡しないHTTPハンドラです ]
# フィールド: [ なし ]
# 処理: [ 1: redirect_requestでNoneを返し追跡を止める ]
# }
class NoRedirect(HTTPRedirectHandler):
    # {
    # 責務: [ リダイレクト要求を追跡せず拒否する ]
    # 処理: [ 1: Noneを返して追跡しない ]
    # 引数: [ req: 元の要求, fp: 応答本体, code: HTTPステータス, msg: 理由, headers: 応答ヘッダー, newurl: 転送先URL ]
    # 戻り値: [ None ]
    # }
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# {
# 責務: [ Media ActionからTagger APIへHTTPで問い合わせるクライアントです（プロキシ・リダイレクトを使わない） ]
# フィールド: [ _opener: プロキシ無効・リダイレクト無効・certifi信頼のHTTPオープナー ]
# 処理: [ 1: モデル一覧を取得し検証する, 2: 画像をbase64のJSONにして送りタグ結果を得る, 3: 上限を超える応答やサイズを拒否する ]
# }
class TaggerTransport:
    # {
    #   Responsibility: [__init__: Prepare a proxy-free Tagger client with the filtered CA bundle]
    #   Processing: [1: Build a direct opener, 2: Restrict HTTPS trust to certifi]
    #   Arguments: [self: TaggerTransport instance]
    #   Returns: []
    # }
    # {
    # 責務: [ 既定のプロキシ無効・リダイレクト禁止・certifi信頼のHTTPオープナーを作る ]
    # 処理: [ 1: プロキシ無効・NoRedirect・certifi付きHTTPSハンドラでオープナーを組み立てる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __init__(self):
        self._opener = build_opener(
            ProxyHandler({}),
            NoRedirect(),
            HTTPSHandler(context=create_certifi_context()),
        )

    # {
    # 責務: [ JSONのPOST/GETを行い、応答を上限付きで読む ]
    # 処理: [ 1: 必要ならJSONを作る, 2: 応答を1MiB上限で読む, 3: JSONとして解析する, 4: HTTP・接続・JSONの失敗を値エラーにする ]
    # 引数: [ url: 要求先URL, timeout: 秒数, payload: 送信する辞書（省略時はGET） ]
    # 戻り値: [ 解析済みのJSON値 ]
    # }
    def _json(self, url, timeout, payload=None):
        body = None if payload is None else json.dumps(payload, allow_nan=False).encode("utf-8")
        request = Request(url, data=body, headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self._opener.open(request, timeout=timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise ValueError("Tagger API応答が上限1 MiBを超えています")
                return json.loads(raw.decode("utf-8"))
        except HTTPError as exc:
            code = exc.code
            exc.close()
            raise ValueError(f"Tagger API: HTTP {code}（redirectは追跡しません）") from None
        except (URLError, TimeoutError, OSError):
            raise ValueError("Tagger APIへ接続できません / timeout。URLとサービスを確認してください") from None
        except (UnicodeError, json.JSONDecodeError):
            raise ValueError("Tagger APIのJSON応答が不正です") from None

    # {
    # 責務: [ Taggerのモデル一覧を取得し検証する ]
    # 処理: [ 1: backendとURLを解決する, 2: /interrogatorsへ問い合わせる, 3: モデル名の形式と件数を検証する, 4: 重複を除いて返す ]
    # 引数: [ settings: Tagger設定 ]
    # 戻り値: [ tuple[str]: モデル名の配列 ]
    # }
    def probe(self, settings):
        resolve_backend(settings.backend, settings.url)
        result = self._json(settings.url.rsplit("/", 1)[0] + "/interrogators", min(10, settings.timeout))
        models = result.get("models") if isinstance(result, dict) else result
        if (not isinstance(models, list) or not models or len(models) > 256
                or any(not isinstance(x, str) or not x.strip() or len(x) > 256
                       or any(ord(c) < 32 for c in x) for x in models)):
            raise ValueError("Taggerのモデル一覧が空または不正です")
        return tuple(dict.fromkeys(models))

    # {
    # 責務: [ 1枚の画像をTagger APIへ送りタグ結果を得る ]
    # 処理: [ 1: backendを解決する, 2: 画像のパス・サイズ・更新時刻を確認する, 3: 読み込み中の変化を検出する, 4: 画像の形式・画素数・フレーム数を検証する, 5: base64のJSONを作って送信する ]
    # 引数: [ item: 対象画像, settings: Tagger設定 ]
    # 戻り値: [ 解析済みのJSON値（APIの応答） ]
    # }
    def tag(self, item, settings):
        backend = resolve_backend(settings.backend, settings.url)
        path = Path(item.path)
        if item.kind != "image" or not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise ValueError("画像ファイルがありません / リンクは送信しません")
        stat = path.stat()
        if stat.st_size != item.size or stat.st_mtime_ns != item.modified_ns:
            raise ValueError("ファイルが変更されています。Browserを再読込してください")
        if not 0 < stat.st_size <= MAX_IMAGE_BYTES:
            raise ValueError("画像サイズは20 MiB以下にしてください")
        with path.open("rb") as source:
            data = source.read(MAX_IMAGE_BYTES + 1)
        after = path.stat()
        if len(data) != stat.st_size or after.st_mtime_ns != stat.st_mtime_ns or after.st_size != stat.st_size:
            raise ValueError("読込中にファイルが変更されました")
        try:
            with Image.open(BytesIO(data)) as image:
                if image.width * image.height > 40_000_000:
                    raise ValueError("40MPを超える画像は対象外です")
                if getattr(image, "n_frames", 1) > 1:
                    raise ValueError("複数フレーム画像は対象外です。静止画へ変換してください")
                image.verify()
        except Exception:
            raise ValueError("破損・巨大・複数フレーム画像はTag Actionへ送信できません") from None
        payload = {
            "image": base64.b64encode(data).decode("ascii"),
            "model": settings.model,
            "threshold": settings.threshold,
        }
        if backend.supports_character_threshold:
            payload["character_threshold"] = settings.character_threshold
        return self._json(settings.url, settings.timeout, payload)
