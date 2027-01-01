"""NavigationCommander: delegates navigation requests without interpreting payloads."""
from comfyui_support_tools.applications.main_gui.process.processing.navigation_processing import NavigationProcessing
from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry


# {
# 責務: [ ナビゲーションの要求を、内容を解釈せずProcessing部品へ委譲するCommanderです ]
# フィールド: [ _target: 転送先のNavigationProcessing ]
# 処理: [ 1: 転送先を保持する, 2: 各要求をNavigationProcessingへ委譲する ]
# }
class NavigationCommander:
    # {
    # 責務: [ 転送先のNavigationProcessingを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のNavigationProcessing ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: NavigationProcessing):
        self._target = target

    # {
    # 責務: [ ツールのカテゴリ一覧を得る ]
    # 処理: [ 1: NavigationProcessingのcategoriesを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[str]: カテゴリ一覧 ]
    # }
    def categories(self) -> tuple[str, ...]:
        return self._target.categories()

    # {
    # 責務: [ 指定セクションを選び、表示中のツールを得る ]
    # 処理: [ 1: セクションを委譲する, 2: 表示中のツールを返す ]
    # 引数: [ section: セクション名 ]
    # 戻り値: [ tuple[ToolEntry]: 表示中のツール ]
    # }
    def select_section(self, section: str) -> tuple[ToolEntry, ...]:
        return self._target.select_section(section)

    # {
    # 責務: [ 検索文字列とカテゴリで絞り込んだツールを得る ]
    # 処理: [ 1: 条件をNavigationProcessingのfilter_toolsへ渡す ]
    # 引数: [ query: 検索文字列, category: カテゴリ名 ]
    # 戻り値: [ tuple[ToolEntry]: 絞り込んだツール ]
    # }
    def filter_tools(self, query: str, category: str) -> tuple[ToolEntry, ...]:
        return self._target.filter_tools(query, category)

    # {
    # 責務: [ 現在表示中のツールを得る ]
    # 処理: [ 1: NavigationProcessingのvisible_toolsを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[ToolEntry]: 表示中のツール ]
    # }
    def visible_tools(self) -> tuple[ToolEntry, ...]:
        return self._target.visible_tools()

    # {
    # 責務: [ 指定ツールを開く要求を処理する ]
    # 処理: [ 1: ツールIDをNavigationProcessingのrequest_openへ渡す ]
    # 引数: [ tool_id: 開くツールのID ]
    # 戻り値: [ str: 開いたツールのID ]
    # }
    def request_open(self, tool_id: str) -> str:
        return self._target.request_open(tool_id)
