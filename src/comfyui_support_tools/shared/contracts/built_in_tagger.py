"""Built-in Tagger Service の不変データ型（契約）。推論・モデル読み込み・通信は含まない。"""

from __future__ import annotations

import math
from dataclasses import dataclass

from comfyui_support_tools.shared.contracts.inspector_contracts import NormalizedTagResult


# {
# 責務: [ TaggerThresholds: backend共通のタグ採用閾値を保持し検証する ]
# フィールド: [ general: 一般タグの採用閾値, character: キャラクタータグの採用閾値 ]
# 処理: [ 1: 両閾値が有限のbool以外の数値か確認する, 2: 0以上1以下か確認する ]
# 補足: [ 範囲外・非数値は ValueError にする ]
# }
@dataclass(frozen=True)
class TaggerThresholds:
    general: float = 0.35
    character: float = 0.85

    # {
    # 責務: [ __post_init__: 閾値の型と範囲を検証する ]
    # 処理: [ 1: 各閾値を走査する, 2: 有限かつ0〜1の数値か判定する ]
    # 引数: [ なし ]
    # 戻り値: [ なし: 不正時は ValueError ]
    # エラー: [ ValueError: 閾値が不正 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (("general", self.general), ("character", self.character)):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 <= value <= 1
            ):
                raise ValueError(f"{name} threshold must be a finite number between 0 and 1")


# {
# 責務: [ TaggerBackendSpec: 登録済みbackendの識別情報とバージョンを保持する ]
# フィールド: [ backend_id: backend識別子, label: 表示名, model_id: モデル識別子, version: backend/モデルのバージョン ]
# 処理: [ 1: 各文字列フィールドが空でないか確認する ]
# 補足: [ 重みファイルのパスや端末デバイスは後続段階で扱う ]
# }
@dataclass(frozen=True)
class TaggerBackendSpec:
    backend_id: str
    label: str
    model_id: str
    version: str

    # {
    # 責務: [ __post_init__: backend仕様の必須文字列を検証する ]
    # 処理: [ 1: 各フィールドを走査する, 2: 空文字・空白のみを拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし: 不正時は ValueError ]
    # エラー: [ ValueError: 必須フィールドが空 ]
    # }
    def __post_init__(self) -> None:
        for name in ("backend_id", "label", "model_id", "version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")


# {
# 責務: [ TaggerRequest: タグ付け1件分の入力契約を保持する ]
# フィールド: [ image_ref: 画像のパスまたは識別子, backend_id: 使用するbackend識別子, thresholds: 採用閾値 ]
# 処理: [ 1: image_refとbackend_idが空でないか確認する, 2: thresholdsを検証する ]
# 補足: [ 画像の読み込みは行わない。ここでは参照文字列の形だけを検証する ]
# }
@dataclass(frozen=True)
class TaggerRequest:
    image_ref: str
    backend_id: str
    thresholds: TaggerThresholds = TaggerThresholds()

    # {
    # 責務: [ __post_init__: 要求の必須項目を検証する ]
    # 処理: [ 1: image_refを確認する, 2: backend_idを確認する, 3: thresholdsの型を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし: 不正時は ValueError ]
    # エラー: [ ValueError: 必須項目が空または型不正 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.image_ref, str) or not self.image_ref.strip():
            raise ValueError("image_ref must be a non-empty string")
        if not isinstance(self.backend_id, str) or not self.backend_id.strip():
            raise ValueError("backend_id must be a non-empty string")
        if not isinstance(self.thresholds, TaggerThresholds):
            raise ValueError("thresholds must be a TaggerThresholds")


# {
# 責務: [ BuiltInTagResult: 正規化済みタグ結果と生成元backendの情報を保持する ]
# フィールド: [ result: 正規化済みタグ結果, backend_id: 生成したbackend, model_id: 使用モデル, backend_version: backendのバージョン ]
# 処理: [ 1: 正規化結果を保持する, 2: backend/モデル/バージョンを併せて保持する ]
# 補足: [ Folder Tagger/Media Inspectorへは result を渡す ]
# }
@dataclass(frozen=True)
class BuiltInTagResult:
    result: NormalizedTagResult
    backend_id: str
    model_id: str
    backend_version: str
