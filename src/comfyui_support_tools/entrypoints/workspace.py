"""Composition root for the opt-in Main GUI shell; no backend is loaded here."""
from comfyui_support_tools.applications.main_gui.process.commander.navigation_commander import NavigationCommander
from comfyui_support_tools.applications.main_gui.process.messenger.navigation_messenger import ProcessNavigationMessenger
from comfyui_support_tools.applications.main_gui.process.processing.navigation_processing import NavigationProcessing
from comfyui_support_tools.applications.main_gui.ui.commander.navigation_commander import NavigationUiCommander
from comfyui_support_tools.applications.main_gui.ui.messenger.navigation_messenger import UiNavigationMessenger
from comfyui_support_tools.applications.main_gui.ui.processing.inspector_shell import InspectorShellWindow as ShellWindow
from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry
from comfyui_support_tools.entrypoints.media_browser import create_media_browser
from comfyui_support_tools.entrypoints.inspector import create_inspector
from comfyui_support_tools.entrypoints.jobs import create_job_queue, create_job_runtime


# {
# 責務: [ create_navigation: ナビゲーションのUI Commanderを組み立てる ]
# 処理: [ 1: NavigationProcessingを作る, 2: Commander・Messengerを順につなぐ, 3: UI Commanderを返す ]
# 引数: [ tools: ツール一覧 ]
# 戻り値: [ commander: NavigationUiCommander ]
# }
def create_navigation(tools: tuple[ToolEntry, ...]) -> NavigationUiCommander:
    processing = NavigationProcessing(tools)
    process = NavigationCommander(processing)
    process_messenger = ProcessNavigationMessenger(process)
    ui_messenger = UiNavigationMessenger(process_messenger)
    return NavigationUiCommander(ui_messenger)


# {
# 責務: [ create_workspace_components: 3つのワークスペースパネルを共有Runtimeで作る ]
# 処理: [ 1: max_concurrent=2のRuntimeを作る, 2: media・inspector・jobの順に作る ]
# 引数: [ なし ]
# 戻り値: [ components: (media, inspector, jobs)のtuple ]
# }
def create_workspace_components():
    runtime = create_job_runtime(max_concurrent=2)
    return create_media_browser(runtime), create_inspector(runtime), create_job_queue(runtime)


# {
# 責務: [ run_shell: 新Shell windowを起動し、legacyへの切替要求のtool idを返す ]
# 処理: [ 1: ナビゲーションを初期化する, 2: パネル群とShellWindowを作る, 3: mainloopで実行する, 4: legacy要求があれば最初のidを返す ]
# 引数: [ commander: NavigationUiCommander ]
# 戻り値: [ tool_id: legacyのtool id、なければNone ]
# }
def run_shell(commander: NavigationUiCommander) -> str | None:
    requested: list[str] = []

    # {
    # 責務: [ open_legacy: legacyツールへの切替要求を記録しwindowを閉じる ]
    # 処理: [ 1: tool_idを記録する, 2: windowを破棄する ]
    # 引数: [ tool_id: legacyのtool id ]
    # 戻り値: [ None ]
    # }
    def open_legacy(tool_id: str) -> None:
        requested.append(tool_id)
        window.destroy()

    commander.filter_tools("", "")
    commander.select_section("all")
    media, inspector, jobs = create_workspace_components()
    window = ShellWindow(commander, open_legacy, media, inspector, jobs)
    window.mainloop()
    return requested[0] if requested else None


# {
# 責務: [ smoke_test: Shell全体の領域表示・各検証・Job履歴をGUIで確認する ]
# 処理: [ 1: Shellを作り例外を記録する, 2: 各領域の表示を確認する, 3: 各セクションを選択する, 4: パネルの表示切替を行う, 5: exercise_inspectorとexercise_mediaを実行する, 6: Jobの種別と稼働中の有無を確認する, 7: Job panelの履歴を確認する, 8: windowを破棄する ]
# 引数: [ tools: ツール一覧 ]
# 戻り値: [ None: 失敗時はRuntimeErrorを送出する ]
# }
def smoke_test(tools: tuple[ToolEntry, ...]) -> None:
    requested: list[str] = []
    media, inspector, jobs = create_workspace_components()
    window = ShellWindow(create_navigation(tools), requested.append, media, inspector, jobs)
    errors: list[str] = []
    window.report_callback_exception = lambda *args: errors.append(str(args))
    try:
        window.update()
        if not all(getattr(window, name).winfo_ismapped()
                   for name in ("toolbar", "library", "workspace", "inspector", "jobs")):
            raise RuntimeError("One or more shell regions did not display")
        for section in ("all", "images", "videos", "dataset", "generated", "favorites", "recent"):
            window.select_section(section)
            window.update()
        for name in ("library", "inspector", "jobs"):
            window.set_pane_visible(name, False)
            window.update()
            window.set_pane_visible(name, True)
            window.update()
        window.geometry("900x600")
        window.update()
        from comfyui_support_tools.entrypoints.inspector_smoke import exercise_inspector
        exercise_inspector(window)
        from comfyui_support_tools.entrypoints.media_smoke import exercise_media
        exercise_media(window)
        kinds = {job.kind for job in jobs.snapshots()}
        if not {"tagger_probe", "tagger_tag", "media_scan"}.issubset(kinds):
            raise RuntimeError(f"Shared Job Queue did not record both task families: {sorted(kinds)}")
        if any(job.state in ("queued", "running") for job in jobs.snapshots()):
            raise RuntimeError("Frozen smoke left an active Job")
        window.job_panel.refresh()
        if len(window.job_panel.tree.get_children()) < 3:
            raise RuntimeError("Jobs panel did not render shared job history")
        if errors:
            raise RuntimeError("Tk callback failed: " + "; ".join(errors))
    finally:
        window.destroy()
    print("KadokaTools workspace GUI + shared Job Queue smoke test: OK")
