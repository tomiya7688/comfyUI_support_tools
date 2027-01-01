from __future__ import annotations

import json
from pathlib import Path

from comfyui_support_tools.shared.contracts.application_models import ApplicationConfig


# {
# 責務: [ 設定JSONを読み込みApplicationConfigを作る ]
# 処理: [ 1: JSONファイルをUTF-8で読む, 2: nameとversionを取り出し既定値で補う, 3: ApplicationConfigを作って返す ]
# 引数: [ path: 設定JSONのパス ]
# 戻り値: [ ApplicationConfig: 読み込んだ設定 ]
# }
def load_application_config(path: Path) -> ApplicationConfig:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return ApplicationConfig(
        name=str(payload.get("name", "ComfyUI Support Tools")),
        version=str(payload.get("version", "0")),
    )
