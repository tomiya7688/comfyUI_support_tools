import json
import re
from pathlib import Path

from ..context import USER_INPUT_DIR

PRESET_SCHEMA_VERSION = 1
SCHEMA_VERSION_KEY = "schema_version"


class PresetStore:
    """タブ別プリセットJSONの保存と読み込みを担当する。

    保存時は schema_version を先頭キーとして書き、読込時は旧形式(キーなし)もそのまま受け付ける。
    呼び出し側へ返す値は従来どおり設定値のdictだけで、schema_version は含めない。
    """

    def __init__(self, tab_name):
        self.directory = USER_INPUT_DIR / "preset" / tab_name

    def names(self):
        if not self.directory.is_dir():
            return []
        return [
            path.stem
            for path in sorted(self.directory.glob("*.json"), key=lambda path: path.name.casefold())
        ]

    # {
    #   責務: [save: 設定値をschema_version付きのプリセットJSONとして保存する]
    #   処理: [1: プリセット名を安全な名前へ正規化する, 2: 空名を拒否する, 3: schema_versionを先頭に付けてUTF-8 JSONを書き込む]
    #   引数: [name: プリセット名, values: 保存する設定値のdict(schema_versionキーを含めないこと)]
    #   戻り値: [Path: 保存したファイルのPath]
    #   エラー: [ValueError: プリセット名が空、またはvaluesがschema_versionキーを含む場合]
    #   副作用: [タブ用フォルダを作成し、同名のJSONファイルを上書きする]
    # }
    def save(self, name, values):
        if SCHEMA_VERSION_KEY in values:
            raise ValueError(f"{SCHEMA_VERSION_KEY} は予約済みの設定名です")
        safe_name = re.sub(r'[\\/:*?"<>|]+', "_", name.strip())
        if not safe_name:
            raise ValueError("プリセット名を入力してください")
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{safe_name}.json"
        document = {SCHEMA_VERSION_KEY: PRESET_SCHEMA_VERSION, **values}
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    # {
    #   責務: [load: プリセットJSONを読み込み、現行schemaの設定値dictとして返す]
    #   処理: [1: JSONを読む, 2: dictでなければ拒否する, 3: schema_versionがなければ旧形式として扱う, 4: 現行より新しいversionを拒否する, 5: schema_versionキーを除いたdictを返す]
    #   引数: [name: 読み込むプリセット名(拡張子なし)]
    #   戻り値: [dict: 設定値(schema_versionを含まない)]
    #   エラー: [ValueError: JSONがdictでない、またはschema_versionが未対応の場合, OSError: ファイルを読めない場合]
    #   補足: [欠けた項目の既定値補完は呼び出し側のタブ読込処理が行う]
    # }
    def load(self, name):
        path = self.directory / f"{name}.json"
        with path.open(encoding="utf-8") as source:
            document = json.load(source)
        if not isinstance(document, dict):
            raise ValueError("プリセットの形式が不正です")
        version = document.get(SCHEMA_VERSION_KEY, 0)
        if (
            not isinstance(version, int)
            or isinstance(version, bool)
            or version > PRESET_SCHEMA_VERSION
        ):
            raise ValueError(f"未対応のプリセットschema versionです: {version}")
        return {key: value for key, value in document.items() if key != SCHEMA_VERSION_KEY}
