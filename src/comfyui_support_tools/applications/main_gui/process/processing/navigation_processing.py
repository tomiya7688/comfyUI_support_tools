"""Session navigation state; no widgets, persistence, or backend imports."""
from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry

SECTIONS = ("all", "images", "videos", "dataset", "generated", "favorites", "recent")


# {
# 責務: [ 画面のナビゲーション状態（セクション・検索語・カテゴリ・最近使用）を保持するクラスです ]
# フィールド: [ tools: 登録ツール一覧, section: 選択中セクション, query: 正規化した検索語, category: 選択中カテゴリ, recent: 最近開いたツールIDの列（上限12） ]
# 処理: [ 1: ツールIDの一意性を検証する, 2: セクションとカテゴリで表示ツールを絞る, 3: 開いたツールを最近使用へ記録する ]
# }
class NavigationProcessing:
    # {
    # 責務: [ ツール一覧を受け取り初期状態にする ]
    # 処理: [ 1: IDの重複が無いか確認する, 2: 既定セクションと空の検索条件を設定する ]
    # 引数: [ tools: 登録ツール一覧 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, tools: tuple[ToolEntry, ...]):
        if len({tool.id for tool in tools}) != len(tools):
            raise ValueError("Tool IDs must be unique")
        self.tools = tools
        self.section = "all"
        self.query = ""
        self.category = ""
        self.recent: list[str] = []

    # {
    # 責務: [ ツールのカテゴリ一覧を登録順の重複なしで返す ]
    # 処理: [ 1: 各ツールのカテゴリを集める, 2: 重複を除いて返す ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[str]: カテゴリ一覧 ]
    # }
    def categories(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(tool.category for tool in self.tools))

    # {
    # 責務: [ セクションを選び、表示中のツールを返す ]
    # 処理: [ 1: 未知のセクションを拒否する, 2: セクションを保存する, 3: 表示ツールを返す ]
    # 引数: [ section: セクション名 ]
    # 戻り値: [ tuple[ToolEntry]: 表示中のツール ]
    # }
    def select_section(self, section: str) -> tuple[ToolEntry, ...]:
        if section not in SECTIONS:
            raise ValueError(f"Unknown Library section: {section}")
        self.section = section
        return self.visible_tools()

    # {
    # 責務: [ 検索語とカテゴリでツールを絞り込む ]
    # 処理: [ 1: 未知のカテゴリを拒否する, 2: 検索語を正規化して保存する, 3: 表示ツールを返す ]
    # 引数: [ query: 検索語, category: カテゴリ名 ]
    # 戻り値: [ tuple[ToolEntry]: 絞り込んだツール ]
    # }
    def filter_tools(self, query: str, category: str) -> tuple[ToolEntry, ...]:
        if category and category not in self.categories():
            raise ValueError(f"Unknown tool category: {category}")
        self.query = query.strip().casefold()
        self.category = category
        return self.visible_tools()

    # {
    # 責務: [ 現在の条件で表示するツールを返す ]
    # 処理: [ 1: 最近使用セクションなら最近使用順に並べる, 2: カテゴリと検索語で絞る ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[ToolEntry]: 表示ツール ]
    # }
    def visible_tools(self) -> tuple[ToolEntry, ...]:
        tools = self.tools
        if self.section == "recent":
            by_id = {tool.id: tool for tool in tools}
            tools = tuple(by_id[key] for key in self.recent if key in by_id)
        return tuple(
            tool for tool in tools
            if (not self.category or tool.category == self.category)
            and (not self.query or self.query in
                 f"{tool.id} {tool.label} {tool.category}".casefold())
        )

    # {
    # 責務: [ ツールを開く要求を受け付け、最近使用の先頭へ記録する ]
    # 処理: [ 1: 未知のツールIDを拒否する, 2: 最近使用の先頭へ移し12件に制限する ]
    # 引数: [ tool_id: 開くツールのID ]
    # 戻り値: [ str: 受け付けたツールID ]
    # }
    def request_open(self, tool_id: str) -> str:
        if tool_id not in {tool.id for tool in self.tools}:
            raise ValueError(f"Unknown tool: {tool_id}")
        self.recent = [tool_id, *(key for key in self.recent if key != tool_id)][:12]
        return tool_id
