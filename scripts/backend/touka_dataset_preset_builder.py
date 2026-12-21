from __future__ import annotations

from pathlib import Path


# {
# 責務: [ ToukaDatasetPresetBuilder: 検証済みの参考画像フォルダから名前付きTouka presetを作る ]
# フィールド: [ IMAGE_SUFFIXES: 対応画像の拡張子一覧 ]
# 処理: [ 1: 参考画像フォルダの画像数を数える, 2: 画像が無ければ例外にする, 3: 既定値を加えてpresetの値を組み立てる ]
# }
class ToukaDatasetPresetBuilder:
    """Create a named Touka preset from a validated reference-image dataset."""

    IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

    # {
    # 責務: [ image_count: 参考画像フォルダ内の対応画像数を数える ]
    # 処理: [ 1: フォルダの存在を確認する, 2: 再帰的にファイルを列挙する, 3: 対応拡張子の画像数を返す ]
    # 引数: [ reference_dir: 参考画像フォルダのパス ]
    # 戻り値: [ count: 対応画像の数 ]
    # エラー: [ ValueError: フォルダが無い場合 ]
    # }
    def image_count(self, reference_dir: str) -> int:
        directory = Path(reference_dir)
        if not directory.is_dir():
            raise ValueError(f"参考画像フォルダが見つかりません: {directory}")
        return sum(1 for path in directory.rglob("*") if path.is_file() and path.suffix.lower() in self.IMAGE_SUFFIXES)

    # {
    # 責務: [ values: 参考画像フォルダからTouka presetの設定値を作る ]
    # 処理: [ 1: 対応画像が1枚以上あるか確認する, 2: 既定の設定値と指定値を辞書にまとめる, 3: 参考画像パスを設定する, 4: 辞書を返す ]
    # 引数: [ reference_dir: 参考画像フォルダのパス, object_preset: 対象物のpreset名 ]
    # 戻り値: [ values: preset設定値の辞書 ]
    # エラー: [ ValueError: 対応画像が1枚もない場合 ]
    # }
    def values(self, reference_dir: str, object_preset: str) -> dict[str, str]:
        if self.image_count(reference_dir) < 1:
            raise ValueError("参考画像フォルダに対応画像がありません")
        return {
            "mode": "video", "profile": "balanced", "object_preset": object_preset,
            "surface_preset": "自動推定", "cpu_cores": "", "preview_seconds": "5",
            "preview_start_seconds": "0", "roi": "", "input_path": "", "output_path": "",
            "reference_path": str(Path(reference_dir)), "surface_reference_path": "",
        }
