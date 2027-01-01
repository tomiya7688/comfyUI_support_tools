"""Session-only normalized analysis, notes and immutable batch/export snapshots."""
from dataclasses import replace
import json

from comfyui_support_tools.shared.contracts.inspector_contracts import (
    ActionRequest,
    ExportSettings,
    InspectorStatus,
    MediaExportRecord,
    MediaNotes,
    TaggerSettings,
)
from comfyui_support_tools.applications.main_gui.process.processing.media_actions import (
    action_options,
    validate_settings,
)
from comfyui_support_tools.applications.main_gui.process.processing.tag_result import parse_tag_result

STRING_TUPLE_FIELDS = ("content_tags", "style_tags", "character_tags", "copyright_tags")
TEXT_FIELDS = ("prompt", "negative_prompt", "character", "dataset", "rating", "caption")


# {
# 責務: [ Inspectorのセッション内の分析結果・メモ・Action状態を管理するクラスです（永続化はしない） ]
# フィールド: [ settings: Tagger設定, models: 取得済みモデル名, selection: 選択中の項目, notes: 項目ID別のメモ, versions: 項目ID別のファイル版（サイズと更新時刻）, busy: Action実行中か, ready: 接続確認済みか, message: 表示メッセージ, token: 依頼の連番, request: 現在のActionRequest, successes: 成功件数, failures: 失敗件数, finished: 結果を受けた項目ID集合 ]
# 処理: [ 1: 設定と選択を検証して保存する, 2: メモを正規化して保存しファイル版の変化で古いメモを捨てる, 3: Action依頼を作り実行状態を管理する, 4: Data層の結果を反映し成功・失敗を数える ]
# }
class InspectorState:
    # {
    # 責務: [ Inspectorの状態を初期値で作る ]
    # 処理: [ 1: 既定のTagger設定と空の選択・メモを設定する, 2: 未接続のメッセージを設定する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __init__(self):
        self.settings = TaggerSettings()
        self.models = ()
        self.selection = ()
        self.notes = {}
        self.versions = {}
        self.busy = False
        self.ready = False
        self.message = "API未設定 / 自動接続なし"
        self.token = 0
        self.request = None
        self.successes = self.failures = 0
        self.finished = set()

    # {
    # 責務: [ Tagger設定を検証して反映し、接続確認の状態を更新する ]
    # 処理: [ 1: 実行中なら拒否する, 2: 設定を検証する, 3: URLかbackendが変わったらモデル一覧を捨てる, 4: 指定モデルが一覧にあれば接続済みにする ]
    # 引数: [ settings: Tagger設定 ]
    # 戻り値: [ なし ]
    # }
    def configure(self, settings):
        if self.busy:
            raise ValueError("処理中はAPI設定を変更できません")
        validate_settings(settings)
        if (settings.url, settings.backend) != (self.settings.url, self.settings.backend):
            self.models = ()
        self.settings = settings
        self.ready = settings.model in self.models
        self.message = "接続確認済み" if self.ready else "API未確認 / モデルを確認してください"

    # {
    # 責務: [ 選択項目を検証して保存し、ファイルが変わった項目のメモを捨てる ]
    # 処理: [ 1: 件数（60以下）と重複を検証する, 2: 版が変わった項目のメモと版を消す, 3: 選択を保存する ]
    # 引数: [ items: 選択された項目の列 ]
    # 戻り値: [ なし ]
    # }
    def select(self, items):
        values = tuple(items)
        if len(values) > 60 or len({item.id for item in values}) != len(values):
            raise ValueError("Selection must contain at most 60 unique items")
        for item in values:
            version = (item.size, item.modified_ns)
            if item.id in self.versions and self.versions[item.id] != version:
                self.notes.pop(item.id, None)
                self.versions.pop(item.id, None)
        self.selection = values

    # {
    # 責務: [ 選択とAction状態から実行可能なActionの一覧を作る ]
    # 処理: [ 1: 選択・接続・実行中の状態を集める, 2: action_optionsで可否を決める ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[ActionAvailability]: Actionごとの可否 ]
    # }
    def options(self):
        return action_options(self.selection, self.ready, self.busy)

    # {
    # 責務: [ 単一選択中の項目のメモを返す ]
    # 処理: [ 1: 選択が1件か確認する, 2: メモが無ければ空のMediaNotesを返す ]
    # 引数: [ なし ]
    # 戻り値: [ MediaNotes または None ]
    # }
    def current_notes(self):
        if len(self.selection) != 1:
            return None
        return self.notes.get(self.selection[0].id, MediaNotes())

    # {
    # 責務: [ 単一選択の画像のメモを検証して、セッション内に保存する ]
    # 処理: [ 1: 実行中・単一選択・画像であることを確認する, 2: 各項目の長さと合計の上限を確認する, 3: 分析結果の内容が変わったら関連スコアを消す, 4: 手編集としてバックエンドを記録して保存する ]
    # 引数: [ notes: 保存するメモ ]
    # 戻り値: [ なし ]
    # }
    def save_notes(self, notes):
        if self.busy or len(self.selection) != 1 or self.selection[0].kind != "image":
            raise ValueError("編集は単一選択・Action停止中のみ可能です")
        tuple_values = []
        for field in STRING_TUPLE_FIELDS:
            values = getattr(notes, field)
            if len(values) > 2000:
                raise ValueError(f"{field} が多すぎます")
            tuple_values.extend(values)
        text_values = [getattr(notes, field) for field in TEXT_FIELDS]
        all_text = tuple_values + text_values
        if (any(not isinstance(value, str) or len(value) > 8192 for value in all_text)
                or sum(len(value) for value in all_text) > 49152):
            raise ValueError("メモが長すぎます（field上限8192文字）")

        previous = self.notes.get(self.selection[0].id, MediaNotes())
        updates = {}
        if notes.content_tags != previous.content_tags:
            updates["content_scores"] = ()
        if notes.character_tags != previous.character_tags:
            updates["character_scores"] = ()
        if notes.rating != previous.rating:
            updates["rating_scores"] = ()
        analysis_fields = (
            notes.content_tags != previous.content_tags
            or notes.character_tags != previous.character_tags
            or notes.copyright_tags != previous.copyright_tags
            or notes.rating != previous.rating
            or notes.caption != previous.caption
        )
        if analysis_fields:
            updates["tagger_backend"] = "manual-edit"
            updates["tagger_model"] = ""
        if updates:
            notes = replace(notes, **updates)
        self._store(self.selection[0], notes)
        self.message = "セッション内に反映しました。元ファイルへは保存しません"

    # {
    # 責務: [ 項目のメモとファイル版をセッション内に保存する（上限4096件） ]
    # 処理: [ 1: 新規の場合は件数上限を確認する, 2: メモと版を保存する ]
    # 引数: [ item: 対象の項目, notes: 保存するメモ ]
    # 戻り値: [ なし ]
    # }
    def _store(self, item, notes):
        key = item.id
        if key not in self.notes and len(self.notes) >= 4096:
            raise ValueError("セッションのメモ上限4096件に到達しました")
        self.notes[key] = notes
        self.versions[key] = (item.size, item.modified_ns)

    # {
    # 責務: [ Action（接続確認またはタグ付け）の依頼を作り、実行中の状態にする ]
    # 処理: [ 1: 実行中でないか確認する, 2: 設定を検証する, 3: 種別に応じてモデル状態を初期化するか、Actionの可否を確認する, 4: 連番を進めてActionRequestを作る, 5: 進捗メッセージを設定する ]
    # 引数: [ kind: Actionの種別（probeまたはtag等） ]
    # 戻り値: [ ActionRequest: 実行依頼 ]
    # }
    def begin(self, kind):
        if self.busy:
            raise ValueError("Action実行中です")
        validate_settings(self.settings)
        if kind == "probe":
            self.ready = False
            self.models = ()
        else:
            option = next((value for value in self.options() if value.definition.id == kind), None)
            if option is None or not option.enabled:
                raise ValueError(option.reason if option else "Unknown Action")
        self.token += 1
        self.request = ActionRequest(
            self.token,
            kind,
            self.settings,
            self.selection if kind != "probe" else (),
        )
        self._begin_status("接続確認中…" if kind == "probe" else f"タグ付け中: 0/{len(self.selection)}")
        return self.request

    # {
    # 責務: [ Export依頼を作り、実行中の状態にする ]
    # 処理: [ 1: 実行中でないか確認する, 2: 画像1〜60件と出力形式を確認する, 3: 各項目とメモの組を作る, 4: 連番を進めてActionRequestを作る ]
    # 引数: [ settings: Export設定 ]
    # 戻り値: [ ActionRequest: 実行依頼 ]
    # }
    def begin_export(self, settings: ExportSettings):
        if self.busy:
            raise ValueError("Action実行中です")
        if not self.selection or len(self.selection) > 60 or any(item.kind != "image" for item in self.selection):
            raise ValueError("Exportは画像1〜60件を選択してください")
        if not (settings.caption_sidecar or settings.metadata_sidecar or settings.batch_txt_path):
            raise ValueError("少なくとも1つの出力形式を選択してください")
        records = tuple(
            MediaExportRecord(item, self.notes.get(item.id, MediaNotes()))
            for item in self.selection
        )
        self.token += 1
        self.request = ActionRequest(
            self.token,
            "export",
            self.settings,
            self.selection,
            settings,
            records,
        )
        self._begin_status(f"Export準備中: {len(records)}件")
        return self.request

    # {
    # 責務: [ 実行中の状態と進捗メッセージを設定する ]
    # 処理: [ 1: 実行中にする, 2: 成功・失敗の件数と完了済みの記録を初期化する, 3: メッセージを設定する ]
    # 引数: [ message: 表示メッセージ ]
    # 戻り値: [ なし ]
    # }
    def _begin_status(self, message):
        self.busy = True
        self.successes = self.failures = 0
        self.finished = set()
        self.message = message

    # {
    # 責務: [ Actionの開始に失敗したとき、実行中の状態を戻す ]
    # 処理: [ 1: 実行中を解除する, 2: 再試行を促すメッセージにする ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def failed_start(self):
        self.busy = False
        self.message = "Actionを開始できませんでした。前の処理終了を待って再試行してください"

    # {
    # 責務: [ Data層からのイベントを現在の依頼に限って反映する ]
    # 処理: [ 1: 依頼の連番と実行状態を確認する, 2: モデル一覧なら設定とモデルの接続状態を更新する, 3: タグ結果ならメモへ保存する（ファイル版の検証を含む）, 4: Export・エラー・完了の表示を更新する ]
    # 引数: [ events: Data層からのActionEventの列 ]
    # 戻り値: [ tuple[str]: 追加された表示メッセージ ]
    # }
    def accept(self, events):
        messages = []
        for event in events:
            if event.token != self.token or not self.busy or self.request is None:
                continue
            if event.kind == "models":
                self.models = event.models
                model = self.settings.model or event.models[0]
                self.settings = replace(self.settings, model=model)
                self.ready = model in self.models
                self.message = "接続確認済み" if self.ready else "指定モデルは利用不可です。モデルを選択してください"
            elif event.kind == "result" and event.item in self.request.items:
                if event.item.id in self.finished:
                    continue
                self.finished.add(event.item.id)
                try:
                    if event.failed:
                        raise ValueError(event.message)
                    result = parse_tag_result(
                        json.loads(event.message),
                        self.request.settings.threshold,
                        self.request.settings.character_threshold,
                        self.request.settings.backend,
                        self.request.settings.url,
                        self.request.settings.model,
                    )
                    current = next((item for item in self.selection if item.id == event.item.id), event.item)
                    if (current.size, current.modified_ns) != (event.item.size, event.item.modified_ns):
                        raise ValueError("選択中のファイルは更新済みです。古いTag結果は反映しません")
                    previous = self.notes.get(event.item.id, MediaNotes())
                    updated = replace(
                        previous,
                        content_tags=result.content_tags,
                        character_tags=result.character_tags,
                        copyright_tags=result.copyright_tags,
                        rating=result.rating,
                        caption=result.caption,
                        tagger_backend=result.backend,
                        tagger_model=result.model,
                        content_scores=result.content_scores,
                        character_scores=result.character_scores,
                        rating_scores=result.rating_scores,
                    )
                    self._store(event.item, updated)
                    self.successes += 1
                    messages.append(
                        f"Tag: {event.item.name} / {len(result.content_tags)} general"
                        + (f" / rating={result.rating}" if result.rating else "")
                    )
                except (ValueError, TypeError, json.JSONDecodeError) as exc:
                    self.failures += 1
                    messages.append(f"Tag失敗: {event.item.name} / {exc}"[:400])
                self.message = f"Tag: 成功{self.successes} / 失敗{self.failures} / 全{len(self.request.items)}"
            elif event.kind == "exported":
                self.message = event.message
                messages.append(event.message)
            elif event.kind == "error":
                if self.request.kind in ("probe", "tag"):
                    self.ready = False
                self.message = event.message
                messages.append(event.message)
            elif event.kind == "done":
                self.busy = False
                if self.request.kind == "tag":
                    remaining = len(self.request.items) - len(self.finished)
                    self.message = f"{event.message}: 成功{self.successes} / 失敗{self.failures} / 未処理{remaining}"
                elif self.request.kind == "probe" and event.message != "完了":
                    self.ready = False
                    self.message = event.message
                elif self.request.kind == "export" and event.message != "完了":
                    self.message = event.message
                messages.append(self.message)
        return tuple(messages)

    # {
    # 責務: [ 現在のInspectorの状態をスナップショットとして返す ]
    # 処理: [ 1: 設定・モデル・実行状態・接続状態・メッセージを取り出す ]
    # 引数: [ なし ]
    # 戻り値: [ InspectorStatus: 現在の状態 ]
    # }
    def status(self):
        return InspectorStatus(self.settings, self.models, self.busy, self.ready, self.message)
