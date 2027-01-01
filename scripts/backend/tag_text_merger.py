from __future__ import annotations

from pathlib import Path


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
    # 処理: [ 1: 出力先と既存タグを読み込む, 2: 重複除外時は既存タグを既出として集める, 3: TXTを名前順に読み、未出のタグを追加する, 4: 追加分を出力末尾へ書き足す, 5: ファイル数・追加数・除外数を返す ]
    # 引数: [ folder: 入力TXTのフォルダ, output: 出力ファイル, deduplicate: 重複を除外するか ]
    # 戻り値: [ counts: files・added・skippedを持つ辞書 ]
    # 副作用: [ ファイル: 出力ファイルを作成または追記する ]
    # }
    def merge(self, folder: str, output: str, deduplicate: bool) -> dict[str, int]:
        source = Path(folder)
        destination = Path(output)
        destination.parent.mkdir(parents=True, exist_ok=True)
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
        if not destination.exists():
            destination.write_text("", encoding="utf-8")
        if lines:
            prefix = "" if not existing or existing.endswith("\n") else "\n"
            with destination.open("a", encoding="utf-8") as target:
                target.write(prefix + "\n".join(lines) + "\n")
        return {"files": files, "added": added, "skipped": skipped}
