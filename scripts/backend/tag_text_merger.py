from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy


# {
# 責務: [ TagTextMerger: 複数のタグTXTを1つのファイルへ統合する ]
# フィールド: []
# 処理: [ 1: タグを比較用キーへ正規化する, 2: 既存出力の重複を集める, 3: 各TXTのタグを追加または重複除外する, 4: 結果を出力末尾へ追記する ]
# }
class TagTextMerger:
    """Merge text files while optionally retaining only the first occurrence of each tag."""

    # {
    # 責務: [ _key: タグを重複判定用の比較キーにする ]
    # 処理: [ 1: 前後空白を除き小文字化する, 2: _を空白に置換する, 3: 連続空白を1つにそろえる ]
    # 引数: [ tag: タグ文字列 ]
    # 戻り値: [ key: 比較キー ]
    # }
    @staticmethod
    def _key(tag: str) -> str:
        return " ".join(tag.strip().casefold().replace("_", " ").split())

    # {
    # 責務: [ _tags: テキストをカンマと改行で区切ったタグ一覧にする ]
    # 処理: [ 1: 改行をカンマに置換する, 2: カンマで分割する, 3: 前後空白を除き空を除く ]
    # 引数: [ text: タグテキスト ]
    # 戻り値: [ tags: タグ一覧 ]
    # }
    @staticmethod
    def _tags(text: str) -> list[str]:
        return [tag.strip() for tag in text.replace("\n", ",").split(",") if tag.strip()]

    # {
    # 責務: [ merge: フォルダ内のTXTタグを出力ファイルへ統合する ]
    # 処理: [ 1: 入力フォルダの存在と種別を検証する, 2: 出力先と既存タグを読み込む, 3: 重複除外時は既存タグを既出として集める, 4: TXTを名前順に読み、未出のタグを集める, 5: 追加分があれば既存内容を保ったまま原子的に書き換える, 6: ファイル数・追加数・除外数・書き換え有無を返す ]
    # 引数: [ folder: 入力TXTのフォルダ, output: 出力ファイル, deduplicate: 重複を除外するか, allow_empty: TXTが無い場合に空の出力ファイルを作ってよいか ]
    # 戻り値: [ counts: files・added・skipped・writtenを持つ辞書 ]
    # 副作用: [ ファイル: 追加分があるときだけ出力ファイルを原子的に更新する ]
    # エラー: [ FileNotFoundError: 入力フォルダが存在しない, NotADirectoryError: 入力フォルダがディレクトリではない, OSError: 出力を書き換えられない ]
    # 補足: [ 入力不在・書き込み失敗でも既存の出力内容は保持する。空出力の作成はallow_emptyが真のときだけ行う ]
    # }
    def merge(
        self,
        folder: str,
        output: str,
        deduplicate: bool,
        allow_empty: bool = False,
    ) -> dict[str, int]:
        source = Path(folder)
        destination = Path(output)
        if not source.exists():
            raise FileNotFoundError(f"入力フォルダが存在しません: {source}")
        if not source.is_dir():
            raise NotADirectoryError(f"入力フォルダではありません: {source}")
        existing = destination.read_text(encoding="utf-8") if destination.is_file() else ""
        seen = {self._key(tag) for tag in self._tags(existing)} if deduplicate else set()
        lines: list[str] = []
        added = skipped = files = 0
        for path in sorted(source.glob("*.txt"), key=lambda item: item.name.casefold()):
            if path.resolve() == destination.resolve():
                continue
            files += 1
            tags: list[str] = []
            for tag in self._tags(path.read_text(encoding="utf-8")):
                key = self._key(tag)
                if deduplicate and key in seen:
                    skipped += 1
                    continue
                seen.add(key)
                tags.append(tag)
                added += 1
            if tags:
                lines.append(", ".join(tags))
        if lines:
            prefix = "" if not existing or existing.endswith("\n") else "\n"
            content = existing + prefix + "\n".join(lines) + "\n"
            self._write(destination, content)
            return {"files": files, "added": added, "skipped": skipped, "written": 1}
        if not destination.exists() and allow_empty:
            self._write(destination, "")
            return {"files": files, "added": added, "skipped": skipped, "written": 1}
        return {"files": files, "added": added, "skipped": skipped, "written": 0}

    # {
    # 責務: [ _write: 出力ファイルを原子的に書き換える ]
    # 処理: [ 1: 出力先フォルダを作る, 2: UTF-8のバイト列で原子的に書き換える ]
    # 引数: [ self: 統合器, destination: 出力ファイルのパス, content: 書き込む全文 ]
    # 戻り値: []
    # 副作用: [ ファイル: 出力ファイルを作成または置き換える ]
    # エラー: [ OSError: 書き込みに失敗した場合 ]
    # 補足: [ 途中で失敗しても不完全な内容が残らないようにする ]
    # }
    def _write(self, destination: Path, content: str) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(destination, content.encode("utf-8"), policy=ConflictPolicy.OVERWRITE)
