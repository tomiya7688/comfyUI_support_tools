"""Collect the license texts for the exact runtime dependency closure in a build."""

from __future__ import annotations

import json
import os
import shutil
import sys
import sysconfig
from importlib.metadata import Distribution, PackageNotFoundError, distribution, distributions
from pathlib import Path, PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

try:
    from .native_artifact_inventory import collect_native_artifact_inventory
except ImportError:  # Support direct script execution from tools/build.
    from native_artifact_inventory import collect_native_artifact_inventory


_LICENSE_PREFIXES = ("LICENSE", "NOTICE", "COPYING", "COPYRIGHT")
_CPYTHON_LIBFFI_PINS = {
    "3.10.11": {
        "version": "3.3.0",
        "source_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/python.props",
        "source_script_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/get_externals.bat",
    },
    "3.11.18": {
        "version": "3.4.4",
        "source_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/python.props",
        "source_script_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/get_externals.bat",
    },
}
_CPYTHON_OPENSSL_PINS = {
    "3.10.11": {
        "version": "1.1.1t",
        "source_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/python.props",
        "source_script_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/get_externals.bat",
        "upstream_source_url": "https://github.com/openssl/openssl/releases/tag/openssl-1.1.1t",
    },
    "3.11.18": {
        "version": "3.0.15",
        "source_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/python.props",
        "source_script_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/get_externals.bat",
        "upstream_source_url": "https://github.com/openssl/openssl/releases/tag/openssl-3.0.15",
    },
}
_CPYTHON_BZIP2_PINS = {
    "3.10.11": {
        "version": "1.0.8",
        "source_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/readme.txt",
        "source_script_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/python.props",
    },
    "3.11.18": {
        "version": "1.0.8",
        "source_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/readme.txt",
        "source_script_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/python.props",
    },
}
_CPYTHON_LIBLZMA_PINS = {
    "3.10.11": {
        "version": "5.2.5",
        "source_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/python.props",
        "source_script_url": "https://github.com/python/cpython/blob/v3.10.11/PCbuild/get_externals.bat",
    },
    "3.11.18": {
        "version": "5.2.5",
        "source_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/python.props",
        "source_script_url": "https://github.com/python/cpython/blob/v3.11.18/PCbuild/get_externals.bat",
    },
}
_CPYTHON_LIBMPDEC_PINS = {
    "3.10.11": {
        "version": "2.5.1",
        "source_url": "https://github.com/python/cpython/issues/85541",
        "source_file_url": "https://github.com/python/cpython/tree/v3.10.11/Modules/_decimal/libmpdec",
        "license_url": "https://raw.githubusercontent.com/python/cpython/v3.10.11/Doc/license.rst",
    },
    "3.11.18": {
        "version": "2.5.1",
        "source_url": "https://github.com/python/cpython/tree/v3.11.18/Modules/_decimal/libmpdec",
        "source_file_url": "https://github.com/python/cpython/blob/v3.11.18/Modules/_decimal/libmpdec/mpdecimal.h",
        "license_url": "https://raw.githubusercontent.com/python/cpython/v3.11.18/Doc/license.rst",
    },
}
_CPYTHON_EXPAT_PINS = {
    "3.10.11": {
        "version": "2.5.0",
        "source_url": "https://raw.githubusercontent.com/python/cpython/v3.10.11/Modules/expat/expat.h",
        "license_url": "https://raw.githubusercontent.com/python/cpython/v3.10.11/Doc/license.rst",
    },
    "3.11.18": {
        "version": "2.9.0",
        "source_url": "https://raw.githubusercontent.com/python/cpython/v3.11.18/Modules/expat/expat.h",
        "license_url": "https://raw.githubusercontent.com/python/cpython/v3.11.18/Doc/license.rst",
    },
}
_EXTERNAL_COMPONENTS = (
    ("ComfyUI", "application"),
    ("WebUI1111", "application"),
    ("PixAI Tagger", "backend"),
    ("TagGUI", "application"),
    ("Ollama", "service"),
    ("FFmpeg", "binary"),
    ("7-Zip", "binary"),
    ("AI model weights", "model-weights"),
)


# {
#   責務: 実行環境の site-packages ディレクトリを返す。
#   処理: [
#     1: sysconfig の purelib を返す（Windows では従来の sys.prefix/Lib/site-packages と同じ場所）
#   ]
#   引数: []
#   戻り値: [site-packages の Path]
#   副作用: なし
#   エラー: なし
#   補足: Linux の venv では lib/pythonX.Y/site-packages を指すため、Windows 固定の配置を前提にしない。
# }
def _site_packages() -> Path:
    # 実行環境の純Pythonパッケージの配置先を、OS の配置規則に合わせて返す
    return Path(sysconfig.get_path("purelib"))


# {
# 責務: [ _external_components: 配布物に含めない外部構成要素の情報を作る ]
# 処理: [ 1: _EXTERNAL_COMPONENTSを順に読む, 2: 未配布・未監査として固定項目を作る ]
# 引数: []
# 戻り値: [ components: 外部構成要素の辞書のlist ]
# }
def _external_components() -> list[dict]:
    return [
        {
            "name": name,
            "component_type": component_type,
            "distribution_status": "external-only",
            "version": None,
            "license_metadata": None,
            "source_urls": [],
            "license_files": [],
            "audit_status": "not-audited-by-this-artifact",
            "note": "Version and license depend on the separately installed or user-provided copy; this artifact does not redistribute it.",
        }
        for name, component_type in _EXTERNAL_COMPONENTS
    ]


# {
# 責務: [ _runtime_dependency_names: requirementsから推移的な実行時依存を解決する ]
# 処理: [ 1: site-packagesの配布を名前で索引化する, 2: requirements-kadoka-tools.txtの要求名を集める, 3: 依存を辿り未導入なら失敗させる, 4: 名前順の配布一覧を返す ]
# 引数: [ root: repository root ]
# 戻り値: [ items: Distributionのlist ]
# エラー: [ RuntimeError: 実行時依存が未インストール ]
# 副作用: [ requirements-kadoka-tools.txtを読む ]
# }
def _runtime_dependency_names(root: Path) -> list[str]:
    site_packages = _site_packages()
    available = {
        canonicalize_name(item.metadata["Name"]): item
        for item in distributions(path=[str(site_packages)])
        if item.metadata.get("Name")
    }
    requirements_file = root / "requirements-kadoka-tools.txt"
    pending = set()
    for raw_line in requirements_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if line and not line.startswith(("-", ".")):
            pending.add(canonicalize_name(Requirement(line).name))

    resolved = {}
    while pending:
        name = pending.pop()
        if name in resolved:
            continue
        item = available.get(name)
        if item is None:
            raise RuntimeError(f"Runtime dependency is not installed: {name}")
        resolved[name] = item
        for raw_requirement in item.requires or ():
            requirement = Requirement(raw_requirement)
            if requirement.marker is None or requirement.marker.evaluate():
                dependency = canonicalize_name(requirement.name)
                if dependency not in resolved:
                    pending.add(dependency)
    return [resolved[name] for name in sorted(resolved)]


# {
# 責務: [ _license_files: 配布物のLICENSE・NOTICE系fileを集める ]
# 処理: [ 1: 配布fileのうちlicense系の接頭辞を持つものを選ぶ, 2: 上位参照を含むpathを除く, 3: 実在するfileを集める, 4: 1件も無ければ失敗させる ]
# 引数: [ item: 配布物, site_packages: site-packages directory（現在の判定では未使用） ]
# 戻り値: [ files: license fileのpathのlist ]
# エラー: [ RuntimeError: license fileが1件も無い ]
# }
def _license_files(item: Distribution, site_packages: Path) -> list[Path]:
    result = []
    for entry in item.files or ():
        relative = PurePosixPath(str(entry).replace("\\", "/"))
        if ".." in relative.parts or not relative.name.upper().startswith(_LICENSE_PREFIXES):
            continue
        source = Path(item.locate_file(entry))
        if source.is_file():
            result.append(source)
    if not result:
        raise RuntimeError(
            f"No license or notice files found for {item.metadata['Name']} {item.version}"
        )
    return result


# {
# 責務: [ _license_metadata: 配布物のLicense欄とclassifierを取り出す ]
# 処理: [ 1: License欄の最初の空でない行を取る, 2: License ::のclassifierの末尾を集める, 3: 両方を辞書で返す ]
# 引数: [ item: 配布物 ]
# 戻り値: [ metadata: metadataとclassifiersを持つ辞書 ]
# }
def _license_metadata(item: Distribution) -> dict:
    label = item.metadata.get("License", "")
    label = next((line.strip() for line in label.splitlines() if line.strip()), "")
    classifiers = [
        value.rsplit(" :: ", 1)[-1]
        for value in item.metadata.get_all("Classifier", [])
        if value.startswith("License ::")
    ]
    return {"metadata": label or None, "classifiers": classifiers}


# {
# 責務: [ _copy_python_package_licenses: 配布物のlicense fileを配布先へコピーする ]
# 処理: [ 1: _license_filesで対象fileを得る, 2: site-packages相対の配置先を作る, 3: 親directoryを作ってコピーする, 4: 配布先からの相対pathを集める ]
# 引数: [ item: 配布物, site_packages: site-packages directory, target: 配布directory ]
# 戻り値: [ copied: 配布directoryからの相対pathのlist ]
# 副作用: [ target配下にdirectoryとlicense fileを作成しコピーする ]
# }
def _copy_python_package_licenses(
    item: Distribution, site_packages: Path, target: Path
) -> list[str]:
    package_name = canonicalize_name(item.metadata["Name"])
    copied = []
    for source in _license_files(item, site_packages):
        relative = source.relative_to(site_packages)
        destination = target / "licenses" / "python_packages" / package_name / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.append(destination.relative_to(target).as_posix())
    return copied


# {
# 責務: [ _project_urls: 配布物のProject-URL欄を返す ]
# 処理: [ 1: Project-URLを全件取得する ]
# 引数: [ item: 配布物 ]
# 戻り値: [ urls: URL文字列のlist ]
# }
def _project_urls(item: Distribution) -> list[str]:
    return item.metadata.get_all("Project-URL", [])


# {
# 責務: [ _pyinstaller_components: 実行fileに組み込まれたPyInstaller部品の情報を作る ]
# 処理: [ 1: pyinstaller配布を探す, 2: license fileを配布先へコピーする, 3: 共通項目を作る, 4: bootloaderとruntime hooksの2件を返す ]
# 引数: [ site_packages: site-packages directory, distribution_dir: 配布directory ]
# 戻り値: [ components: 2件の構成要素のlist ]
# エラー: [ RuntimeError: PyInstallerが未インストール ]
# 副作用: [ license fileを配布directory配下へコピーする ]
# }
def _pyinstaller_components(site_packages: Path, distribution_dir: Path) -> list[dict]:
    """Record PyInstaller code that is incorporated into the frozen executable."""
    try:
        pyinstaller = distribution("pyinstaller")
    except PackageNotFoundError as error:
        raise RuntimeError(
            "PyInstaller is required to audit the onedir bootloader license"
        ) from error
    license_files = _copy_python_package_licenses(pyinstaller, site_packages, distribution_dir)
    project_urls = _project_urls(pyinstaller)
    common = {
        "distribution_status": "bundled-component",
        "version": pyinstaller.version,
        "source_urls": project_urls,
        "license_files": license_files,
    }
    return [
        {
            "name": "PyInstaller bootloader",
            "component_type": "executable-bootloader",
            "license_metadata": "GPL-2.0-or-later WITH Bootloader-exception",
            **common,
        },
        {
            "name": "PyInstaller runtime hooks",
            "component_type": "runtime-hooks",
            "license_metadata": "Apache-2.0",
            **common,
        },
    ]


# {
# 責務: [ _python_native_components: Pythonが同梱するnative libraryの情報を作る ]
# 処理: [ 1: 配布directory内のfile名を集める, 2: OpenSSL・libffi・bzip2・liblzma・libmpdec・Expat・VC runtimeの有無を判定する, 3: 版を固定pin表から引き、無ければ版未解決として記録する, 4: 構成要素のlistを返す ]
# 引数: [ distribution_dir: 配布directory, python_license: Python license fileの配布先相対path, python_version: Python版（Noneなら実行中の版） ]
# 戻り値: [ components: 構成要素のlist ]
# }
def _python_native_components(
    distribution_dir: Path,
    python_license: str,
    python_version: str | None = None,
) -> list[dict]:
    """Describe separately identifiable native libraries shipped by Python."""
    names = {path.name.casefold() for path in distribution_dir.rglob("*") if path.is_file()}
    license_files = [python_license]
    components = []

    if any(name.startswith(("libcrypto-", "libssl-")) for name in names):
        import ssl

        fields = ssl.OPENSSL_VERSION.split()
        version = fields[1] if len(fields) > 1 and fields[0] == "OpenSSL" else None
        pinned_build = _CPYTHON_OPENSSL_PINS.get(python_version or sys.version.split()[0])
        if pinned_build:
            version = pinned_build["version"]
        openssl = {
            "name": "OpenSSL",
            "component_type": "native-runtime-library",
            "distribution_status": "bundled",
            "version": version,
            "license_metadata": "OpenSSL License AND Original SSLeay License",
            "source_urls": ["https://www.openssl.org/"],
            "license_files": license_files,
        }
        if pinned_build:
            openssl["version_source_urls"] = [
                pinned_build["source_url"],
                pinned_build["source_script_url"],
                pinned_build["upstream_source_url"],
            ]
        elif version is None:
            openssl["audit_status"] = "upstream-version-unresolved"
        components.append(openssl)

    if any(name.startswith("libffi-") and name.endswith(".dll") for name in names):
        pinned_build = _CPYTHON_LIBFFI_PINS.get(python_version or sys.version.split()[0])
        libffi = {
            "name": "libffi",
            "component_type": "native-runtime-library",
            "distribution_status": "bundled",
            "version": pinned_build["version"] if pinned_build else None,
            "license_metadata": "libffi license (included in Python LICENSE.txt)",
            "source_urls": ["https://github.com/libffi/libffi"],
            "license_files": license_files,
        }
        if pinned_build:
            libffi["version_source_urls"] = [
                pinned_build["source_url"],
                pinned_build["source_script_url"],
            ]
        else:
            libffi["audit_status"] = "upstream-version-unresolved"
        components.append(libffi)

    if "_bz2.pyd" in names:
        pinned_build = _CPYTHON_BZIP2_PINS.get(python_version or sys.version.split()[0])
        bzip2 = {
            "name": "bzip2",
            "component_type": "native-runtime-library",
            "distribution_status": "bundled",
            "version": pinned_build["version"] if pinned_build else None,
            "license_metadata": "bzip2/libbzip2 license (included in Python LICENSE.txt)",
            "source_urls": ["https://sourceware.org/bzip2/"],
            "license_files": license_files,
        }
        if pinned_build:
            bzip2["version_source_urls"] = [
                pinned_build["source_url"],
                pinned_build["source_script_url"],
            ]
        else:
            bzip2["audit_status"] = "upstream-version-unresolved"
        components.append(bzip2)

    if "_lzma.pyd" in names:
        pinned_build = _CPYTHON_LIBLZMA_PINS.get(python_version or sys.version.split()[0])
        liblzma = {
            "name": "XZ Utils liblzma",
            "component_type": "native-runtime-library",
            "distribution_status": "bundled",
            "version": pinned_build["version"] if pinned_build else None,
            "license_metadata": None,
            "source_urls": ["https://tukaani.org/xz/"],
            "license_files": [],
        }
        if pinned_build:
            liblzma["license_metadata"] = (
                "Public domain for upstream liblzma source (compiled binary scope review required)"
            )
            liblzma["license_reference_urls"] = [
                "https://raw.githubusercontent.com/tukaani-project/xz/v5.2.5/COPYING"
            ]
            liblzma["version_source_urls"] = [
                pinned_build["source_url"],
                pinned_build["source_script_url"],
            ]
            liblzma["audit_status"] = "compiled-binary-toolchain-scope-review-required"
        else:
            liblzma["audit_status"] = "upstream-version-unresolved"
        components.append(liblzma)

    if "_decimal.pyd" in names:
        pinned_build = _CPYTHON_LIBMPDEC_PINS.get(python_version or sys.version.split()[0])
        libmpdec = {
            "name": "libmpdec",
            "component_type": "native-runtime-library",
            "distribution_status": "bundled",
            "version": pinned_build["version"] if pinned_build else None,
            "license_metadata": "Python Software Foundation License Agreement AND BSD-2-Clause (libmpdec)",
            "source_urls": ["https://www.bytereef.org/mpdecimal/"],
            "license_files": ["licenses/Python/LICENSE.txt", "licenses/libmpdec/LICENSE.txt"]
            if pinned_build
            else [],
        }
        if pinned_build:
            libmpdec["version_source_urls"] = [
                pinned_build["source_url"],
                pinned_build["source_file_url"],
            ]
            libmpdec["license_reference_urls"] = [pinned_build["license_url"]]
        else:
            libmpdec["license_metadata"] = None
            libmpdec["audit_status"] = "upstream-version-unresolved"
        components.append(libmpdec)

    if "pyexpat.pyd" in names:
        pinned_build = _CPYTHON_EXPAT_PINS.get(python_version or sys.version.split()[0])
        expat = {
            "name": "Expat",
            "component_type": "native-runtime-library",
            "distribution_status": "bundled",
            "version": pinned_build["version"] if pinned_build else None,
            "license_metadata": "Python Software Foundation License Agreement AND MIT (Expat)",
            "source_urls": ["https://libexpat.github.io/"],
            "license_files": ["licenses/Python/LICENSE.txt", "licenses/expat/LICENSE.txt"]
            if pinned_build
            else [],
        }
        if pinned_build:
            expat["version_source_urls"] = [pinned_build["source_url"]]
            expat["license_reference_urls"] = [pinned_build["license_url"]]
        else:
            expat["license_metadata"] = None
            expat["audit_status"] = "upstream-version-unresolved"
        components.append(expat)

    if any(name.startswith(("vcruntime", "msvcp")) and name.endswith(".dll") for name in names):
        components.append(
            {
                "name": "Microsoft Visual C++ Runtime",
                "component_type": "native-runtime-library",
                "distribution_status": "bundled",
                "version": None,
                "license_metadata": None,
                "source_urls": [
                    "https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files"
                ],
                "license_files": [],
                "audit_status": "redistribution-terms-review-required",
            }
        )

    return components


# {
# 責務: [ collect_license_inventory: 配布物の第三者license情報を集めて解決済みmanifestを書き出す ]
# 処理: [ 1: Python本体・Tcl/Tk・固定版のlicenseを配布先へコピーする, 2: native部品を集める, 3: PyInstaller部品を集める, 4: 実行時依存のlicenseをコピーして構成要素を作る, 5: native artifactの一覧を付ける, 6: third_party_components.resolved.jsonを書く, 7: manifestを返す ]
# 引数: [ root: repository root, distribution_dir: 配布directory, build_toc: PyInstaller COLLECT table（Noneなら無し） ]
# 戻り値: [ manifest: 解決済みmanifestの辞書 ]
# エラー: [ RuntimeError: Python・Tcl/Tk・固定版のlicense textが無い ]
# 副作用: [ 配布directoryへlicense fileをコピーする, third_party_components.resolved.jsonを書く ]
# }
def collect_license_inventory(
    root: Path, distribution_dir: Path, build_toc: Path | None = None
) -> dict:
    """Copy Python/Tcl and runtime package licenses and emit resolved metadata."""
    root = root.resolve()
    distribution_dir = distribution_dir.resolve()
    site_packages = _site_packages()
    components = []

    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        raise RuntimeError(f"Python runtime license is missing: {python_license}")
    python_target = distribution_dir / "licenses" / "Python" / "LICENSE.txt"
    python_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(python_license, python_target)
    components.append(
        {
            "name": "Python",
            "distribution_status": "bundled",
            "version": sys.version.split()[0],
            "license_metadata": "Python Software Foundation License Agreement",
            "source_urls": ["https://www.python.org/"],
            "license_files": [python_target.relative_to(distribution_dir).as_posix()],
        }
    )

    python_version = sys.version.split()[0]
    if (distribution_dir / "_decimal.pyd").is_file() and python_version in _CPYTHON_LIBMPDEC_PINS:
        libmpdec_license = root / "licenses" / "libmpdec" / "LICENSE.txt"
        if not libmpdec_license.is_file():
            raise RuntimeError(f"libmpdec license text is missing: {libmpdec_license}")
        libmpdec_target = distribution_dir / "licenses" / "libmpdec" / "LICENSE.txt"
        libmpdec_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(libmpdec_license, libmpdec_target)

    if (distribution_dir / "pyexpat.pyd").is_file() and python_version in _CPYTHON_EXPAT_PINS:
        expat_license = root / "licenses" / "expat" / "LICENSE.txt"
        if not expat_license.is_file():
            raise RuntimeError(f"Expat license text is missing: {expat_license}")
        expat_target = distribution_dir / "licenses" / "expat" / "LICENSE.txt"
        expat_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(expat_license, expat_target)

    tcl_license = root / "licenses" / "TclTk" / "license.terms"
    if not tcl_license.is_file():
        raise RuntimeError(f"Tcl/Tk license terms are missing: {tcl_license}")
    tcl_target = distribution_dir / "licenses" / "TclTk" / "license.terms"
    tcl_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tcl_license, tcl_target)
    import tkinter

    components.append(
        {
            "name": "Tcl/Tk",
            "distribution_status": "bundled",
            "version": f"Tcl {tkinter.TclVersion} / Tk {tkinter.TkVersion}",
            "license_metadata": "TCL",
            "source_urls": ["https://www.tcl-lang.org/"],
            "license_files": [tcl_target.relative_to(distribution_dir).as_posix()],
        }
    )

    components.extend(
        _python_native_components(
            distribution_dir,
            python_target.relative_to(distribution_dir).as_posix(),
            python_version,
        )
    )
    components.extend(_pyinstaller_components(site_packages, distribution_dir))

    for item in _runtime_dependency_names(root):
        components.append(
            {
                "name": item.metadata["Name"],
                "distribution_status": "bundled",
                "version": item.version,
                "license_metadata": _license_metadata(item),
                "source_urls": _project_urls(item),
                "license_files": _copy_python_package_licenses(
                    item, site_packages, distribution_dir
                ),
            }
        )

    manifest = {
        "schema_version": 2,
        "distribution": "KadokaTools Windows onedir",
        "python_version": sys.version.split()[0],
        "components": components,
        "external_components": _external_components(),
        "native_artifacts": collect_native_artifact_inventory(
            distribution_dir,
            build_toc,
            components,
            site_packages,
            Path(sys.base_prefix),
            Path(os.environ["SystemRoot"]) if os.environ.get("SystemRoot") else None,
        ),
    }
    manifest_path = distribution_dir / "third_party_components.resolved.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
