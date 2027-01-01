"""UiNavigationMessenger: delegates navigation requests without interpreting payloads."""
from comfyui_support_tools.applications.main_gui.process.messenger.navigation_messenger import ProcessNavigationMessenger
from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry


# {
# 責務: [ ナビゲーションの要求を、内容を解釈せずProcessNavigationMessengerへ転送するMessengerです ]
# フィールド: [ _target: 転送先のProcessNavigationMessenger ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送先へそのまま渡す ]
# }
class UiNavigationMessenger:
    # {
    # 責務: [ 転送先のProcessNavigationMessengerを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のProcessNavigationMessenger ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: ProcessNavigationMessenger):
        self._target = target

    # {
    # 責務: [ カテゴリ一覧の取得要求を転送する ]
    # 処理: [ 1: 転送先のcategoriesを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcategoriesの戻り値 ]
    # }
    def categories(self) -> tuple[str, ...]:
        return self._target.categories()

    # {
    # 責務: [ セクション選択要求を転送する ]
    # 処理: [ 1: sectionを転送先のselect_sectionへ渡す, 2: 結果を返す ]
    # 引数: [ section: セクション名 ]
    # 戻り値: [ 転送先のselect_sectionの戻り値 ]
    # }
    def select_section(self, section: str) -> tuple[ToolEntry, ...]:
        return self._target.select_section(section)

    # {
    # 責務: [ ツールの絞り込み要求を転送する ]
    # 処理: [ 1: query・categoryを転送先のfilter_toolsへ渡す, 2: 結果を返す ]
    # 引数: [ query: 検索文字列, category: カテゴリ名 ]
    # 戻り値: [ 転送先のfilter_toolsの戻り値 ]
    # }
    def filter_tools(self, query: str, category: str) -> tuple[ToolEntry, ...]:
        return self._target.filter_tools(query, category)

    # {
    # 責務: [ 表示中ツールの取得要求を転送する ]
    # 処理: [ 1: 転送先のvisible_toolsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のvisible_toolsの戻り値 ]
    # }
    def visible_tools(self) -> tuple[ToolEntry, ...]:
        return self._target.visible_tools()

    # {
    # 責務: [ ツールを開く要求を転送する ]
    # 処理: [ 1: tool_idを転送先のrequest_openへ渡す, 2: 結果を返す ]
    # 引数: [ tool_id: 開くツールのID ]
    # 戻り値: [ 転送先のrequest_openの戻り値 ]
    # }
    def request_open(self, tool_id: str) -> str:
        return self._target.request_open(tool_id)
