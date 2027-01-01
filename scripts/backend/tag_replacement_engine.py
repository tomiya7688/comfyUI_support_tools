from __future__ import annotations

import re
import secrets
from pathlib import Path


# {
# 責務: [ TagReplacementEngine: TXTタグを完全一致規則で置換する ]
# フィールド: []
# 処理: [ 1: タグを正規化して規則と照合する, 2: wildcard規則では候補から1つを選ぶ, 3: 行ごとにタグを置換する, 4: ファイルへ書き出し変更行数を数える ]
# }
class TagReplacementEngine:
    """TXTタグを完全一致規則で置換する。"""

    # {
    # 責務: [ normalize: タグを比較用に正規化する ]
    # 処理: [ 1: 前後空白を除く, 2: 小文字化する, 3: 空白と_の連続を1つの空白にそろえる ]
    # 引数: [ tag: タグ文字列 ]
    # 戻り値: [ normalized: 正規化されたタグ ]
    # }
    @staticmethod
    def normalize(tag: str) -> str:
        return re.sub(r"[\s_]+", " ", tag.strip().casefold())

    # {
    # 責務: [ split_tags: カンマ区切りのタグ行を空でないタグ一覧にする ]
    # 処理: [ 1: カンマで分割する, 2: 前後空白を除く, 3: 空でないタグを返す ]
    # 引数: [ line: タグ行 ]
    # 戻り値: [ tags: タグの一覧 ]
    # }
    @staticmethod
    def split_tags(line: str) -> list[str]:
        return [tag.strip() for tag in line.split(",") if tag.strip()]

    # {
    # 責務: [ resolve_replacement: 規則から置換後のタグを決める ]
    # 処理: [ 1: 通常規則なら置換文字列を返す, 2: wildcard規則では候補ファイルのパスを解決する, 3: キャッシュにあればその値を返す, 4: 有効な候補から1つを選んでキャッシュする ]
    # 引数: [ rule: 置換規則, wildcard_cache: wildcardの選択結果キャッシュ ]
    # 戻り値: [ replacement: 置換後の文字列 ]
    # エラー: [ ValueError: wildcardに有効な行がない場合 ]
    # 副作用: [ キャッシュ: wildcard_cacheへ選択結果を保存する ]
    # }
    def resolve_replacement(self, rule: dict, wildcard_cache: dict[str, str]) -> str:
        if rule.get("mode") != "wildcard":
            return str(rule.get("replacement", "")).strip()
        path = Path(str(rule.get("replacement", "")).strip())
        key = str(path.resolve()).casefold()
        if key in wildcard_cache:
            return wildcard_cache[key]
        lines = path.read_text(encoding="utf-8").splitlines()
        choices = [line.strip() for line in lines if line.strip()]
        if not choices:
            raise ValueError(f"Wildcardに有効な行がありません: {path}")
        value = secrets.choice(choices)
        wildcard_cache[key] = value
        return value

    # {
    # 責務: [ replace_line: 1行のタグを規則に従って置換する ]
    # 処理: [ 1: 有効な規則を正規化した辞書にする, 2: 行のタグを分割する, 3: 一致するタグを置換後の値にする, 4: カンマ区切りで連結して返す ]
    # 引数: [ line: タグ行, rules: 置換規則の一覧, wildcard_cache: wildcardの選択結果キャッシュ ]
    # 戻り値: [ line: 置換後のタグ行 ]
    # }
    def replace_line(self, line: str, rules: list[dict], wildcard_cache: dict[str, str]) -> str:
        replacements = {
            self.normalize(str(rule.get("source", ""))): self.resolve_replacement(rule, wildcard_cache)
            for rule in rules if str(rule.get("source", "")).strip()
        }
        return ", ".join(replacements.get(self.normalize(tag), tag) for tag in self.split_tags(line))

    # {
    # 責務: [ process_file: タグファイルの各行を置換して出力ファイルへ書き出す ]
    # 処理: [ 1: キャッシュを準備する, 2: 全行を読み込む, 3: 各行を置換する, 4: 出力先を作って書き込む, 5: 変更された行数を返す ]
    # 引数: [ source: 入力ファイル, target: 出力ファイル, rules: 置換規則の一覧, wildcard_cache: wildcardの選択結果キャッシュ（省略可） ]
    # 戻り値: [ changed: 変更された行数 ]
    # 副作用: [ ファイル: targetを作成または上書きする ]
    # }
    def process_file(self, source: Path, target: Path, rules: list[dict], wildcard_cache: dict[str, str] | None = None) -> int:
        cache = wildcard_cache if wildcard_cache is not None else {}
        source_lines = source.read_text(encoding="utf-8").splitlines()
        replaced_lines = [self.replace_line(line, rules, cache) for line in source_lines]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(replaced_lines) + ("\n" if source_lines else ""), encoding="utf-8")
        return sum(old != new for old, new in zip(source_lines, replaced_lines))
