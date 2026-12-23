"""LLM モデルプロファイル（登録モデルの型と検証）。

登録する1モデル分の設定（表示名・backend 識別子・モデルのパス/名前・有効フラグ・既定パラメータ）を
immutable なデータとして保持し、値の型と範囲だけを検証する純粋ロジック。
backend の実体（推論の実行・接続・ネットワーク）や GUI 変数は扱わない。
backend は #234 の Capability 型を再定義せず、識別子の文字列として保持する。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

# 既定パラメータに許可する値の型。
ParamValue = bool | int | float | str


# {
#   責務: [_require_text: 文字列フィールドが空でない文字列か検証する]
#   処理: [
#     1: 値が str か確認する
#     2: 前後の空白を除いた結果が空でないか確認する
#   ]
#   引数: [
#     value: 検証対象の値
#     field_name: エラーメッセージに出す項目名
#   ]
#   戻り値: []
#   エラー: [ValueError: 値が str でない、または空の場合]
# }
def _require_text(value: object, field_name: str) -> None:
    # 文字列以外は型として不正
    if not isinstance(value, str):
        raise ValueError(f"{field_name} は文字列で指定してください")
    # 空白のみの値は識別や参照に使えないため不正
    if not value.strip():
        raise ValueError(f"{field_name} は空にできません")


# {
#   責務: [_normalize_default_parameters: 既定パラメータを検証済みの (名前, 値) の組の tuple に正規化する]
#   処理: [
#     1: Mapping なら名前順の (名前, 値) の組にする。組の列ならそのまま受け取る
#     2: 各名前が空でない文字列で、重複しないか確認する
#     3: 各値が bool / int / 有限の float / str のいずれかか確認する
#   ]
#   引数: [
#     parameters: 既定パラメータ。Mapping または (名前, 値) の組の列
#   ]
#   戻り値: [
#     normalized: 検証済みの (名前, 値) の組の tuple
#   ]
#   エラー: [ValueError: 名前が不正・重複している、または値の型・範囲が不正な場合]
# }
def _normalize_default_parameters(
    parameters: Mapping[str, ParamValue] | tuple[tuple[str, ParamValue], ...],
) -> tuple[tuple[str, ParamValue], ...]:
    # Mapping は名前順に並べて、同じ内容なら同じ tuple になるようにする
    if isinstance(parameters, Mapping):
        items = tuple(sorted(parameters.items(), key=lambda item: str(item[0])))
    else:
        items = tuple(parameters)

    seen_names: set[str] = set()
    for item in items:
        # 名前と値の組でなければ不正
        if not isinstance(item, tuple) or len(item) != 2:
            raise ValueError("default_parameters は (名前, 値) の組で指定してください")
        name, value = item
        _require_text(name, "default_parameters の名前")
        # 同じ名前が2回現れると、どちらを使うか決まらないため不正
        if name in seen_names:
            raise ValueError(f"default_parameters の名前が重複しています: {name!r}")
        seen_names.add(name)
        # 値は保存・再現できる単純な型だけを許可する
        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError(f"default_parameters[{name!r}] は有限の数値で指定してください")
        elif not isinstance(value, (bool, int, str)):
            raise ValueError(
                f"default_parameters[{name!r}] の型は bool / int / float / str のいずれかです"
            )
    return items


# {
#   責務: [LlmModelProfile: 登録する1つの LLM モデルの設定を保持し、値を検証する]
#   フィールド: [
#     profile_id: プロファイルを一意に指す識別子
#     display_name: GUI などに表示する名前
#     backend: backend の識別子（例: llama_cpp / ollama）。実体は後続の Capability 側で解決する
#     model_path: モデルのパスまたはモデル名。存在確認は行わない
#     enabled: このモデル自体を使ってよいか
#     default_parameters: 既定の生成パラメータの (名前, 値) の組
#   ]
#   処理: [
#     1: 識別子・表示名・backend・モデルのパスが空でない文字列か検証する
#     2: enabled が bool か検証する
#     3: default_parameters を正規化して検証する
#   ]
#   エラー: [ValueError: いずれかの値が不正な場合]
#   補足: [
#     存在しないモデルの判定（ファイル確認）は行わない。モデルの有無は用途判定側が登録の有無で扱う。
#     default_parameters に Mapping を渡すと、名前順の組に変換して保持する。
#   ]
# }
@dataclass(frozen=True)
class LlmModelProfile:
    profile_id: str
    display_name: str
    backend: str
    model_path: str
    enabled: bool = True
    default_parameters: tuple[tuple[str, ParamValue], ...] = ()

    # {
    #   責務: [__post_init__: 生成直後に各フィールドを検証し、既定パラメータを正規化する]
    #   処理: [
    #     1: 文字列フィールドを検証する
    #     2: enabled が bool か検証する
    #     3: default_parameters を正規化して保持し直す
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_text(self.profile_id, "profile_id")
        _require_text(self.display_name, "display_name")
        _require_text(self.backend, "backend")
        _require_text(self.model_path, "model_path")
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled は bool で指定してください")
        # frozen のため、正規化結果は object.__setattr__ で保持し直す
        object.__setattr__(
            self,
            "default_parameters",
            _normalize_default_parameters(self.default_parameters),
        )
