"""PreToolUse フック: 実装はサブエージェントに任せる方針を強制する。
  1) 主担当(agent_id なし)がソースコードを Edit / Write / NotebookEdit するのを拒否する
  2) Agent / Task の呼び出しで、使うモデルが決まらないものを拒否する
  3) sonnet のサブエージェントは、全サブエージェント呼び出しの3%以下に抑える（transcript で数えて判定）
拒否は permissionDecision "deny" の JSON を返す。通す時と例外・不正な入力は、何も出力せず終了コード0。
"""

# {
#   責務: [
#     delegate_impl: 主担当のソース編集と、モデル未指定のサブエージェント起動を拒否するフック
#   ]
#   フィールド: []
# }

import json
import os
import re
import sys
import tempfile

EDIT_TOOLS = ("Edit", "Write", "NotebookEdit")
AGENT_TOOLS = ("Agent", "Task")
SOURCE_EXTENSIONS = tuple(
    ".py .gd .js .jsx .ts .tsx .mjs .cjs .cs .cpp .cc .c .h .hpp .rs .go .java .kt .swift .rb .php "
    ".lua .sh .ps1 .psm1 .bat .cmd .html .css .scss .vue .svelte .sql .shader .glsl .gdshader .ipynb".split()
)
# model の指定が必須になる汎用の型(None は subagent_type の省略)
GENERIC_TYPES = (None, "", "general-purpose", "claude")
# 端末固有の作業用フォルダは配布版では持たない
SCRATCH_DIR = None

# sonnet の利用上限（全サブエージェント呼び出しに対する割合、%）
SONNET_MAX_PERCENT = 3
SONNET_MODEL = "sonnet"
SONNET_AGENT_TYPE = "implementer-sonnet"
RATIO_REASON = "[delegate_impl] sonnet は全サブエージェントの3%以下です。haiku（implementer）で実装してください。"
RATIO_UNVERIFIED_REASON = (
    "[delegate_impl] sonnet の利用率を確認できないため拒否します（transcript_path が無い、または読めません）。"
    "haiku（implementer）で実装してください。"
)

EDIT_REASON = (
    "[delegate_impl] 主担当はソースコードを直接編集できません。"
    'Agent ツールで subagent_type="implementer"(haiku、基本)。このプロジェクトで非常に複雑な作業だけ "implementer-sonnet" を使います。'
    "対象ファイル・変更内容・検証コマンドを渡して書かせてください。opus は使いません。"
    "Bash などで回り込んで書かないでください。"
    '呼び出し例: Agent(subagent_type="implementer", model="haiku", description="…", prompt="対象ファイル: … / 変更内容: … / 検証コマンド: …")'
)
AGENT_REASON = (
    "[delegate_impl] サブエージェントのモデルが指定されていません。model を指定して呼び直してください。"
    '基本は "haiku"、このプロジェクトで非常に複雑な作業だけ "sonnet" です。opus は使いません。'
    '呼び出し例: Agent(subagent_type="general-purpose", model="haiku", …)'
)


# {
#   責務: [
#     normalize: パスを比較できる形にそろえる
#   ]
#   処理: [
#     1: 相対パスを基準フォルダに結合する
#     2: 区切り文字と .. を整理する
#     3: 実体パスに直し、大文字小文字をそろえる
#   ]
#   引数: [
#     path: 対象のパス
#     cwd: 相対パスの基準フォルダ
#   ]
#   戻り値: [
#     normalized: 正規化した絶対パス
#   ]
# }
def normalize(path, cwd=""):
    joined = path if os.path.isabs(path) else os.path.join(cwd, path)
    return os.path.normcase(os.path.realpath(os.path.normpath(joined)))


# {
#   責務: [
#     relative_inside: パスがフォルダの下にある場合に、そこからの相対部分を返す
#   ]
#   処理: [
#     1: 基準フォルダを正規化する
#     2: 前方一致を区切り文字込みで判定する
#   ]
#   引数: [
#     target: 正規化済みの対象パス
#     base: 基準フォルダ
#   ]
#   戻り値: [
#     relative: フォルダの下なら相対パス、違えば None
#   ]
# }
def relative_inside(target, base):
    prefix = normalize(base).rstrip(os.sep) + os.sep
    return target[len(prefix) :] if target.startswith(prefix) else None


# {
#   責務: [
#     home_dir: 利用者のホームフォルダを返す
#   ]
#   処理: [
#     1: USERPROFILE を優先し、無ければ ~ を展開する
#   ]
#   引数: []
#   戻り値: [
#     home: ホームフォルダのパス
#   ]
# }
def home_dir():
    return os.environ.get("USERPROFILE") or os.path.expanduser("~")


# {
#   責務: [
#     is_exempt: 主担当でも編集してよい場所かを判定する
#   ]
#   処理: [
#     1: プロジェクト外の一時フォルダの下なら許可する
#     2: ホームの .claude の下なら許可する
#     3: .claude/worktrees の下は許可しない
#   ]
#   引数: [
#     target: 正規化済みの対象パス
#   ]
#   戻り値: [
#     exempt: 許可する場所なら True
#   ]
# }
def is_exempt(target):
    scratch = [SCRATCH_DIR, os.environ.get("TEMP"), os.environ.get("TMP")]
    # Linux は TEMP/TMP が無いことが多いため、TMPDIR と標準の一時フォルダも除外する
    scratch += [os.environ.get("TMPDIR"), tempfile.gettempdir()]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        scratch.append(os.path.join(local, "Temp"))
    # プロジェクト自体が一時フォルダの下にある場合は、その中を一時ファイル扱いにしない
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    in_project = bool(project) and relative_inside(target, project) is not None
    if not in_project and any(
        base and relative_inside(target, base) is not None for base in scratch
    ):
        return True

    relative = relative_inside(target, os.path.join(home_dir(), ".claude"))
    if relative is None:
        return False
    # worktree の中身はプロジェクトのソースなので、設定フォルダ扱いにしない
    parts = relative.split(os.sep)
    in_worktree = parts[0] == "worktrees" or any(
        parts[i : i + 2] == [".claude", "worktrees"] for i in range(len(parts))
    )
    return not in_worktree


# {
#   責務: [
#     check_edit: 規則1(主担当のソースコード編集)を判定する
#   ]
#   処理: [
#     1: サブエージェントの呼び出しは通す
#     2: 対象パスの拡張子を確かめる
#     3: 除外する場所でなければ拒否する
#   ]
#   引数: [
#     data: フックの入力全体
#     tool_input: ツールの入力
#   ]
#   戻り値: [
#     reason: 拒否する場合は理由、通す場合は None
#   ]
# }
def check_edit(data, tool_input):
    if data.get("agent_id"):
        return None
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path:
        return None
    target = normalize(path, data.get("cwd") or "")
    # Windows は末尾の空白とピリオドを無視して保存するため、取り除いて判定する
    if not target.rstrip(" .").lower().endswith(SOURCE_EXTENSIONS):
        return None
    return None if is_exempt(target) else EDIT_REASON


# {
#   責務: [
#     read_frontmatter: エージェント定義の frontmatter を読む
#   ]
#   処理: [
#     1: 先頭の --- から次の --- までを取り出す
#     2: 字下げのない key: value を辞書にする
#   ]
#   引数: [
#     path: 定義ファイルのパス
#   ]
#   戻り値: [
#     fields: frontmatter の項目。無ければ空の辞書
#   ]
# }
def read_frontmatter(path):
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        lines = handle.read().splitlines()
    fields = {}
    if not lines or lines[0].strip() != "---":
        return fields
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = re.match(r"([A-Za-z][\w-]*)\s*:(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip().strip("\"'").strip()
    return fields


# {
#   責務: [
#     find_definition: 指定した型のエージェント定義を探す
#   ]
#   処理: [
#     1: CLAUDE_PROJECT_DIR(無ければ cwd)、利用者の順に agents フォルダを調べる
#     2: frontmatter の name の一致を優先し、次にファイル名の一致を使う
#   ]
#   引数: [
#     name: subagent_type の値
#     cwd: CLAUDE_PROJECT_DIR が無い場合の基準フォルダ
#   ]
#   戻り値: [
#     fields: 見つかった定義の frontmatter。無ければ None
#   ]
# }
def find_definition(name, cwd):
    # cwd はサブフォルダに移ることがあるため、プロジェクトの根を指す環境変数を優先する
    project = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    roots = ([project] if project else []) + [home_dir()]
    for root in roots:
        folder = os.path.join(root, ".claude", "agents")
        if not os.path.isdir(folder):
            continue
        by_file = None
        for entry in sorted(os.listdir(folder)):
            if not entry.lower().endswith(".md"):
                continue
            fields = read_frontmatter(os.path.join(folder, entry))
            if fields.get("name") == name:
                return fields
            if entry[:-3].lower() == name.lower():
                by_file = fields
        if by_file is not None:
            return by_file
    return None


# {
#   責務: [
#     is_sonnet_call: サブエージェントの呼び出しが sonnet かを判定する
#   ]
#   処理: [
#     1: model が文字列で sonnet を含む（大文字小文字を区別しない）なら真とする（完全なモデルID も含む）
#     2: subagent_type が文字列で sonnet を含む（大文字小文字を区別しない）なら真とする
#   ]
#   引数: [
#     tool_input: ツールの入力
#   ]
#   戻り値: [
#     sonnet: sonnet の呼び出しなら True
#   ]
# }
def is_sonnet_call(tool_input):
    model = tool_input.get("model")
    name = tool_input.get("subagent_type")
    # 文字列でない値は sonnet とみなさない（型違いの入力で例外にしない）
    model_hit = isinstance(model, str) and SONNET_MODEL in model.lower()
    name_hit = isinstance(name, str) and SONNET_MODEL in name.lower()
    return model_hit or name_hit or name == SONNET_AGENT_TYPE


# {
#   責務: [
#     count_agent_calls: transcript の Agent/Task 呼び出しを数え、sonnet の数を返す
#   ]
#   処理: [
#     1: JSONL を1行ずつ読み、解析できない行は飛ばす
#     2: assistant の tool_use のうち Agent/Task を id で重複なく集める
#     3: 現在の呼び出しの id と一致するものは、直前の呼び出しとして数えない
#     4: 集めた呼び出しの総数と sonnet の数を返す
#   ]
#   引数: [
#     path: transcript（JSONL）のパス
#     current_id: 判定中の呼び出しの tool_use_id。transcript に既に載っていれば除外する。無ければ None
#   ]
#   戻り値: [
#     counts: (総数, sonnet の数) の組
#   ]
# }
def count_agent_calls(path, current_id=None):
    seen = {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for index, line in enumerate(handle):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get("message") if isinstance(entry, dict) else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue
            for position, block in enumerate(content):
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                if block.get("name") not in AGENT_TOOLS:
                    continue
                # 判定中の呼び出しは、PreToolUse 時点で transcript に既に載っていることがあるため除く
                if current_id and block.get("id") == current_id:
                    continue
                # id が無い呼び出しは行と位置で区別し、重複させない
                key = block.get("id") or ("noid", index, position)
                block_input = block.get("input")
                seen[key] = is_sonnet_call(block_input if isinstance(block_input, dict) else {})
    return len(seen), sum(1 for is_sonnet in seen.values() if is_sonnet)


# {
#   責務: [
#     check_sonnet_ratio: sonnet の呼び出しを、3%以下の上限に照らして判定する
#   ]
#   処理: [
#     1: transcript_path を読めなければ、割合を確認できないとして拒否する
#     2: tool_use_id が文字列なら、判定中の呼び出しを transcript から除いて数える
#     3: 直前までの総数と sonnet の数を数える
#     4: (sonnet+1)*100 <= 3*(総数+1) なら通し、超えれば拒否する
#     5: 判定中の例外も拒否にする（sonnet は失敗時に通さない）
#   ]
#   引数: [
#     data: フックの入力全体（transcript_path と、任意で tool_use_id を含む）
#   ]
#   戻り値: [
#     reason: 拒否する場合は理由、通す場合は None
#   ]
# }
def check_sonnet_ratio(data):
    try:
        path = data.get("transcript_path")
        if not path or not isinstance(path, str):
            return RATIO_UNVERIFIED_REASON
        current_id = data.get("tool_use_id")
        if not isinstance(current_id, str):
            current_id = None
        total, sonnet = count_agent_calls(path, current_id)
    except Exception:
        return RATIO_UNVERIFIED_REASON
    if (sonnet + 1) * 100 <= SONNET_MAX_PERCENT * (total + 1):
        return None
    return RATIO_REASON


# {
#   責務: [
#     check_agent: 規則2(サブエージェントのモデル指定)を判定する
#   ]
#   処理: [
#     1: model 指定、fork、プラグインの型は通す
#     2: 汎用の型は拒否する
#     3: 定義ファイルがあって model が無ければ拒否する
#   ]
#   引数: [
#     data: フックの入力全体
#     tool_input: ツールの入力
#   ]
#   戻り値: [
#     reason: 拒否する場合は理由、通す場合は None
#   ]
# }
def check_agent(data, tool_input):
    # sonnet は割合の上限を先に判定する（model 指定があっても通さない）
    if is_sonnet_call(tool_input):
        return check_sonnet_ratio(data)
    if tool_input.get("model"):
        return None
    name = tool_input.get("subagent_type")
    if name in GENERIC_TYPES:
        return AGENT_REASON
    if name == "fork" or ":" in name:
        return None
    fields = find_definition(name, data.get("cwd") or "")
    # 定義ファイルが無い型は組み込みとみなして通す
    if fields is None or fields.get("model"):
        return None
    return AGENT_REASON


# {
#   責務: [
#     main: フックの入力を読み、拒否する場合だけ JSON を出力する
#   ]
#   処理: [
#     1: 利用者の逃げ道の環境変数を確認する
#     2: 利用者側に同じフックがあれば任せる
#     3: stdin を UTF-8 の JSON として読む
#     4: ツールに応じた規則で判定する
#     5: 拒否の理由があれば出力する
#   ]
#   引数: []
#   戻り値: [
#     result: なし
#   ]
#   副作用: [
#     stdout: 拒否する場合に permissionDecision の JSON を書く
#   ]
# }
def main():
    if os.environ.get("CLAUDE_ALLOW_DIRECT_IMPL") == "1":
        return
    # 利用者の端末に同じフックがある場合はそちらに任せる（端末固有の除外を保ち、二重に拒否しない）
    user_hook = os.path.join(home_dir(), ".claude", "hooks", "delegate_impl.py")
    if os.path.isfile(user_hook) and not os.path.samefile(user_hook, __file__):
        return
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace"))
    tool = data.get("tool_name")
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return

    reason = None
    if tool in EDIT_TOOLS:
        reason = check_edit(data, tool_input)
    elif tool in AGENT_TOOLS:
        reason = check_agent(data, tool_input)

    if reason:
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
        sys.stdout.write(json.dumps(output, ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # フック自体の不具合で作業を止めない。原因は型名だけを残す
        sys.stderr.write("[delegate_impl] check skipped: " + type(error).__name__ + "\n")
