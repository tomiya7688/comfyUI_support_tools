"""Touka学習画面の入力検証と学習計画(JSON)の作成をTkinter非依存で行う。

学習の実行はToukaの専用環境で行うため、このモジュールは計画を作るまでを担当する。
学習側は保存された計画JSONを読み、同じ規則で再検証する。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PLAN_VERSION = 1
KIND_CLOTHING = "clothing_labels"
KIND_SYNTHETIC = "translucent_synthetic"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
ANNOTATION_RELATIVE = Path("annotations") / "instances_attributes_train2020.json"
IMAGE_RELATIVE = Path("images") / "train2020"


# {
#   責務: [フォルダの確認結果を保持する不変のデータ]
#   フィールド: [path: 確認したフォルダ, image_count: 画像件数, annotation_found: 注釈の有無, error: 問題の理由]
# }
@dataclass(frozen=True)
class FolderCheck:
    """フォルダの確認結果を表す。

    責務: 画面に表示するフォルダの件数・注釈の有無・エラーを保持する。
    フィールド:
        path: 確認したフォルダのパス（文字列）
        image_count: 見つかった画像の件数
        annotation_found: 注釈JSONが見つかったかどうか
        error: 問題がある場合の理由。問題が無ければ空文字
    副作用: なし
    エラー: なし
    補足: 不変のデータ。画面の表示と検証の両方で使う。
    """

    path: str
    image_count: int
    annotation_found: bool
    error: str


# {
#   責務: [画面で入力された学習条件をまとめる不変のデータ]
#   フィールド: [use_clothing: 通常の衣類画像を使うか, use_synthetic: 透過合成を使うか, source_dir: 透過させる画像フォルダ, material_dir: 透過素材の参考フォルダ]
# }
@dataclass(frozen=True)
class TrainingRequest:
    """画面で入力された学習条件を表す。

    責務: 学習に使う種類・フォルダ・確認チェックの値をまとめる。
    フィールド:
        use_clothing: 通常の衣類画像（透過なし）を使うか
        use_synthetic: 透過合成データを使うか
        source_dir: 透過させる画像フォルダ（Fashionpedia形式）
        material_dir: 透過素材の参考フォルダ（任意。空なら自動推定のみ）
    副作用: なし
    エラー: なし
    補足: 強調対象の参考フォルダは学習に使わないため含めない。
    """

    use_clothing: bool
    use_synthetic: bool
    source_dir: str
    material_dir: str


# {
#   責務: [inspect_source_folder: 透過させる画像フォルダの画像件数と注釈の有無を確認する]
#   処理: [1: 画像件数を数える, 2: 注釈JSONの有無を確認する, 3: 問題があれば理由を入れる]
#   引数: [path: 透過させる画像フォルダのパス]
#   戻り値: [FolderCheck: 確認結果]
# }
def inspect_source_folder(path: str) -> FolderCheck:
    if not path.strip():
        return FolderCheck(
            path="", image_count=0, annotation_found=False, error="フォルダが指定されていません"
        )
    folder = Path(path.strip())
    if not folder.is_dir():
        return FolderCheck(
            path=str(folder),
            image_count=0,
            annotation_found=False,
            error="フォルダが見つかりません",
        )
    image_root = folder / IMAGE_RELATIVE
    images = _count_images(image_root)
    annotation_found = (folder / ANNOTATION_RELATIVE).is_file()
    error = ""
    if not annotation_found:
        error = "注釈JSONが見つかりません（annotations/instances_attributes_train2020.json）"
    elif images == 0:
        error = "画像が見つかりません（images/train2020）"
    return FolderCheck(
        path=str(folder), image_count=images, annotation_found=annotation_found, error=error
    )


# {
#   責務: [inspect_material_folder: 透過素材の参考フォルダの画像件数を確認する]
#   処理: [1: フォルダの有無を確認する, 2: 画像件数を数える, 3: 画像が無ければ理由を入れる]
#   引数: [path: 透過素材の参考フォルダのパス（空なら未指定）]
#   戻り値: [FolderCheck: 確認結果。未指定の場合は件数0・エラー無し]
# }
def inspect_material_folder(path: str) -> FolderCheck:
    text = path.strip()
    if not text:
        return FolderCheck(path="", image_count=0, annotation_found=False, error="")
    folder = Path(text)
    if not folder.is_dir():
        return FolderCheck(
            path=text, image_count=0, annotation_found=False, error="フォルダが見つかりません"
        )
    images = _count_images(folder)
    error = "" if images else "画像が見つかりません"
    return FolderCheck(path=str(folder), image_count=images, annotation_found=False, error=error)


# {
#   責務: [validate_request: 学習条件の不備を画面に出せる文言の一覧にする]
#   処理: [1: 種類が1つも選ばれていないか確認する, 2: 透過合成ならフォルダと確認チェックを確認する, 3: 透過素材フォルダの問題を確認する]
#   引数: [request: 画面の入力, source: 透過させる画像フォルダの確認結果, material: 透過素材の参考フォルダの確認結果]
#   戻り値: [list[str]: 不備の文言。空なら開始できる]
# }
def validate_request(
    request: TrainingRequest, source: FolderCheck, material: FolderCheck
) -> list[str]:
    errors: list[str] = []
    if not (request.use_clothing or request.use_synthetic):
        errors.append("学習データの種類を1つ以上選んでください")
    if not request.source_dir.strip():
        errors.append("透過させる画像フォルダを指定してください")
    elif source.error:
        errors.append(f"透過させる画像フォルダ: {source.error}")
    if material.error:
        errors.append(f"透過素材の参考フォルダ: {material.error}")
    return errors


# {
#   責務: [build_plan: 検証済みの学習条件を学習側が読む計画(JSON用の辞書)にする]
#   処理: [1: 種類の有無を辞書にする, 2: フォルダのパスを絶対パスにする, 3: バージョンと確認結果を付ける]
#   引数: [request: 検証済みの学習条件]
#   戻り値: [dict: JSONへ保存できる計画]
# }
def build_plan(request: TrainingRequest) -> dict:
    material = (
        str(Path(request.material_dir.strip()).resolve()) if request.material_dir.strip() else ""
    )
    return {
        "version": PLAN_VERSION,
        "kinds": {KIND_CLOTHING: request.use_clothing, KIND_SYNTHETIC: request.use_synthetic},
        "source_dir": str(Path(request.source_dir.strip()).resolve()),
        "material_dir": material,
    }


# {
#   責務: [write_plan: 学習計画を指定のJSONファイルへ保存する]
#   処理: [1: 保存先フォルダを作る, 2: UTF-8のJSONとして書き出す]
#   引数: [plan: build_planが作った辞書, path: 保存先のファイルパス]
#   戻り値: [Path: 保存したファイルのパス]
# }
def write_plan(plan: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


# {
#   責務: [_count_images: フォルダ直下（再帰）の対応画像の件数を数える]
#   処理: [1: フォルダが無ければ0を返す, 2: 拡張子が対応する画像を数える]
#   引数: [folder: 数えるフォルダ]
#   戻り値: [int: 画像の件数]
# }
def _count_images(folder: Path) -> int:
    if not folder.is_dir():
        return 0
    return sum(
        1 for item in folder.rglob("*") if item.is_file() and item.suffix.lower() in IMAGE_SUFFIXES
    )
