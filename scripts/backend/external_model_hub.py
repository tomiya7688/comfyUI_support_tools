"""外部の事前学習モデルを、登録簿の版固定と SHA-256 で取得・検証する。

責務: 登録簿のエントリから、配置先の取得、サイズと SHA-256 の検証、原子的な配置、取得状態の確認を行う。
補足: 機能ごとのボタンは GUI 側が、この中の fetch_model と model_status を呼ぶ。
HF_TOKEN は環境変数からだけ読み、ログや例外文言に出さない。
"""

import hashlib
import json
import os
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

HF_BASE_URL = "https://huggingface.co"
CHUNK_BYTES = 8 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 120


# {
#   責務: [URL から origin（scheme・host・port の組）を取り出す。]
#   処理: [ 1: URL を分解する, 2: port が無ければ scheme の既定ポートを補う, 3: (scheme, host, port) を返す ]
#   引数: [url]
#   戻り値: [(scheme, host, port) のタプル。]
# }
def origin_of(url):
    """
    責務: URL から origin（scheme・host・port の組）を取り出す。
    引数: url（文字列）。
    戻り値: (scheme, host, port) のタプル。
    補足: 既定ポート（http は 80、https は 443）を補い、ポート違いを別 origin として扱う。
    """
    parts = urllib.parse.urlsplit(url)
    scheme = parts.scheme.lower()
    port = parts.port or {"http": 80, "https": 443}.get(scheme)
    return (scheme, (parts.hostname or "").lower(), port)


# {
#   責務: [取得したファイルのサイズまたは SHA-256 が登録簿と一致しないことを表す。]
#   フィールド: [ なし ]
# }
class ModelIntegrityError(RuntimeError):
    """
    責務: 取得したファイルのサイズまたは SHA-256 が登録簿と一致しないことを表す。
    補足: 一時ファイルは削除してから送出する。
    """


# {
#   責務: [指定された id が登録簿に無いことを表す。]
#   フィールド: [ なし ]
# }
class ModelNotRegisteredError(KeyError):
    """
    責務: 指定された id が登録簿に無いことを表す。
    """


# {
#   責務: [登録簿 JSON を読み込む。]
#   処理: [ 1: ファイルを UTF-8 で読む, 2: JSON として解析して dict を返す ]
#   引数: [path]
#   戻り値: [dict（schema_version と models を持つ）。]
# }
def load_registry(path):
    """
    責務: 登録簿 JSON を読み込む。
    引数: path（登録簿のファイルパス）。
    戻り値: dict（schema_version と models を持つ）。
    エラー: 読めない、または JSON が不正な場合は例外を送出する。
    """
    return json.loads(Path(path).read_text(encoding="utf-8"))


# {
#   責務: [登録簿から id の一致するエントリを取り出す。]
#   処理: [ 1: エントリを先頭から順に走査する, 2: id が一致する dict を返す, 3: 無ければ ModelNotRegisteredError を送出する ]
#   引数: [registry, model_id]
#   戻り値: [エントリ dict。]
# }
def find_model(registry, model_id):
    """
    責務: 登録簿から id の一致するエントリを取り出す。
    引数: registry（load_registry の戻り値）、model_id 文字列。
    戻り値: エントリ dict。
    エラー: 無い場合は ModelNotRegisteredError を送出する。
    """
    for entry in registry.get("models", []):
        if entry.get("id") == model_id:
            return entry
    raise ModelNotRegisteredError(model_id)


# {
#   責務: [版固定された公開 URL を組み立てる。]
#   処理: [ 1: revision が無ければ ValueError を送出する, 2: 版固定の URL を組み立てる ]
#   引数: [entry, item]
#   戻り値: [URL 文字列。]
# }
def resolve_url(entry, item):
    """
    責務: 版固定された公開 URL を組み立てる。
    引数: entry（モデルのエントリ）、item（files の 1 要素）。
    戻り値: URL 文字列。
    補足: revision が無い（未確定）エントリは例外にし、取得しないようにする。
    """
    revision = entry.get("revision")
    if not revision:
        raise ValueError(f"revision is not pinned: {entry.get('id')}")
    return f"{HF_BASE_URL}/{entry['repo']}/resolve/{revision}/{item['path']}"


# {
#   責務: [配置先のファイルパスを決める。slot と path が models_root の外を指さないことも確かめる。]
#   処理: [ 1: path が絶対パスか親参照（..）かを検証する, 2: slot が相対かつ空でなく、親参照を含まないことを検証する, 3: models_root/slot/ファイル名 を組み立て、解決後も models_root の内側か確かめる ]
#   引数: [models_root, entry, item]
#   戻り値: [Path。]
# }
def destination_path(models_root, entry, item):
    """
    責務: 配置先のファイルパスを決める。slot と path が models_root の外を指さないことも確かめる。
    引数: models_root（Path）、entry、item。
    戻り値: Path。
    エラー: path または slot が絶対パス・親参照（..）を含む、または解決後に models_root の外へ出る場合は ValueError を送出する。
    """
    relative = Path(item["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"unsafe path in registry: {item['path']}")
    slot = Path(entry["slot"])
    if not slot.parts or slot.is_absolute() or ".." in slot.parts:
        raise ValueError(f"unsafe slot in registry: {entry['slot']}")
    root = Path(models_root)
    target = root / slot / relative.name
    try:
        target.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise ValueError(f"destination is outside models_root: {target}") from error
    return target


# {
#   責務: [ファイルの SHA-256 を、チャンク単位で計算する。]
#   処理: [ 1: ファイルを CHUNK_BYTES ずつ読む, 2: 読んだ chunk を順に SHA-256 へ加える, 3: 16 進の文字列を返す ]
#   引数: [path]
#   戻り値: [16 進の文字列。]
# }
def sha256_of_file(path):
    """
    責務: ファイルの SHA-256 を、チャンク単位で計算する。
    引数: path（Path）。
    戻り値: 16 進の文字列。
    """
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


# {
#   責務: [取得用の HTTP リクエストを作る。トークンは Authorization ヘッダにだけ載せる。]
#   処理: [ 1: User-Agent ヘッダを設定する, 2: トークンがあれば Authorization ヘッダに載せる, 3: Request を返す ]
#   引数: [url, token]
#   戻り値: [urllib.request.Request。]
# }
def build_request(url, token):
    """
    責務: 取得用の HTTP リクエストを作る。トークンは Authorization ヘッダにだけ載せる。
    引数: url 文字列、token（文字列または None）。
    戻り値: urllib.request.Request。
    補足: トークンは URL やログに含めない。
    """
    headers = {"User-Agent": "comfyui-support-tools-model-hub"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.Request(url, headers=headers)


# {
#   責務: [リダイレクト先の origin が元と異なる時、Authorization ヘッダを落とす。]
#   フィールド: [ なし ]
# }
class OriginSafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    責務: リダイレクト先の origin が元と異なる時、Authorization ヘッダを落とす。
    補足: Hugging Face は署名付きの配布 URL へ転送するため、別ホストへはトークンを送らない。同一 origin では維持する。
    """

    # {
    #   責務: [リダイレクト用の新しい Request を作り、origin が変わる時は認証ヘッダを外す。]
    #   処理: [ 1: 親クラスで新しい Request を作る, 2: 元と転送先の origin を比べる, 3: 異なれば Authorization を外して返す ]
    #   引数: [req, fp, code, msg, headers, newurl]
    #   戻り値: [urllib.request.Request、または転送しない場合 None。]
    # }
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """
        責務: リダイレクト用の新しい Request を作り、origin が変わる時は認証ヘッダを外す。
        引数: req（元の Request）、fp、code、msg、headers、newurl（転送先の絶対 URL）。
        戻り値: urllib.request.Request、または None。
        """
        new_request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_request is not None and origin_of(req.full_url) != origin_of(newurl):
            # 転送先が別 origin なら、トークンを送らない。
            new_request.headers.pop("Authorization", None)
            new_request.unredirected_hdrs.pop("Authorization", None)
        return new_request


# 既定の opener。リダイレクト時に別 origin へトークンを送らないハンドラを使う。
DEFAULT_OPENER = urllib.request.build_opener(OriginSafeRedirectHandler())


# {
#   責務: [登録簿のモデルを取得し、サイズと SHA-256 を検証してから配置する。]
#   処理: [ 1: エントリを取り出し、トークンと opener を決める（既定は別 origin へトークンを送らない opener）, 2: ファイルごとに配置先ディレクトリへ排他的に一時ファイルを作って取得し、サイズと SHA-256 を検証する, 3: 一致なら正式名へ置き換え、途中のどの失敗でも一時ファイルを削除してから元の例外を再送出する ]
#   引数: [registry, model_id, models_root, opener, token]
#   戻り値: [配置したファイルごとの dict（path, size, sha256）のリスト。]
# }
def fetch_model(registry, model_id, models_root, opener=None, token=None):
    """
    責務: 登録簿のモデルを取得し、サイズと SHA-256 を検証してから配置する。
    引数:
        registry: load_registry の戻り値。
        model_id: 登録簿の id。
        models_root: 配置先のルート（Path）。
        opener: URL を開く関数（テスト用に差し替え可）。None なら DEFAULT_OPENER（別 origin のリダイレクトで認証ヘッダを落とす）。
        token: HF_TOKEN。None なら環境変数 HF_TOKEN を読む。
    戻り値: 配置したファイルごとの dict（path, size, sha256）のリスト。
    副作用: models_root 配下へファイルを書く。取得中は配置先ディレクトリに排他的に作った一時ファイルを使い、検証後に名前を変える。
    エラー:
        ModelIntegrityError: サイズまたは SHA-256 が不一致。一時ファイルは削除する。
        TimeoutError や通信・書込みの例外: 一時ファイルを削除したうえで、元の例外をそのまま送出する。
        ValueError: revision 未確定、または不正な path・slot。
    補足: 予測可能な名前（<target>.part）は開かない。既存の symlink を辿って外へ書くことを防ぐため、tempfile.mkstemp（O_CREAT|O_EXCL）で作る。
    """
    entry = find_model(registry, model_id)
    if token is None:
        token = os.environ.get("HF_TOKEN") or None
    open_url = opener or (
        lambda request: DEFAULT_OPENER.open(request, timeout=DEFAULT_TIMEOUT_SECONDS)
    )
    placed = []
    for item in entry["files"]:
        target = destination_path(models_root, entry, item)
        target.parent.mkdir(parents=True, exist_ok=True)
        request = build_request(resolve_url(entry, item), token)
        temp_path = None
        try:
            with open_url(request) as response:
                # 配置先ディレクトリに、排他的（O_EXCL）かつ名前が推測しにくい一時ファイルを作る。
                fd, temp_name = tempfile.mkstemp(
                    dir=target.parent, prefix=target.name + ".", suffix=".part"
                )
                temp_path = Path(temp_name)
                with os.fdopen(fd, "wb") as handle:
                    for chunk in iter(lambda: response.read(CHUNK_BYTES), b""):
                        handle.write(chunk)
            size = temp_path.stat().st_size
            digest = sha256_of_file(temp_path)
            if size != item.get("size") or digest != item.get("sha256"):
                raise ModelIntegrityError(
                    f"integrity check failed: {model_id} {item['path']} (size={size})"
                )
            os.replace(temp_path, target)
            temp_path = None
        except BaseException:
            # 途中のどの失敗でも一時ファイルを消し、元の例外をそのまま送出する。
            if temp_path is not None:
                try:
                    temp_path.unlink()
                except FileNotFoundError:
                    pass
            raise
        placed.append({"path": str(target), "size": size, "sha256": digest})
    return placed


# {
#   責務: [モデルの取得状態を返す。GUI のボタン表示に使う。]
#   処理: [ 1: 各ファイルの存在を確認する, 2: サイズを確認する, 3: verify_hash なら SHA-256 も確認する ]
#   引数: [registry, model_id, models_root, verify_hash]
#   戻り値: ["not_fetched"、"fetched"、"corrupt" のいずれか。]
# }
def model_status(registry, model_id, models_root, verify_hash=False):
    """
    責務: モデルの取得状態を返す。GUI のボタン表示に使う。
    引数: registry、model_id、models_root、verify_hash（True なら SHA-256 も確認する）。
    戻り値: "not_fetched"、"fetched"、"corrupt" のいずれか。
    補足: 既定は存在とサイズだけを見る。重いハッシュ計算は verify_hash=True の時だけ行う。
    """
    entry = find_model(registry, model_id)
    for item in entry["files"]:
        target = destination_path(models_root, entry, item)
        if not target.exists():
            return "not_fetched"
        if target.stat().st_size != item.get("size"):
            return "corrupt"
        if verify_hash and sha256_of_file(target) != item.get("sha256"):
            return "corrupt"
    return "fetched"
