from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

# 同梱物1件に必須の項目キー（欠落の報告順もこの順）
REQUIRED_KEYS: tuple[str, ...] = (
    "name",
    "version",
    "license_name",
    "redistributable",
    "notice_text",
)
# 文字列として空でないことを要求する項目キー
_REQUIRED_TEXT_KEYS: tuple[str, ...] = ("name", "version", "license_name", "notice_text")
# 通知文書の見出し
_NOTICE_HEADER = "# 同梱物のライセンス表示"
# 同梱物が1件もない時の本文
_NOTICE_EMPTY = "同梱物はありません。"


# {
# 責務: [ BundledLicenseEntry: 同梱物（Built-in AIモデル・第三者バイナリ）1件のライセンス情報を表す不変の値 ]
# フィールド: [ name: 同梱物の名前, version: 版, license_name: ライセンス名, redistributable: 配布可否（True=配布可）, notice_text: 通知文 ]
# 処理: [ 1: 文字項目が空でない文字列かを検証する, 2: 配布可否がbool かを検証する ]
# 補足: [ 同名の重複判定は一覧側（validate_bundled_license_inventory）で行う ]
# }
@dataclass(frozen=True)
class BundledLicenseEntry:
    name: str
    version: str
    license_name: str
    redistributable: bool
    notice_text: str

    # {
    # 責務: [ __post_init__: 生成直後に各項目が有効な値かを検証する ]
    # 処理: [ 1: 文字項目が空でない文字列かを確認する, 2: redistributableがbool かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 項目の型が不正、または空の場合 ]
    # }
    def __post_init__(self) -> None:
        # 文字項目を1つずつ確認する
        for key in _REQUIRED_TEXT_KEYS:
            value = getattr(self, key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{key}は空でない文字列で指定してください")
        # 配布可否は真偽値だけを受け付ける（文字列の"false"などを誤って可と扱わないため）
        if not isinstance(self.redistributable, bool):
            raise ValueError("redistributableはboolで指定してください")

    # {
    # 責務: [ from_mapping: 辞書形式の1件から同梱物のライセンス情報を作る ]
    # 処理: [ 1: 必須項目の欠落を確認する, 2: 欠落が無ければ各項目を取り出してBundledLicenseEntryを作る ]
    # 引数: [ mapping: 必須項目キーを持つ辞書 ]
    # 戻り値: [ BundledLicenseEntry: 作成した同梱物情報 ]
    # エラー: [ ValueError: 必須項目が欠落している場合、または値が不正な場合 ]
    # }
    @classmethod
    def from_mapping(cls, mapping: Mapping[str, object]) -> BundledLicenseEntry:
        # 欠落している項目を全て報告する
        missing = [key for key in REQUIRED_KEYS if key not in mapping]
        if missing:
            raise ValueError("必須項目が欠落しています: " + ", ".join(missing))
        return cls(
            name=mapping["name"],  # type: ignore[arg-type]
            version=mapping["version"],  # type: ignore[arg-type]
            license_name=mapping["license_name"],  # type: ignore[arg-type]
            redistributable=mapping["redistributable"],  # type: ignore[arg-type]
            notice_text=mapping["notice_text"],  # type: ignore[arg-type]
        )


# {
# 責務: [ normalize_name: 重複判定と並び順に使う同梱物名の正規化キーを返す ]
# 処理: [ 1: 前後の空白を除く, 2: 大文字小文字を区別しない形（casefold）にする ]
# 引数: [ name: 同梱物の名前 ]
# 戻り値: [ str: 正規化された名前 ]
# }
def normalize_name(name: str) -> str:
    return name.strip().casefold()


# {
# 責務: [ validate_bundled_license_inventory: 辞書の一覧を検証し、有効な同梱物情報の一覧を返す ]
# 処理: [ 1: 各件を辞書として解釈し必須項目と値を確認する, 2: 有効な件同士で正規化名の重複を検出する, 3: 問題が1件でもあれば全件分をまとめて例外にする ]
# 引数: [ records: 同梱物1件ごとの辞書の列 ]
# 戻り値: [ tuple[BundledLicenseEntry, ...]: 入力順を保った有効な同梱物情報 ]
# エラー: [ ValueError: 必須項目の欠落、値の不正、同名の重複のいずれかがある場合（全問題を改行で連結して報告） ]
# }
def validate_bundled_license_inventory(
    records: Iterable[Mapping[str, object]],
) -> tuple[BundledLicenseEntry, ...]:
    problems: list[str] = []
    entries: list[BundledLicenseEntry] = []
    # 件番号は利用者が見つけやすい1始まりで報告する
    for index, record in enumerate(records, start=1):
        if not isinstance(record, Mapping):
            problems.append(f"{index}件目: 辞書で指定してください")
            continue
        try:
            entries.append(BundledLicenseEntry.from_mapping(record))
        except ValueError as error:
            problems.append(f"{index}件目: {error}")
    # 有効な件だけで同名の重複を検出する（同名は通知の対応が一意に決まらないため不可）
    seen: dict[str, str] = {}
    for entry in entries:
        key = normalize_name(entry.name)
        if key in seen:
            problems.append(f"重複名があります: {entry.name}")
        else:
            seen[key] = entry.name
    if problems:
        raise ValueError("\n".join(problems))
    return tuple(entries)


# {
# 責務: [ build_notice_text: 同梱物一覧から決定的なライセンス通知文を生成する ]
# 処理: [ 1: 入力の型と重複を検証する, 2: 正規化名の昇順に並べ替える, 3: 件ごとに見出し・ライセンス名・配布可否・通知文を並べる ]
# 引数: [ entries: 検証済みの同梱物情報の列（並び順は問わない） ]
# 戻り値: [ str: 改行で終わるMarkdown形式の通知文。同じ同梱物集合なら入力順によらず同じ文字列 ]
# エラー: [ ValueError: 型が不正、または同名の重複がある場合 ]
# 補足: [ 外部へのファイル取得や配布は行わない。通知文の生成だけを扱う ]
# }
def build_notice_text(entries: Iterable[BundledLicenseEntry]) -> str:
    items: list[BundledLicenseEntry] = []
    for entry in entries:
        if not isinstance(entry, BundledLicenseEntry):
            raise ValueError("BundledLicenseEntryで指定してください")
        items.append(entry)
    # 名前の重複は通知の順序と対応を不定にするため拒否する
    keys = [normalize_name(item.name) for item in items]
    if len(set(keys)) != len(keys):
        raise ValueError("重複名があるため通知文を生成できません")
    if not items:
        return f"{_NOTICE_HEADER}\n\n{_NOTICE_EMPTY}\n"
    # 正規化名で並べるため、入力の並び順に依存しない
    ordered = sorted(items, key=lambda item: normalize_name(item.name))
    lines: list[str] = [_NOTICE_HEADER, ""]
    for item in ordered:
        lines.append(f"## {item.name} {item.version}")
        lines.append(f"- ライセンス: {item.license_name}")
        lines.append("- 配布: " + ("可" if item.redistributable else "不可"))
        lines.append("- 通知:")
        # 通知文が複数行の場合も、見出しの下に字下げして全行を残す
        for line in item.notice_text.strip().splitlines():
            lines.append(f"  {line.rstrip()}")
        lines.append("")
    return "\n".join(lines)
