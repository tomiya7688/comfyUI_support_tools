"""Attribute onedir native files to PyInstaller build sources without leaking absolute paths."""

from __future__ import annotations

import ast
import hashlib
import os
from importlib.metadata import distributions
from pathlib import Path, PurePosixPath

from packaging.utils import canonicalize_name


_CPYTHON_EXTENSION_PINS = {
    "3.10.11": {
        "_ctypes.pyd": {
            "name": "Python _ctypes",
            "related_components": [{"name": "libffi", "version": "3.3.0"}],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.10.11/Modules/_ctypes/_ctypes.c",
                "https://github.com/python/cpython/blob/v3.10.11/PCbuild/_ctypes.vcxproj",
                "https://github.com/python/cpython/blob/v3.10.11/Doc/license.rst",
            ],
        },
        "_hashlib.pyd": {
            "name": "Python _hashlib",
            "related_components": [{"name": "OpenSSL", "version": "1.1.1t"}],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.10.11/Modules/_hashopenssl.c",
                "https://github.com/python/cpython/blob/v3.10.11/PCbuild/_hashlib.vcxproj",
                "https://github.com/python/cpython/blob/v3.10.11/PCbuild/python.props",
                "https://github.com/python/cpython/blob/v3.10.11/Doc/license.rst",
            ],
        },
        "_ssl.pyd": {
            "name": "Python _ssl",
            "related_components": [{"name": "OpenSSL", "version": "1.1.1t"}],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.10.11/Modules/_ssl.c",
                "https://github.com/python/cpython/blob/v3.10.11/PCbuild/_ssl.vcxproj",
                "https://github.com/python/cpython/blob/v3.10.11/PCbuild/python.props",
                "https://github.com/python/cpython/blob/v3.10.11/Doc/license.rst",
            ],
        },
        "_overlapped.pyd": {
            "name": "Python _overlapped",
            "related_components": [],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.10.11/Modules/overlapped.c",
                "https://github.com/python/cpython/blob/v3.10.11/PCbuild/_overlapped.vcxproj",
                "https://github.com/python/cpython/blob/v3.10.11/Doc/license.rst",
            ],
        },
    },
    "3.11.18": {
        "_ctypes.pyd": {
            "name": "Python _ctypes",
            "related_components": [{"name": "libffi", "version": "3.4.4"}],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.11.18/Modules/_ctypes/_ctypes.c",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/_ctypes.vcxproj",
                "https://github.com/python/cpython/blob/v3.11.18/Doc/license.rst",
            ],
        },
        "_hashlib.pyd": {
            "name": "Python _hashlib",
            "related_components": [{"name": "OpenSSL", "version": "3.0.15"}],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.11.18/Modules/_hashopenssl.c",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/_hashlib.vcxproj",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/python.props",
                "https://github.com/python/cpython/blob/v3.11.18/Doc/license.rst",
            ],
        },
        "_ssl.pyd": {
            "name": "Python _ssl",
            "related_components": [{"name": "OpenSSL", "version": "3.0.15"}],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.11.18/Modules/_ssl.c",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/_ssl.vcxproj",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/python.props",
                "https://github.com/python/cpython/blob/v3.11.18/Doc/license.rst",
            ],
        },
        "_overlapped.pyd": {
            "name": "Python _overlapped",
            "related_components": [],
            "source_reference_urls": [
                "https://github.com/python/cpython/blob/v3.11.18/Modules/overlapped.c",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/_overlapped.vcxproj",
                "https://github.com/python/cpython/blob/v3.11.18/Doc/license.rst",
            ],
        },
    },
}

_SUFFIXES = {".dll", ".pyd", ".exe", ".so", ".dylib"}


# {
# 責務: [ _key: fileを同一性比較用のkeyに変換する ]
# 処理: [ 1: 絶対pathへ解決する, 2: 正規化して大文字小文字を無視する ]
# 引数: [ path: 対象file ]
# 戻り値: [ key: 比較用文字列 ]
# }
def _key(path: Path) -> str:
    return os.path.normcase(str(path.resolve())).casefold()


# {
# 責務: [ _within: pathが指定rootの配下か判定する ]
# 処理: [ 1: rootが無ければfalse, 2: 両方を絶対pathにしてrelative_toを試す, 3: 配下ならtrueを返す ]
# 引数: [ path: 判定するpath, root: 基準root（None可） ]
# 戻り値: [ within: 配下ならtrue ]
# }
def _within(path: Path, root: Path | None) -> bool:
    if root is None:
        return False
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


# {
# 責務: [ _load_sources: PyInstaller COLLECT tableから配布物の元pathを読む ]
# 処理: [ 1: tableが無ければ空を返す, 2: tableをliteralとして読む, 3: 対応suffixの項目を配布名をkeyにして集める ]
# 引数: [ toc_path: COLLECT tableのpath（None可） ]
# 戻り値: [ sources: 配布名をkeyとする(元path, typecode)の辞書 ]
# エラー: [ RuntimeError: tableを解析できない ]
# 副作用: [ tableファイルを読む ]
# }
def _load_sources(toc_path: Path | None) -> dict[str, tuple[Path, str]]:
    if toc_path is None or not toc_path.is_file():
        return {}
    try:
        entries = ast.literal_eval(toc_path.read_text(encoding="utf-8"))[0]
    except (OSError, SyntaxError, ValueError, TypeError, IndexError) as error:
        raise RuntimeError("Unable to parse PyInstaller COLLECT table") from error
    return {
        str(item[0]).replace("\\", "/").casefold(): (Path(item[1]), str(item[2]))
        for item in entries
        if isinstance(item, tuple)
        and len(item) >= 3
        and PurePosixPath(str(item[0]).replace("\\", "/")).suffix.lower() in _SUFFIXES
    }


# {
# 責務: [ _package_owners: site-packagesのfileとPython distributionの対応を作る ]
# 処理: [ 1: site-packages内のdistributionを列挙する, 2: 対応suffixのfileを実在確認する, 3: fileのkeyへ名前とversionを対応付ける ]
# 引数: [ site_packages: site-packages directory ]
# 戻り値: [ owners: keyをkeyとする所有者情報の辞書 ]
# }
def _package_owners(site_packages: Path) -> dict[str, dict]:
    owners = {}
    for item in distributions(path=[str(site_packages)]):
        name = item.metadata.get("Name")
        if not name:
            continue
        for entry in item.files or ():
            if PurePosixPath(str(entry).replace("\\", "/")).suffix.lower() not in _SUFFIXES:
                continue
            source = Path(item.locate_file(entry))
            if source.is_file():
                owners.setdefault(_key(source), {"name": name, "version": item.version})
    return owners


# {
# 責務: [ _license_component: 名前に一致するlicense構成要素を返す ]
# 処理: [ 1: 名前を正規化する, 2: 正規化名が一致する要素を最初に返す ]
# 引数: [ name: 構成要素名, components: 構成要素のlist ]
# 戻り値: [ component: 一致した構成要素、無ければNone ]
# }
def _license_component(name: str, components: list[dict]) -> dict | None:
    canonical = canonicalize_name(name)
    return next(
        (item for item in components if canonicalize_name(item.get("name", "")) == canonical),
        None,
    )


# {
# 責務: [ _source_hint: 元fileのdirectoryから機密性の低い末尾の名前を作る ]
# 処理: [ 1: 固有のuser名などの部分を除く, 2: 残りの末尾3要素を連結する ]
# 引数: [ source: 元file path ]
# 戻り値: [ hint: 参照用の短い文字列 ]
# }
def _source_hint(source: Path) -> str:
    parts = [
        part
        for part in source.parent.parts
        if part.casefold() not in {"users", "tomiy", ".cache", "codex-runtimes", "dependencies"}
    ]
    return "/".join(parts[-3:])


# {
# 責務: [ _cpython_extension_attribution: CPython拡張moduleの出所情報を既知の固定値から作る ]
# 処理: [ 1: Pythonの構成要素を探す, 2: 版と一致する固定pinを探す, 3: 関連構成要素の版が一致するか確認する, 4: 出所情報を組み立てて返す ]
# 引数: [ filename: 拡張file名, components: 構成要素のlist ]
# 戻り値: [ attribution: 出所情報、無ければNone ]
# }
def _cpython_extension_attribution(filename: str, components: list[dict]) -> dict | None:
    python = _license_component("Python", components)
    if not python:
        return None

    pin = _CPYTHON_EXTENSION_PINS.get(python.get("version"), {}).get(filename)
    if not pin:
        return None

    for dependency in pin["related_components"]:
        component = _license_component(dependency["name"], components)
        if not component or component.get("version") != dependency["version"]:
            return None

    attribution = {
        "origin_type": "python-runtime-extension",
        "origin_component": pin["name"],
        "origin_version": python["version"],
        "license_files": python.get("license_files", []),
        "source_reference_urls": pin["source_reference_urls"],
        "audit_status": "origin-and-license-document-linked",
    }
    if pin["related_components"]:
        attribution["related_components"] = pin["related_components"]
    return attribution


# {
# 責務: [ _attribute: 配布物1件の出所と使用許諾情報を判定する ]
# 処理: [ 1: EXECUTABLEはPyInstaller bootloaderとして扱う, 2: site-packagesの所有者から構成要素を解決する, 3: 既知のruntime fileを対応付ける, 4: 配置場所からruntime・system・外部由来を判定する ]
# 引数: [ source: 元file path, typecode: PyInstallerのtypecode, owners: 所有者情報, components: 構成要素, site_packages: site-packages directory, python_root: Python runtime root, system_root: Windows system root（None可） ]
# 戻り値: [ attribution: 出所情報の辞書 ]
# }
def _attribute(
    source: Path,
    typecode: str,
    owners: dict[str, dict],
    components: list[dict],
    site_packages: Path,
    python_root: Path,
    system_root: Path | None,
) -> dict:
    if typecode == "EXECUTABLE":
        name = "PyInstaller bootloader"
        item = next((component for component in components if component["name"] == name), {})
        return {
            "origin_type": "build-tool-component",
            "origin_component": name,
            "origin_version": item.get("version"),
            "license_files": item.get("license_files", []),
            "audit_status": "origin-and-license-document-linked",
        }

    owner = owners.get(_key(source))
    if owner:
        name = owner["name"]
        origin_type = "python-package"
        if canonicalize_name(name) == "pyinstaller":
            parts = {part.casefold() for part in source.parts}
            name = (
                "PyInstaller bootloader" if "bootloader" in parts else "PyInstaller runtime hooks"
            )
            origin_type = "build-tool-component"
        item = _license_component(name, components)
        licenses = item.get("license_files", []) if item else []
        return {
            "origin_type": origin_type,
            "origin_component": name,
            "origin_version": owner["version"],
            "license_files": licenses,
            "audit_status": "origin-and-license-document-linked"
            if licenses
            else "license-document-not-linked",
        }

    filename = source.name.casefold()
    runtime_component_name = None
    if filename.startswith(("libcrypto-", "libssl-")):
        runtime_component_name = "OpenSSL"
    elif filename == "_asyncio.pyd":
        runtime_component_name = "Python"
    elif filename in _CPYTHON_EXTENSION_PINS.get(
        "3.10.11", {}
    ) or filename in _CPYTHON_EXTENSION_PINS.get("3.11.18", {}):
        if _within(source, python_root):
            attribution = _cpython_extension_attribution(filename, components)
            if attribution:
                return attribution
    elif filename == "_bz2.pyd":
        runtime_component_name = "bzip2"
    elif filename == "_lzma.pyd":
        runtime_component_name = "XZ Utils liblzma"
    elif filename == "_decimal.pyd":
        runtime_component_name = "libmpdec"
    elif filename == "pyexpat.pyd":
        runtime_component_name = "Expat"
    elif filename.startswith("libffi-") and filename.endswith(".dll"):
        runtime_component_name = "libffi"
    elif filename.startswith(("vcruntime", "msvcp")) and filename.endswith(".dll"):
        runtime_component_name = "Microsoft Visual C++ Runtime"
    if runtime_component_name:
        item = _license_component(runtime_component_name, components)
        if item:
            return {
                "origin_type": "native-runtime-library",
                "origin_component": runtime_component_name,
                "origin_version": item.get("version"),
                "license_files": item.get("license_files", []),
                "audit_status": item.get("audit_status", "origin-and-license-document-linked"),
            }

    if _within(source, site_packages):
        return {
            "origin_type": "python-site-packages",
            "origin_component": None,
            "origin_version": None,
            "license_files": [],
            "audit_status": "package-owner-unresolved",
        }
    if _within(source, python_root):
        name = "Tcl/Tk" if source.name.casefold().startswith(("tcl", "tk")) else "Python"
        item = next((component for component in components if component["name"] == name), {})
        return {
            "origin_type": "python-runtime",
            "origin_component": name,
            "origin_version": item.get("version"),
            "license_files": item.get("license_files", []),
            "audit_status": "runtime-origin-found-license-scope-review-required",
        }
    if _within(source, system_root):
        return {
            "origin_type": "windows-system",
            "origin_component": "Windows system binary",
            "origin_version": None,
            "license_files": [],
            "audit_status": "windows-license-review-required",
        }
    return {
        "origin_type": "external-build-environment",
        "origin_component": None,
        "origin_version": None,
        "source_hint": _source_hint(source),
        "license_files": [],
        "audit_status": "external-origin-and-license-unresolved",
    }


# {
# 責務: [ collect_native_artifact_inventory: 配布物のnative fileの出所と由来情報を一覧にする ]
# 処理: [ 1: COLLECT tableと所有者情報を読む, 2: 対象suffixのfileを昇順に走査する, 3: 元の出所を判定する（不明なら明示する）, 4: SHA-256とsizeを求める, 5: 一覧を返す ]
# 引数: [ distribution_dir: 配布directory, toc_path: COLLECT table path（None可）, components: 構成要素, site_packages: site-packages directory, python_root: Python runtime root, system_root: Windows system root（None可） ]
# 戻り値: [ artifacts: 配布物ごとの情報のlist ]
# 副作用: [ 配布directory内のfileを読む（ハッシュ計算のため） ]
# }
def collect_native_artifact_inventory(
    distribution_dir: Path,
    toc_path: Path | None,
    components: list[dict],
    site_packages: Path,
    python_root: Path,
    system_root: Path | None,
) -> list[dict]:
    sources = _load_sources(toc_path)
    owners = _package_owners(site_packages)
    artifacts = []
    for path in sorted(distribution_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _SUFFIXES:
            continue
        relative = path.relative_to(distribution_dir).as_posix()
        source_entry = sources.get(relative.casefold())
        if source_entry is None:
            origin = {
                "origin_type": "unknown",
                "origin_component": None,
                "origin_version": None,
                "license_files": [],
                "audit_status": "build-source-unavailable",
            }
        else:
            origin = _attribute(
                source_entry[0],
                source_entry[1],
                owners,
                components,
                site_packages,
                python_root,
                system_root,
            )
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        artifacts.append(
            {
                "path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": digest.hexdigest(),
                **origin,
            }
        )
    return artifacts
