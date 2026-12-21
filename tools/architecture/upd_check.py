from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path


LAYER_ORDER = {"ui": 0, "process": 1, "data": 2}
ROLES = {"commander", "messenger", "processing"}
DIRECT_WORK_CALL_PREFIXES = (
    "subprocess.",
    "requests.",
    "urllib.",
    "sqlite3.",
    "socket.",
    "shutil.",
)
DIRECT_WORK_CALL_NAMES = {
    "open",
    "eval",
    "exec",
}
DIRECT_WORK_METHODS = {
    "read_text",
    "write_text",
    "read_bytes",
    "write_bytes",
    "open",
    "unlink",
    "mkdir",
    "rmdir",
    "rename",
    "replace",
}


# {
# 責務: [ ModuleRole: applicationごとのmoduleの層と役割を保持する ]
# フィールド: [ application: application名, layer: ui・process・dataのいずれか, role: commander・messenger・processingまたは空 ]
# }
@dataclass(frozen=True)
class ModuleRole:
    application: str
    layer: str
    role: str


# {
# 責務: [ Finding: UPD検査で見つかった違反1件を保持する ]
# フィールド: [ rule: 規則ID, path: 対象file, line: 行番号, message: 違反内容 ]
# }
@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    line: int
    message: str


# {
# 責務: [ classify: file pathからapplication・層・役割を判定する ]
# 処理: [ 1: pathを/区切りに正規化する, 2: applicationsの後ろの要素を読む, 3: 層がLAYER_ORDERに無ければNoneを返す, 4: 役割が既知ならそれを入れて返す ]
# 引数: [ path: repository相対のfile path ]
# 戻り値: [ role: ModuleRole、対象外ならNone ]
# }
def classify(path: str) -> ModuleRole | None:
    parts = Path(path).as_posix().split("/")
    try:
        app_index = parts.index("applications")
    except ValueError:
        return None
    if app_index + 2 >= len(parts):
        return None

    application = parts[app_index + 1]
    layer = parts[app_index + 2]
    if layer not in LAYER_ORDER:
        return None

    role = ""
    if app_index + 3 < len(parts) and parts[app_index + 3] in ROLES:
        role = parts[app_index + 3]
    return ModuleRole(application, layer, role)


# {
# 責務: [ _name: 呼出し先のAST nodeをdotted nameへ変換する ]
# 処理: [ 1: Attributeの属性名を末尾から集める, 2: 先頭がNameならその名前を加える, 3: 連結して返す ]
# 引数: [ node: 呼出し先のAST node ]
# 戻り値: [ name: dotted name ]
# }
def _name(node: ast.AST) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


# {
# 責務: [ _import_target: import名からapplication・層・役割を取り出す ]
# 処理: [ 1: 名前をドットで分割する, 2: applicationsの後ろからapplication・層・役割を読む, 3: 層がLAYER_ORDERに無ければNoneを返す ]
# 引数: [ module: import先のdotted名 ]
# 戻り値: [ target: (application, 層, 役割)、対象外ならNone ]
# }
def _import_target(module: str) -> tuple[str, str, str] | None:
    parts = module.split(".")
    if "applications" not in parts:
        return None
    index = parts.index("applications")
    if index + 2 >= len(parts):
        return None
    app = parts[index + 1]
    layer = parts[index + 2]
    role = parts[index + 3] if index + 3 < len(parts) and parts[index + 3] in ROLES else ""
    if layer not in LAYER_ORDER:
        return None
    return app, layer, role


# {
# 責務: [_allowed_cross_layer: plain UPDとoptional Commander/Messengerの両方で許可する層間依存を判定する]
# 処理: [1: 同一layerを許可する, 2: roleなしplain UPDはUI->Process->Dataのみ許可する, 3: Messenger経路は従来規則を維持する]
# 引数: [source: 呼び出し元module role, target_layer: 依存先layer, target_role: 依存先role]
# 戻り値: [allowed: 許可された依存ならtrue]
# }
def _allowed_cross_layer(source: ModuleRole, target_layer: str, target_role: str) -> bool:
    if source.layer == target_layer:
        return True
    if abs(LAYER_ORDER[source.layer] - LAYER_ORDER[target_layer]) != 1:
        return False
    if source.role == "":
        return target_role == "" and (source.layer, target_layer) in {
            ("ui", "process"),
            ("process", "data"),
        }
    if source.role != "messenger":
        return False
    return target_role in {"messenger", "commander"}


# {
# 責務: [ scan_source: 1 Python sourceのUPD違反を検査する ]
# 処理: [ 1: classifyで対象外を除く, 2: ASTを作る（構文エラーはUPD001）, 3: importを他applicationや他層への越境として検査する, 4: Commanderのloop・計算・直接作業の呼出しを検査する, 5: 違反の一覧を返す ]
# 引数: [ path: repository相対path, source: source text ]
# 戻り値: [ findings: Finding一覧 ]
# }
def scan_source(path: str, source: str) -> list[Finding]:
    role = classify(path)
    if role is None:
        return []

    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        return [Finding("UPD001", path, exc.lineno or 0, "syntax error prevents UPD analysis")]

    findings: list[Finding] = []
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)

        for module in modules:
            target = _import_target(module)
            if target is None:
                continue
            target_app, target_layer, target_role = target
            if target_app != role.application:
                findings.append(
                    Finding(
                        "UPD102",
                        path,
                        node.lineno,
                        f"direct dependency on another Application internal module: {module}",
                    )
                )
                continue
            if not _allowed_cross_layer(role, target_layer, target_role):
                findings.append(
                    Finding(
                        "UPD101",
                        path,
                        node.lineno,
                        f"{role.layer}/{role.role or 'module'} must not directly import "
                        f"{target_layer}/{target_role or 'module'}: {module}",
                    )
                )

        if role.role == "commander":
            if isinstance(node, (ast.For, ast.While, ast.AsyncFor)):
                findings.append(
                    Finding("UPD201", path, node.lineno, "Commander contains a loop; move work to Processing")
                )
            elif isinstance(node, ast.BinOp) and not isinstance(node.op, ast.BitOr):
                findings.append(
                    Finding("UPD202", path, node.lineno, "Commander contains a calculation; move work to Processing")
                )
            elif isinstance(node, ast.Call):
                called = _name(node.func)
                leaf = called.rsplit(".", 1)[-1]
                if (
                    called in DIRECT_WORK_CALL_NAMES
                    or called.startswith(DIRECT_WORK_CALL_PREFIXES)
                    or leaf in DIRECT_WORK_METHODS
                ):
                    findings.append(
                        Finding(
                            "UPD203",
                            path,
                            node.lineno,
                            f"Commander performs direct work/API call: {called or leaf}",
                        )
                    )
    return findings


# {
# 責務: [ scan_repository: src/comfyUI_support_tools/applicationsのPython fileを検査する ]
# 処理: [ 1: 対象directoryが無ければ空を返す, 2: *.pyを昇順に読む, 3: 各fileの違反を集める ]
# 引数: [ root: repository root ]
# 戻り値: [ findings: Finding一覧 ]
# 副作用: [ Python fileを読む（書き込みは無い） ]
# }
def scan_repository(root: Path) -> list[Finding]:
    source_root = root / "src" / "comfyui_support_tools" / "applications"
    if not source_root.exists():
        return []
    findings: list[Finding] = []
    for path in sorted(source_root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        findings.extend(scan_source(rel, path.read_text(encoding="utf-8")))
    return findings


# {
# 責務: [ main: UPD境界検査CLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: repositoryを検査する, 3: 違反を表示する, 4: 違反があれば失敗codeを返す ]
# 引数: [ argv: コマンドライン引数のlist（Noneならsys.argv[1:]）, --root: 検査するrepository root（既定はこのfileの上位2階層） ]
# 戻り値: [ code: 0は合格、1は違反あり ]
# 副作用: [ 標準出力へ結果を表示する ]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check new src/applications code against UPD responsibility boundaries."
    )
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)

    findings = scan_repository(args.root.resolve())
    for finding in findings:
        print(f"E {finding.rule} {finding.path}:{finding.line} {finding.message}")
    if findings:
        print(f"FAIL e={len(findings)}")
        return 1
    print("OK: UPD application boundaries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
