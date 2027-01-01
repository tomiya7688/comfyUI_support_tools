"""Hugging Face の API から、登録簿のコミットと SHA-256 を機械的に作る。

責務: 登録簿（scripts/backend/external_model_registry.json）の revision と sha256 を、API の値で埋める。手で値を書かない。
使い方: python tools/models/build_registry.py
引数: なし。通信は huggingface.co の公開 API のみ（HF_TOKEN は使わない）。
戻り値: 終了コード 0 で登録簿を書き換える。失敗時は 1 で、登録簿は変更しない。
補足: 重みファイルはダウンロードしない。API の lfs.sha256 を使う。
"""

import json
import sys
import urllib.request
from pathlib import Path

REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "scripts" / "backend" / "external_model_registry.json"
)
API_TEMPLATE = "https://huggingface.co/api/models/{repo}?blobs=true"


# {
#   責務: [1 リポジトリの公開メタデータを取得する。]
#   処理: [ 1: 公開 API の URL を組み立てる, 2: タイムアウト付きで取得し JSON として読む ]
#   引数: [repo]
#   戻り値: [API の JSON（dict）。]
# }
def fetch_repo_metadata(repo):
    """
    責務: 1 リポジトリの公開メタデータを取得する。
    引数: repo 文字列（例: stabilityai/stable-diffusion-xl-base-1.0）。
    戻り値: API の JSON（dict）。
    エラー: 通信失敗や JSON 不正時は例外を送出する。
    """
    with urllib.request.urlopen(API_TEMPLATE.format(repo=repo), timeout=60) as response:
        return json.load(response)


# {
#   責務: [API の siblings を、ファイル名から（サイズ, sha256）へ対応付ける。]
#   処理: [ 1: siblings を順に見る, 2: LFS の sha256 を持つものだけを、ファイル名をキーに登録する ]
#   引数: [metadata]
#   戻り値: [dict。キーはファイル名、値は {"size": int, "sha256": str}。]
# }
def index_files(metadata):
    """
    責務: API の siblings を、ファイル名から（サイズ, sha256）へ対応付ける。
    引数: metadata（API の JSON）。
    戻り値: dict。キーはファイル名、値は {"size": int, "sha256": str}。
    補足: LFS でないファイルは sha256 を持たないため、含めない。
    """
    table = {}
    for sibling in metadata.get("siblings", []):
        lfs = sibling.get("lfs") or {}
        if lfs.get("sha256"):
            table[sibling["rfilename"]] = {"size": sibling.get("size"), "sha256": lfs["sha256"]}
    return table


# {
#   責務: [登録簿の各エントリを API の値で更新し、ファイルへ書き戻す。]
#   処理: [ 1: 登録簿を読む, 2: 各エントリの revision と各ファイルの size・sha256 を API の値で埋める, 3: 未登録ファイルがあれば何も書かず 1 を返し、無ければ書き戻して 0 を返す ]
#   引数: [ なし ]
#   戻り値:[終了コード（0 成功、1 失敗）。]
# }
def main():
    """
    責務: 登録簿の各エントリを API の値で更新し、ファイルへ書き戻す。
    引数: なし。
    戻り値: 終了コード（0 成功、1 失敗）。
    エラー: 登録されたファイルが API に無い場合は、何も書かずに 1 を返す。
    """
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    for entry in registry["models"]:
        metadata = fetch_repo_metadata(entry["repo"])
        files = index_files(metadata)
        entry["revision"] = metadata["sha"]
        for item in entry["files"]:
            found = files.get(item["path"])
            if found is None:
                print(f"missing in repo: {entry['id']} {item['path']}", file=sys.stderr)
                return 1
            item["size"] = found["size"]
            item["sha256"] = found["sha256"]
    REGISTRY_PATH.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"updated {REGISTRY_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
