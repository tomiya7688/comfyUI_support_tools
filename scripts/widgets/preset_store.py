import json
import re
from pathlib import Path

from ..context import USER_INPUT_DIR

PRESET_SCHEMA_VERSION = 1
SCHEMA_VERSION_KEY = "schema_version"


# {
#   責務: [PresetStore: タブ別プリセットJSONの保存と読み込みを担当する]
#   フィールド: [directory: タブ用プリセットフォルダのPath]
#   処理: [schema_version付きで保存し、旧形式(キーなし)も読み込み、読込結果からschema_versionを除く]
# }
class PresetStore:
    # {
    #   責務: [タブ名に対応するプリセット保存先を決める]
    #   処理: [1: USER_INPUT_DIR/preset/<タブ名>をdirectoryへ設定する]
    #   引数: [tab_name: タブ名（フォルダ名）]
    #   戻り値: [None]
    # }
    def __init__(self, tab_name):
        self.directory = USER_INPUT_DIR / "preset" / tab_name

    # {
    #   責務: [保存済みプリセット名を一覧にする]
    #   処理: [1: フォルダが無ければ空を返す, 2: *.jsonを名前の大小を無視して並べ、拡張子を除く]
    #   引数: [self: PresetStore]
    #   戻り値: [list[str]: プリセット名の一覧]
    # }
    def names(self):
        if not self.directory.is_dir():
            return []
        return [
            path.stem
            for path in sorted(self.directory.glob("*.json"), key=lambda path: path.name.casefold())
        ]

    # {
    #   責務: [save: 設定値をschema_version付きのプリセットJSONとして保存する]
    #   処理: [1: プリセット名を安全な名前へ正規化する, 2: 空名を拒否する, 3: 予約キーを拒否する, 4: schema_versionを先頭に付けてUTF-8 JSONを書き込む]
    #   引数: [name: プリセット名, values: 保存する設定値のdict(schema_versionキーを含めないこと)]
    #   戻り値: [Path: 保存したファイルのPath]
    #   エラー: [ValueError: プリセット名が空、またはvaluesがschema_versionキーを含む場合]
    #   副作用: [タブ用フォルダを作成し、同名のJSONファイルを上書きする]
    # }
    def save(self, name, values):
        if SCHEMA_VERSION_KEY in values:
            raise ValueError(f"{SCHEMA_VERSION_KEY} は予約済みの設定名です")
        safe_name = self._safe_name(name)
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{safe_name}.json"
        document = {SCHEMA_VERSION_KEY: PRESET_SCHEMA_VERSION, **values}
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    # {
    #   責務: [load: プリセットJSONを読み込み、現行schemaの設定値dictとして返す]
    #   処理: [1: 名前を正規化してフォルダ内のpathか確認する, 2: JSONを読む, 3: dictでなければ拒否する, 4: schema_versionが存在する時だけ1からcurrentの整数か確認する, 5: schema_versionキーを除いたdictを返す]
    #   引数: [name: 読み込むプリセット名(拡張子なし)]
    #   戻り値: [dict: 設定値(schema_versionを含まない)]
    #   エラー: [ValueError: 名前が空・フォルダ外を指す・JSONがdictでない・schema_versionが不正または未対応の場合, OSError: ファイルを読めない場合]
    #   補足: [schema_versionが無い旧形式はそのまま受け付ける。欠けた項目の既定値補完は呼び出し側のタブ読込処理が行う]
    # }
    def load(self, name):
        safe_name = self._safe_name(name)
        path = (self.directory / f"{safe_name}.json").resolve()
        if path.parent != self.directory.resolve():
            raise ValueError("プリセット名が不正です")
        with path.open(encoding="utf-8") as source:
            document = json.load(source)
        if not isinstance(document, dict):
            raise ValueError("プリセットの形式が不正です")
        if SCHEMA_VERSION_KEY in document:
            version = document[SCHEMA_VERSION_KEY]
            if not isinstance(version, int) or isinstance(version, bool):
                raise ValueError(f"プリセットschema versionが不正です: {version!r}")
            if not 1 <= version <= PRESET_SCHEMA_VERSION:
                raise ValueError(f"未対応のプリセットschema versionです: {version}")
        return {key: value for key, value in document.items() if key != SCHEMA_VERSION_KEY}

    # {
    #   責務: [_safe_name: プリセット名をファイル名として安全な文字列へ正規化する]
    #   処理: [1: 前後の空白を除く, 2: ファイル名に使えない文字を_へ置換する, 3: 空なら拒否する]
    #   引数: [name: ユーザーが入力したプリセット名]
    #   戻り値: [str: 正規化済みの名前]
    #   エラー: [ValueError: 正規化後の名前が空の場合]
    # }
    @staticmethod
    def _safe_name(name):
        safe_name = re.sub(r'[\\/:*?"<>|]+', "_", name.strip())
        if not safe_name:
            raise ValueError("プリセット名を入力してください")
        return safe_name
