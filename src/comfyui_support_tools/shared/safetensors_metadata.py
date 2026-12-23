"""Read the small JSON header from a safetensors model file."""

from __future__ import annotations

import json
import struct
from pathlib import Path


_MAX_HEADER_BYTES = 64 * 1024 * 1024


# {
# 責務: [ SafetensorsMetadataError: safetensorsヘッダの欠損・不正・上限超過を表す例外 ]
# フィールド: [ なし ]
# }
class SafetensorsMetadataError(ValueError):
    """Raised when a safetensors header is missing, malformed, or too large."""


# {
# 責務: [ _read_header: safetensorsのJSONヘッダだけを上限付きで読む ]
# 処理: [ 1: 先頭8byteのヘッダ長を読む, 2: 0または上限超過なら例外にする, 3: ヘッダ本体をJSONとして読み、objectであることを確認する ]
# 引数: [ path: safetensorsファイルのパス ]
# 戻り値: [ header: ヘッダのdict（テンソル本体は読まない） ]
# }
def _read_header(path: str | Path) -> dict:
    """Read only the bounded JSON header, never the tensor payload."""
    model_path = Path(path)
    try:
        with model_path.open("rb") as model_file:
            length_bytes = model_file.read(8)
            if len(length_bytes) != 8:
                raise SafetensorsMetadataError("file is shorter than the 8-byte header length")
            header_length = struct.unpack("<Q", length_bytes)[0]
            if header_length == 0:
                raise SafetensorsMetadataError("header length is zero")
            if header_length > _MAX_HEADER_BYTES:
                raise SafetensorsMetadataError(
                    f"header length {header_length} exceeds the {_MAX_HEADER_BYTES}-byte limit"
                )
            header_bytes = model_file.read(header_length)
    except OSError as exc:
        raise SafetensorsMetadataError(f"cannot read {model_path}: {exc}") from exc

    if len(header_bytes) != header_length:
        raise SafetensorsMetadataError("file ended before the complete header was read")
    try:
        header = json.loads(header_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SafetensorsMetadataError(f"header is not valid JSON: {exc}") from exc
    if not isinstance(header, dict):
        raise SafetensorsMetadataError("header JSON must be an object")
    return header


# {
# 責務: [ _text_metadata: ヘッダの__metadata__を文字列のdictとして取り出す ]
# 処理: [ 1: __metadata__がobjectか確認する, 2: キーと値がすべて文字列か確認する, 3: dictを返す ]
# 引数: [ header: ヘッダのdict ]
# 戻り値: [ metadata: 文字列のdict ]
# }
def _text_metadata(header: dict) -> dict[str, str]:
    metadata = header.get("__metadata__", {})
    if not isinstance(metadata, dict):
        raise SafetensorsMetadataError("__metadata__ must be an object")
    if any(not isinstance(key, str) or not isinstance(value, str) for key, value in metadata.items()):
        raise SafetensorsMetadataError("safetensors metadata keys and values must be strings")
    return metadata


# {
# 責務: [ read_safetensors_metadata: テンソル重みを読まずにテキストmetadataを読む ]
# 処理: [ 1: _read_headerでヘッダを読む, 2: _text_metadataで検証して返す ]
# 引数: [ path: safetensorsファイルのパス ]
# 戻り値: [ metadata: 文字列のdict ]
# }
def read_safetensors_metadata(path: str | Path) -> dict[str, str]:
    """Read text metadata without loading tensor weights into memory."""
    return _text_metadata(_read_header(path))


# {
# 責務: [ read_safetensors_evidence: 1回のヘッダ読込でmetadataと形状の記述子を取り出す ]
# 処理: [ 1: ヘッダを読む, 2: metadataを検証する, 3: 各テンソルのshape（非負整数のlist）を検証しtupleにする, 4: 両方を返す ]
# 引数: [ path: safetensorsファイルのパス ]
# 戻り値: [ evidence: (metadata, テンソル名から形状への対応) ]
# }
def read_safetensors_evidence(path: str | Path) -> tuple[dict[str, str], dict[str, tuple[int, ...]]]:
    """Read metadata and shape descriptors with a single bounded header read."""
    header = _read_header(path)
    metadata = _text_metadata(header)
    shapes = {}
    for name, descriptor in header.items():
        if name == "__metadata__":
            continue
        shape = descriptor.get("shape") if isinstance(descriptor, dict) else None
        if not isinstance(shape, list) or any(type(dimension) is not int or dimension < 0 for dimension in shape):
            raise SafetensorsMetadataError(f"invalid tensor shape descriptor: {name}")
        shapes[name] = tuple(shape)
    return metadata, shapes
