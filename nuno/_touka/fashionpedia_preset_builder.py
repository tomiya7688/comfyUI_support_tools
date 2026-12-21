#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FashionpediaからToukaの強調対象参考画像とプリセットを作成する。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_ROOT = PROJECT_ROOT / "user_data" / "input" / "image" / "dataset" / "fashionpedia"
DEFAULT_PRESET_ROOT = PROJECT_ROOT / "user_data" / "input" / "preset" / "touka"
GROUPS = {
    "shirt": {"name": "Fashionpedia_シャツ・ブラウス", "object_preset": "shirt", "category_ids": {0, 1}},
    "clothing": {"name": "Fashionpedia_服・衣類", "object_preset": "clothing", "category_ids": set(range(13))},
    "pants": {"name": "Fashionpedia_パンツ・ショーツ", "object_preset": "panties", "category_ids": {6, 7}},
    "ribbon": {"name": "Fashionpedia_リボン・紐", "object_preset": "ribbon", "category_ids": {16, 25, 41}},
}


# {
# 責務: [ read_annotation: 注釈JSONを読み込み辞書として返す ]
# 処理: [ 1: UTF-8で開く, 2: JSONを読み込む, 3: 辞書であることを検査する ]
# 引数: [ path: 注釈JSONのパス ]
# 戻り値: [ data: 注釈データの辞書 ]
# エラー: [ ValueError: JSONの最上位が辞書でない場合 ]
# }
def read_annotation(path: Path) -> dict:
    with path.open(encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ValueError(f"注釈JSONの形式が不正です: {path}")
    return data


# {
# 責務: [ image_files: 指定フォルダ以下の画像ファイルを名前から引けるよう一覧にする ]
# 処理: [ 1: 配下を再帰的に走査する, 2: jpg・jpeg・png・webpの通常ファイルを選ぶ, 3: ファイル名をキーにした辞書を返す ]
# 引数: [ root: 画像を探すフォルダ ]
# 戻り値: [ files: ファイル名からパスへの辞書 ]
# }
def image_files(root: Path) -> dict[str, Path]:
    return {path.name: path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}}


# {
# 責務: [ polygon_mask: 注釈のポリゴンを切り出し領域内のL画像マスクにする ]
# 処理: [ 1: 空のマスクを作る, 2: 6点未満でないリストのポリゴンを選ぶ, 3: 切り出し原点を引いた座標で塗りつぶす ]
# 引数: [ size: マスクの大きさ（幅, 高さ）, segmentation: ポリゴンのリスト, left: 切り出しの左端, top: 切り出しの上端 ]
# 戻り値: [ mask: 0と255のL画像 ]
# }
def polygon_mask(size: tuple[int, int], segmentation: list, left: int, top: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    drawer = ImageDraw.Draw(mask)
    for polygon in segmentation:
        if not isinstance(polygon, list) or len(polygon) < 6:
            continue
        points = [(polygon[index] - left, polygon[index + 1] - top) for index in range(0, len(polygon) - 1, 2)]
        drawer.polygon(points, fill=255)
    return mask


# {
# 責務: [ crop_annotation: 注釈のbboxで画像を切り出し、ポリゴン外を透明にしてPNGで保存する ]
# 処理: [ 1: segmentationとbboxの形式を検査する, 2: bboxを画像内の整数範囲に収める, 3: RGBAで切り出す, 4: ポリゴンのマスクをアルファに設定する, 5: 保存先フォルダを作りPNGで保存する ]
# 引数: [ image_path: 元画像のパス, annotation: 注釈データ, destination: 保存先PNGのパス ]
# 戻り値: [ saved: 保存できた時はTrue、形式不正または有効領域なしはFalse ]
# 副作用: [ destination: PNG画像を書き出す, 保存先フォルダ: 存在しなければ作成する ]
# }
def crop_annotation(image_path: Path, annotation: dict, destination: Path) -> bool:
    segmentation = annotation.get("segmentation")
    bbox = annotation.get("bbox")
    if not isinstance(segmentation, list) or not isinstance(bbox, list) or len(bbox) != 4:
        return False
    with Image.open(image_path) as image:
        image = image.convert("RGBA")
        x, y, width, height = (float(value) for value in bbox)
        left = max(0, int(x)); top = max(0, int(y))
        right = min(image.width, max(left + 1, int(x + width + 0.999)))
        bottom = min(image.height, max(top + 1, int(y + height + 0.999)))
        cropped = image.crop((left, top, right, bottom))
        mask = polygon_mask(cropped.size, segmentation, left, top)
        if mask.getbbox() is None:
            return False
        cropped.putalpha(mask)
        destination.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(destination)
    return True


# {
# 責務: [ build_group: 1分類ぶんの参考画像を作り、作成件数を返す ]
# 処理: [ 1: 分類IDに該当する注釈を順に見る, 2: 画像の参照先を解決する, 3: 出力が未作成なら切り出して件数を数える, 4: 上限に達したら止める ]
# 引数: [ group_key: 分類キー, group: 分類設定, annotations: 全注釈, images: 画像ID別の情報, files: ファイル名から画像パスへの辞書, reference_root: 参考画像の保存先, limit: 作成件数の上限 ]
# 戻り値: [ count: 作成または既存と確認できた件数 ]
# 副作用: [ reference_root/分類キー: PNG画像を書き出す ]
# }
def build_group(group_key: str, group: dict, annotations: list, images: dict[int, dict], files: dict[str, Path], reference_root: Path, limit: int) -> int:
    destination = reference_root / group_key
    category_ids = group["category_ids"]
    count = 0
    for annotation in annotations:
        if annotation.get("category_id") not in category_ids:
            continue
        image_info = images.get(annotation.get("image_id"))
        image_path = files.get(image_info.get("file_name", "")) if image_info else None
        if image_path is None:
            continue
        output = destination / f"{annotation.get('id', count)}.png"
        if output.is_file() or crop_annotation(image_path, annotation, output):
            count += 1
        if count >= limit:
            break
    return count


# {
# 責務: [ preset_values: Toukaプリセットの設定値を分類ごとに組み立てる ]
# 処理: [ 1: 分類の物体プリセット名を表示名へ変換する, 2: 既定の動画設定と参考画像フォルダを並べる ]
# 引数: [ group: 分類設定, reference_dir: 参考画像のフォルダ ]
# 戻り値: [ values: プリセットの設定辞書 ]
# }
def preset_values(group: dict, reference_dir: Path) -> dict:
    return {
        "mode": "video",
        "profile": "balanced",
        "object_preset": next(label for label, value in {"服・衣類": "clothing", "シャツ・ブラウス": "shirt", "ショーツ・パンツ": "panties", "リボン・紐": "ribbon"}.items() if value == group["object_preset"]),
        "surface_preset": "自動推定",
        "cpu_cores": "",
        "preview_seconds": "5",
        "preview_start_seconds": "0",
        "roi": "",
        "input_path": "",
        "output_path": "",
        "reference_path": str(reference_dir),
        "surface_reference_path": "",
    }


# {
# 責務: [ write_preset: 分類のプリセットJSONを書き出す ]
# 処理: [ 1: 保存先フォルダを作る, 2: 設定値をJSON文字列にする, 3: UTF-8で書き込む ]
# 引数: [ preset_root: プリセットの保存先, group: 分類設定, reference_dir: 参考画像のフォルダ ]
# 戻り値: [ path: 書き出したプリセットファイルのパス ]
# 副作用: [ preset_root: 分類のプリセットJSONを書き込む ]
# }
def write_preset(preset_root: Path, group: dict, reference_dir: Path) -> Path:
    path = preset_root / f"{group['name']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(preset_values(group, reference_dir), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


# {
# 責務: [ build: Fashionpediaの注釈から全分類の参考画像とプリセットを作る ]
# 処理: [ 1: 注釈と画像フォルダの存在を確認する, 2: 注釈と画像の対応表を作る, 3: 分類ごとに参考画像を作りプリセットを書き出す ]
# 引数: [ dataset_root: Fashionpediaデータのフォルダ, preset_root: プリセットの保存先, limit: 分類ごとの上限件数 ]
# 戻り値: [ result: 分類キー・件数・プリセットパスの一覧 ]
# エラー: [ FileNotFoundError: 注釈ファイル・画像フォルダ・画像が無い場合 ]
# }
def build(dataset_root: Path, preset_root: Path, limit: int) -> list[tuple[str, int, Path]]:
    annotation_path = dataset_root / "annotations" / "instances_attributes_train2020.json"
    image_root = dataset_root / "images" / "train2020"
    if not annotation_path.is_file():
        raise FileNotFoundError(f"学習注釈が見つかりません: {annotation_path}")
    if not image_root.is_dir():
        raise FileNotFoundError(f"学習画像フォルダが見つかりません: {image_root}")
    data = read_annotation(annotation_path)
    files = image_files(image_root)
    if not files:
        raise FileNotFoundError(f"学習画像が見つかりません: {image_root}")
    images = {item["id"]: item for item in data.get("images", []) if isinstance(item, dict) and "id" in item}
    annotations = [item for item in data.get("annotations", []) if isinstance(item, dict)]
    reference_root = preset_root / "reference" / "fashionpedia"
    result = []
    for key, group in GROUPS.items():
        count = build_group(key, group, annotations, images, files, reference_root, limit)
        preset_path = write_preset(preset_root, group, reference_root / key)
        result.append((key, count, preset_path))
    return result


# {
# 責務: [ parse_args: コマンドライン引数を読み取る ]
# 処理: [ 1: データ・プリセットの保存先と上限の引数を定義する, 2: 引数を解析して返す ]
# 引数: [ ]
# 戻り値: [ args: 解析済みの引数 ]
# }
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="FashionpediaからToukaプリセットを作成")
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET_ROOT)
    parser.add_argument("--preset-root", type=Path, default=DEFAULT_PRESET_ROOT)
    parser.add_argument("--limit", type=int, default=48, help="各分類の参考画像上限")
    return parser.parse_args()


# {
# 責務: [ main: 引数に従ってプリセット作成を実行し、結果を表示する ]
# 処理: [ 1: 引数を読む, 2: 上限が1未満なら例外にする, 3: 分類ごとの件数とプリセットパスを表示する ]
# 引数: [ ]
# 戻り値: [ ]
# 副作用: [ 標準出力: 分類ごとの結果を表示する ]
# エラー: [ ValueError: --limit が1未満の場合 ]
# }
def main() -> None:
    args = parse_args()
    if args.limit <= 0:
        raise ValueError("--limit は1以上で指定してください")
    for key, count, preset_path in build(args.dataset_root, args.preset_root, args.limit):
        print(f"{key}: {count}件 / {preset_path}", flush=True)


if __name__ == "__main__":
    main()
