"""strategy 別の学習設定（Training Profile）の不変データ型と登録簿。

Training Profile は戦略名・既定値・上書き可能な項目を持つ不変の値であり、
登録簿はそれを名前で一意に管理する。登録簿の一覧は名前順で決定的に返す。
学習の実行、既定プロファイルの投入、永続化、解決（Resolver）は扱わない。
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

# 戦略名として許可する文字。空白や区切り記号を含めず、名前の表記ゆれを防ぐ。
_NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]*")
# プロファイルのバージョンの最小値。0 や負数は履歴管理上の意味を持たないため拒否する。
MIN_PROFILE_VERSION = 1


# {
#   責務: [DuplicateProfileError: 同じ戦略名のプロファイルを二重に登録した時の失敗を表す]
#   フィールド: [message: 失敗の理由を表す文言（基底の引数として渡す）]
#   補足: [ValueError の派生。呼び出し側が登録失敗を一括で捕捉できるようにする]
# }
class DuplicateProfileError(ValueError):
    """同じ名前のプロファイルを二重に登録した時に送出する例外。"""


# {
#   責務: [UnknownProfileError: 登録されていない戦略名で取得した時の失敗を表す]
#   フィールド: [message: 未登録の戦略名を含む失敗の文言（基底の引数として渡す）]
#   補足: [KeyError の派生。辞書の未登録キーと同じ扱いで捕捉できるようにする]
# }
class UnknownProfileError(KeyError):
    """登録されていない名前でプロファイルを取得した時に送出する例外。"""


# {
#   責務: [_validate_name: 戦略名が許可された表記か検証する]
#   処理: [
#     1: 文字列か検証する
#     2: 英小文字・数字・_・- のみで、英数字で始まるか検証する（末尾の改行も拒否するため fullmatch を使う）
#   ]
#   引数: [
#     name: 検証する戦略名
#   ]
#   戻り値: []
#   エラー: [ValueError: 戦略名が文字列でない、または許可されない表記の場合]
# }
def _validate_name(name: Any) -> None:
    # 文字列以外は表記の比較ができないため先に拒否する
    if not isinstance(name, str):
        raise ValueError("戦略名は文字列で指定してください")
    # re.match と $ は末尾改行に一致してしまうため、全体一致の fullmatch で判定する
    if not _NAME_PATTERN.fullmatch(name):
        raise ValueError(f"戦略名の表記が不正です: {name!r}")


# {
#   責務: [_validate_version: プロファイルのバージョンが正の整数か検証する]
#   処理: [
#     1: bool でない整数か検証する
#     2: MIN_PROFILE_VERSION 以上か検証する
#   ]
#   引数: [
#     version: 検証するバージョン
#   ]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または最小値未満の場合]
# }
def _validate_version(version: Any) -> None:
    # bool は int の派生だが、バージョンとして意味を持たないため拒否する
    if isinstance(version, bool) or not isinstance(version, int):
        raise ValueError("バージョンは整数で指定してください")
    if version < MIN_PROFILE_VERSION:
        raise ValueError(f"バージョンは {MIN_PROFILE_VERSION} 以上で指定してください")


# {
#   責務: [TrainingProfile: strategy に対応する学習設定の既定値と上書き可能項目を不変に表す]
#   フィールド: [
#     name: 戦略名（例: one-shot, standard）
#     version: プロファイルのバージョン（1始まり。更新時に増やす）
#     defaults: 項目名と既定値の組（名前順に並んだタプル）
#     overridable: 利用者が上書きできる項目名の集合
#   ]
#   処理: [
#     1: 生成時に戦略名・バージョン・既定値・上書き可能項目を検証する
#     2: 既定値の項目名を重複なく名前順に並べる
#   ]
#   補足: [既定値は MappingProxyType で読み取り専用に返し、外部からの書換えを防ぐ]
# }
@dataclass(frozen=True)
class TrainingProfile:
    name: str
    version: int
    defaults: tuple[tuple[str, Any], ...]
    overridable: frozenset[str]

    # {
    #   責務: [TrainingProfile.create: 既定値の Mapping から検証済みのプロファイルを生成する]
    #   処理: [
    #     1: 戦略名とバージョンを検証する
    #     2: 既定値の項目名が文字列であることを確認し、名前順のタプルにする
    #     3: 上書き可能項目が既定値に存在する項目か検証する
    #     4: 検証済みの値で TrainingProfile を生成する
    #   ]
    #   引数: [
    #     name: 戦略名
    #     version: プロファイルのバージョン
    #     defaults: 項目名と既定値の Mapping
    #     overridable: 上書きを許す項目名の集合（既定値の項目名の部分集合）
    #   ]
    #   戻り値: [検証済みの TrainingProfile]
    #   エラー: [ValueError: 戦略名・バージョン・項目名・上書き項目が不正な場合]
    # }
    @classmethod
    def create(
        cls,
        name: str,
        version: int,
        defaults: Mapping[str, Any],
        overridable: Iterable[str] = (),
    ) -> TrainingProfile:
        _validate_name(name)
        _validate_version(version)
        for key in defaults:
            if not isinstance(key, str) or not key:
                raise ValueError("既定値の項目名は空でない文字列で指定してください")
        # 項目名の順序を揃えて、同じ内容なら同じ値になるようにする
        ordered = tuple(sorted(defaults.items(), key=lambda pair: pair[0]))
        allowed = frozenset(defaults.keys())
        overridable_set = frozenset(overridable)
        unknown = overridable_set - allowed
        if unknown:
            raise ValueError(f"上書き可能項目が既定値にありません: {sorted(unknown)}")
        return cls(name=name, version=version, defaults=ordered, overridable=overridable_set)

    # {
    #   責務: [TrainingProfile.default_values: 既定値を読み取り専用の Mapping として返す]
    #   処理: [1: 既定値のタプルから項目名と値の辞書を作る 2: 読み取り専用のビューで包んで返す]
    #   引数: []
    #   戻り値: [項目名から既定値へ引く読み取り専用の Mapping]
    # }
    def default_values(self) -> Mapping[str, Any]:
        return MappingProxyType(dict(self.defaults))

    # {
    #   責務: [TrainingProfile.can_override: 指定した項目を利用者が上書きできるか返す]
    #   処理: [1: 上書き可能項目の集合に項目名が含まれるか調べる]
    #   引数: [
    #     field_name: 判定する項目名
    #   ]
    #   戻り値: [上書き可能なら True、そうでなければ False]
    # }
    def can_override(self, field_name: str) -> bool:
        return field_name in self.overridable


# {
#   責務: [TrainingProfileRegistry: 戦略名で Training Profile を一意に登録・取得し、名前順の一覧を返す]
#   フィールド: [
#     _profiles: 戦略名から TrainingProfile への対応（内部保持）
#   ]
#   処理: [
#     1: 生成時に空の登録簿を用意する
#     2: 登録・取得・一覧の操作で名前の重複と未登録を判定する
#   ]
#   補足: [一覧と名前の取得は名前順に並べ、登録順に依存しない決定的な結果を返す]
# }
class TrainingProfileRegistry:
    # {
    #   責務: [TrainingProfileRegistry.__init__: 空の登録簿を生成する]
    #   処理: [1: 戦略名から TrainingProfile への空の対応を用意する]
    #   引数: []
    #   戻り値: []
    # }
    def __init__(self) -> None:
        # 戦略名から登録済みプロファイルへの対応。同じ名前は一つだけ持つ
        self._profiles: dict[str, TrainingProfile] = {}

    # {
    #   責務: [TrainingProfileRegistry.register: プロファイルを名前で重複なく登録する]
    #   処理: [
    #     1: 引数が TrainingProfile か検証する
    #     2: 同じ戦略名が既に登録されていないか確認する
    #     3: 戦略名をキーに登録する
    #   ]
    #   副作用: [_profiles に新しい戦略名と TrainingProfile を追加する]
    #   引数: [
    #     profile: 登録する TrainingProfile
    #   ]
    #   戻り値: []
    #   エラー: [
    #     DuplicateProfileError: 同じ戦略名が既に登録されている場合
    #     ValueError: 引数が TrainingProfile でない場合
    #   ]
    # }
    def register(self, profile: TrainingProfile) -> None:
        if not isinstance(profile, TrainingProfile):
            raise ValueError("登録対象は TrainingProfile で指定してください")
        if profile.name in self._profiles:
            raise DuplicateProfileError(f"戦略名が既に登録されています: {profile.name!r}")
        self._profiles[profile.name] = profile

    # {
    #   責務: [TrainingProfileRegistry.get: 戦略名に対応する登録済みプロファイルを返す]
    #   処理: [
    #     1: 戦略名が登録されているか確認する
    #     2: 対応する TrainingProfile を返す
    #   ]
    #   引数: [
    #     name: 取得する戦略名
    #   ]
    #   戻り値: [戦略名に対応する TrainingProfile]
    #   エラー: [UnknownProfileError: 戦略名が登録されていない場合]
    # }
    def get(self, name: str) -> TrainingProfile:
        if name not in self._profiles:
            raise UnknownProfileError(f"未登録の戦略名です: {name!r}")
        return self._profiles[name]

    # {
    #   責務: [TrainingProfileRegistry.names: 登録済みの戦略名を名前順に返す]
    #   処理: [1: 登録済みの戦略名を名前順に並べて返す]
    #   引数: []
    #   戻り値: [名前順に並んだ戦略名のタプル]
    # }
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._profiles))

    # {
    #   責務: [TrainingProfileRegistry.list_profiles: 登録済みプロファイルを戦略名順に返す]
    #   処理: [1: 戦略名順に並べた TrainingProfile のタプルを返す]
    #   引数: []
    #   戻り値: [戦略名順に並んだ TrainingProfile のタプル]
    # }
    def list_profiles(self) -> tuple[TrainingProfile, ...]:
        return tuple(self._profiles[name] for name in sorted(self._profiles))

    # {
    #   責務: [TrainingProfileRegistry.__contains__: 戦略名が登録済みか返す]
    #   処理: [1: 戦略名が登録簿のキーに含まれるか調べる]
    #   引数: [
    #     name: 判定する戦略名
    #   ]
    #   戻り値: [登録済みなら True、そうでなければ False]
    # }
    def __contains__(self, name: object) -> bool:
        return name in self._profiles

    # {
    #   責務: [TrainingProfileRegistry.__len__: 登録済みプロファイルの件数を返す]
    #   処理: [1: 登録簿の件数を返す]
    #   引数: []
    #   戻り値: [登録済みプロファイルの件数]
    # }
    def __len__(self) -> int:
        return len(self._profiles)
