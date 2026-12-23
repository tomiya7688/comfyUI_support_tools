"""Generate or verify code-derived project documentation."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

try:
    from .generate_class_diagram import render_class_diagram
except ImportError:
    from generate_class_diagram import render_class_diagram


# {
# 責務: [ GeneratedDocument: 生成文書の出力pathと内容を保持する ]
# フィールド: [ path: 出力path, content: 生成内容 ]
# }
@dataclass(frozen=True)
class GeneratedDocument:
    path: Path
    content: str


# {
# 責務: [ project_root: リポジトリルートのパスを返す ]
# 処理: [ 1: このfileの絶対pathを解決する, 2: 上位2階層のdirectoryを返す ]
# 引数: []
# 戻り値: [ root: リポジトリルートのPath ]
# }
def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


# {
# 責務: [ load_config: 文書生成設定JSONを読み込む ]
# 処理: [ 1: UTF-8でfileを開く, 2: JSONとして読み込む ]
# 引数: [ path: 設定fileのpath ]
# 戻り値: [ config: 設定辞書 ]
# エラー: [ OSError・json.JSONDecodeError: 読めない、または不正なJSON ]
# }
def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


# {
# 責務: [ build_documents: 設定に従って生成文書の一覧を作る ]
# 処理: [ 1: source rootとoutputsを取り出す, 2: class_diagramが有効ならoutput設定を確認する, 3: 図の内容を生成しGeneratedDocumentを作る, 4: 一覧を返す ]
# 引数: [ root: repository root, config: 設定辞書 ]
# 戻り値: [ documents: GeneratedDocumentのlist ]
# エラー: [ ValueError: class_diagram有効でoutputs.class_diagramが無い ]
# }
def build_documents(root: Path, config: dict) -> list[GeneratedDocument]:
    documents: list[GeneratedDocument] = []
    source_roots = [root / item for item in config.get("source_roots", [])]
    outputs = config.get("outputs", {})
    docs = config.get("docs", {})

    if docs.get("class_diagram", False):
        output = outputs.get("class_diagram")
        if not output:
            raise ValueError("outputs.class_diagram is required when class_diagram is enabled")
        documents.append(GeneratedDocument(root / output, render_class_diagram(source_roots)))

    return documents


# {
# 責務: [ write_documents: 生成文書をfileへ書き出す ]
# 処理: [ 1: 出力directoryを作る, 2: UTF-8で書き込む ]
# 引数: [ documents: 書き出すGeneratedDocumentのlist ]
# 戻り値: []
# 副作用: [ 出力fileを作成・上書きする, 出力directoryを作成する ]
# }
def write_documents(documents: list[GeneratedDocument]) -> None:
    for document in documents:
        document.path.parent.mkdir(parents=True, exist_ok=True)
        document.path.write_text(document.content, encoding="utf-8")


# {
# 責務: [ stale_documents: 既存fileと生成内容が違う文書のpathを返す ]
# 処理: [ 1: 存在しないfileを検出する, 2: 既存内容と生成内容を比較する, 3: 古いpathを返す ]
# 引数: [ documents: 比較するGeneratedDocumentのlist ]
# 戻り値: [ paths: 古い、または無いfileのpath list ]
# }
def stale_documents(documents: list[GeneratedDocument]) -> list[Path]:
    return [
        document.path
        for document in documents
        if not document.path.exists() or document.path.read_text(encoding="utf-8") != document.content
    ]


# {
# 責務: [ main: 文書生成・検証CLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: 設定fileを読み文書を組み立てる, 3: --check指定なら古い文書を報告する, 4: 未指定なら文書を書き出す, 5: 終了codeを返す ]
# 引数: [ --check: 古い文書があれば失敗させる, --config: 設定file path（repository root基準）]
# 戻り値: [ code: 0は成功、1は古い文書あり ]
# 副作用: [ --check未指定時は生成文書を書き込む, 標準出力へ結果を表示する ]
# }
def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or verify code-derived documentation")
    parser.add_argument("--check", action="store_true", help="fail if generated files are stale")
    parser.add_argument("--config", type=Path, help="configuration path relative to repository root")
    args = parser.parse_args()

    root = project_root()
    config_path = args.config or Path("tools/docs/config.json")
    if not config_path.is_absolute():
        config_path = root / config_path

    documents = build_documents(root, load_config(config_path))
    if args.check:
        stale = stale_documents(documents)
        if stale:
            for path in stale:
                print(f"[STALE] {path.relative_to(root)}")
            return 1
        print(f"[OK] {len(documents)} generated document(s) are current")
        return 0

    write_documents(documents)
    print(f"[OK] generated {len(documents)} document(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
