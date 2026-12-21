"""Stable Tagger backend choices used by UI, Process validation and HTTP Data adapters."""
from dataclasses import dataclass


# {
# 責務: [ TaggerBackendDefinition: Tagger backendの固定定義を保持する ]
# フィールド: [ id: backend id, label: 表示名, endpoint_suffix: endpoint URLの接尾辞, supports_character_threshold: キャラクター閾値に対応するか, note: 補足 ]
# }
@dataclass(frozen=True)
class TaggerBackendDefinition:
    id: str
    label: str
    endpoint_suffix: str
    supports_character_threshold: bool
    note: str


BACKENDS = (
    TaggerBackendDefinition(
        "pixai_http",
        "PixAI HTTP",
        "/pixai/v1/interrogate",
        True,
        "既存PixAI External Adapter。置換せず維持します。",
    ),
    TaggerBackendDefinition(
        "tagger_service_http",
        "Tagger Service HTTP",
        "/tagger/v1/interrogate",
        False,
        "共通Tagger Service。AnimeTimm等は#229/#231実装後にモデルとして同じ導線へ追加できます。",
    ),
)
BACKEND_BY_ID = {backend.id: backend for backend in BACKENDS}
BACKEND_ID_BY_LABEL = {backend.label: backend.id for backend in BACKENDS}


# {
# 責務: [ infer_backend_id: URLの接尾辞からbackend idを推定する ]
# 処理: [ 1: クエリを除いたURLを取り出す, 2: 登録済みbackendの接尾辞と順に照合する, 3: 一致がなければ空文字を返す ]
# 引数: [ url: Tagger URL ]
# 戻り値: [ backend_id: 推定したbackend id（不明なら空文字） ]
# }
def infer_backend_id(url: str) -> str:
    for backend in BACKENDS:
        if url.split("?", 1)[0].endswith(backend.endpoint_suffix):
            return backend.id
    return ""


# {
# 責務: [ resolve_backend: backend idとURLから有効なbackend定義を解決し整合を検証する ]
# 処理: [ 1: auto_httpならURLから推定する, 2: 登録済みか確認する, 3: URLが接尾辞と一致するか確認する, 4: 定義を返す ]
# 引数: [ backend_id: 選択されたbackend id, url: Tagger URL ]
# 戻り値: [ backend: 解決したTaggerBackendDefinition（未選択・不一致はValueError） ]
# }
def resolve_backend(backend_id: str, url: str) -> TaggerBackendDefinition:
    resolved = infer_backend_id(url) if backend_id == "auto_http" else backend_id
    backend = BACKEND_BY_ID.get(resolved)
    if backend is None:
        raise ValueError("Tagger backendを選択してください")
    if not url.split("?", 1)[0].endswith(backend.endpoint_suffix):
        raise ValueError(f"{backend.label} は {backend.endpoint_suffix} URLを使用します")
    return backend


# {
# 責務: [ backend_label: backendの表示名を返す ]
# 処理: [ 1: 登録済みかつURL未指定なら表示名を返す, 2: それ以外はresolve_backendで解決する, 3: 解決できなければbackend idか未設定を返す ]
# 引数: [ backend_id: backend id, url: Tagger URL（省略可） ]
# 戻り値: [ label: 表示名 ]
# }
def backend_label(backend_id: str, url: str = "") -> str:
    if backend_id in BACKEND_BY_ID and not url:
        return BACKEND_BY_ID[backend_id].label
    try:
        return resolve_backend(backend_id, url).label
    except ValueError:
        return backend_id or "未設定"
