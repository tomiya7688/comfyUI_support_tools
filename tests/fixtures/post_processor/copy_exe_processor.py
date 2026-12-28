"""外部exe Processor の代表実装（テスト用フィクスチャ）。

入力ファイルを出力へ写し、末尾に「|exe」を追記する。
設定 fail を真にすると終了コード3で失敗し、sleep_seconds で遅延を再現する。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time


# {
#   責務: [main: 引数で受けた入出力パスと設定JSONに従って処理し、終了コードを返す]
#   処理: [1: 引数を読む, 2: 設定JSONを読む, 3: 必要なら遅延や失敗を再現する, 4: 入力を出力へ写して追記する]
#   引数: [argv: コマンドライン引数の列（省略時は sys.argv）]
#   戻り値: [code: 終了コード（0が成功）]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="copy with marker")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--settings-json", required=True)
    args = parser.parse_args(argv)
    settings = json.loads(args.settings_json)
    sleep_seconds = float(settings.get("sleep_seconds", 0))
    if sleep_seconds > 0:
        time.sleep(sleep_seconds)
    if settings.get("fail"):
        print("意図的な失敗です", file=sys.stderr)
        return 3
    shutil.copyfile(args.input, args.output)
    with open(args.output, "ab") as handle:
        handle.write(b"|exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
