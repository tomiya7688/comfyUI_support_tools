"""LLM の用途別有効/無効と、用途ごとのモデル割当の判定。

登録済みプロファイルと用途ごとの割当設定から、各用途が「使える / 無効 / 未割当 / モデル欠落」の
どれかを決める純粋ロジック。割当に無いモデルへ自動で切り替える（フォールバック）ことはしない。
GUI 変数・ファイル存在確認・backend 呼び出しは扱わない。
"""

from __future__ import annotations

from dataclasses import dataclass

from comfyui_support_tools.shared.llm_profile.model_profile import LlmModelProfile

# 用途の識別子。新しい用途は、ここへ定数を足して USE_CASES に加える。
USE_CASE_CHAT = "chat"
USE_CASE_PROMPT_GENERATION = "prompt_generation"
USE_CASE_PROMPT_CORRECTION = "prompt_correction"
USE_CASE_LORA_CAPTION = "lora_caption"
USE_CASES = frozenset(
    {
        USE_CASE_CHAT,
        USE_CASE_PROMPT_GENERATION,
        USE_CASE_PROMPT_CORRECTION,
        USE_CASE_LORA_CAPTION,
    }
)

# 判定結果の状態。READY 以外は、その用途で LLM を使わない。
STATUS_READY = "ready"
STATUS_DISABLED = "disabled"
STATUS_UNASSIGNED = "unassigned"
STATUS_MODEL_MISSING = "model_missing"
RESOLUTION_STATUSES = frozenset(
    {STATUS_READY, STATUS_DISABLED, STATUS_UNASSIGNED, STATUS_MODEL_MISSING}
)


# {
#   責務: [_require_use_case: 用途の識別子が既知の値か検証する]
#   処理: [
#     1: 用途の識別子が USE_CASES に含まれるか確認する
#   ]
#   引数: [
#     use_case: 検証対象の用途の識別子
#   ]
#   戻り値: []
#   エラー: [ValueError: 未知の用途の場合]
# }
def _require_use_case(use_case: str) -> None:
    # 未知の用途は、設定の打ち間違いとして扱い、黙って無効にしない
    if use_case not in USE_CASES:
        raise ValueError(f"未知の用途です: {use_case!r}")


# {
#   責務: [UseCaseAssignment: 1つの用途について、有効/無効と使うプロファイルの識別子を保持する]
#   フィールド: [
#     use_case: 用途の識別子（USE_CASES のいずれか）
#     enabled: この用途で LLM を使ってよいか
#     profile_id: この用途で使うプロファイルの識別子。未設定は None
#   ]
#   処理: [
#     1: 用途が既知の値か検証する
#     2: enabled が bool か検証する
#     3: profile_id が None または空でない文字列か検証する
#   ]
#   エラー: [ValueError: いずれかの値が不正な場合]
# }
@dataclass(frozen=True)
class UseCaseAssignment:
    use_case: str
    enabled: bool
    profile_id: str | None = None

    # {
    #   責務: [__post_init__: 生成直後に用途・有効フラグ・プロファイル識別子を検証する]
    #   処理: [
    #     1: 用途が既知の値か検証する
    #     2: enabled が bool か検証する
    #     3: profile_id が None または空でない文字列か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_use_case(self.use_case)
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled は bool で指定してください")
        if self.profile_id is not None and (
            not isinstance(self.profile_id, str) or not self.profile_id.strip()
        ):
            raise ValueError("profile_id は None または空でない文字列で指定してください")


# {
#   責務: [LlmUsageSettings: 登録プロファイルの一覧と用途別の割当を保持し、整合性を検証する]
#   フィールド: [
#     profiles: 登録済みの LlmModelProfile の tuple
#     assignments: 用途ごとの UseCaseAssignment の tuple。割当が無い用途は無効として扱う
#   ]
#   処理: [
#     1: プロファイルの識別子が重複していないか検証する
#     2: 割当の用途が重複していないか検証する
#   ]
#   エラー: [ValueError: 識別子や用途が重複している場合]
#   補足: [
#     割当が参照するプロファイルが無いことは、生成時には拒否しない。判定時に model_missing として返す。
#   ]
# }
@dataclass(frozen=True)
class LlmUsageSettings:
    profiles: tuple[LlmModelProfile, ...] = ()
    assignments: tuple[UseCaseAssignment, ...] = ()

    # {
    #   責務: [__post_init__: 生成直後に list を tuple へ揃え、識別子と用途の重複を検証する]
    #   処理: [
    #     1: profiles と assignments を tuple として保持し直す
    #     2: プロファイルの識別子が重複していないか確認する
    #     3: 割当の用途が重複していないか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 識別子や用途が重複している場合]
    # }
    def __post_init__(self) -> None:
        # list で渡されても比較と保持が一定になるように tuple へ揃える
        object.__setattr__(self, "profiles", tuple(self.profiles))
        object.__setattr__(self, "assignments", tuple(self.assignments))

        profile_ids = [profile.profile_id for profile in self.profiles]
        if len(set(profile_ids)) != len(profile_ids):
            raise ValueError("プロファイルの profile_id が重複しています")

        use_cases = [assignment.use_case for assignment in self.assignments]
        # 同じ用途に2つの割当があると、どちらが有効か決まらないため不正
        if len(set(use_cases)) != len(use_cases):
            raise ValueError("用途の割当が重複しています")


# {
#   責務: [UseCaseResolution: 1つの用途の判定結果（状態と使うプロファイル）を表す]
#   フィールド: [
#     use_case: 判定した用途の識別子
#     status: 判定状態（STATUS_* のいずれか）
#     profile: 状態が ready のときに使うプロファイル。それ以外は None
#   ]
#   処理: [
#     1: 状態が既知の値か検証する
#     2: ready のときだけ profile が設定されていることを確認する
#   ]
#   エラー: [ValueError: 状態が未知、または profile と状態が矛盾する場合]
# }
@dataclass(frozen=True)
class UseCaseResolution:
    use_case: str
    status: str
    profile: LlmModelProfile | None = None

    # {
    #   責務: [__post_init__: 判定結果の状態と profile の組み合わせを検証する]
    #   処理: [
    #     1: 状態が既知の値か検証する
    #     2: ready なら profile が必要、ready 以外なら profile は None であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 状態が未知、または profile と状態が矛盾する場合]
    # }
    def __post_init__(self) -> None:
        if self.status not in RESOLUTION_STATUSES:
            raise ValueError(f"未知の判定状態です: {self.status!r}")
        if self.status == STATUS_READY and self.profile is None:
            raise ValueError("ready の判定には profile が必要です")
        if self.status != STATUS_READY and self.profile is not None:
            raise ValueError("ready 以外の判定では profile を設定できません")


# {
#   責務: [resolve_use_case: 用途ごとに、LLM を使えるか・どのプロファイルを使うかを判定する]
#   処理: [
#     1: 用途が既知の値か検証する
#     2: 用途の割当を探す。無ければ安全側に倒して disabled にする
#     3: 割当が無効なら disabled にする
#     4: 割当にプロファイル識別子が無ければ unassigned にする
#     5: 識別子に対応するプロファイルが登録されていなければ model_missing にする
#     6: プロファイル自体が無効なら disabled にする
#     7: 上記以外は ready として、そのプロファイルを返す
#   ]
#   引数: [
#     settings: 登録プロファイルと用途別の割当を持つ LlmUsageSettings
#     use_case: 判定する用途の識別子（USE_CASES のいずれか）
#   ]
#   戻り値: [
#     resolution: 用途の判定結果（UseCaseResolution）
#   ]
#   エラー: [ValueError: use_case が未知の用途の場合]
#   補足: [
#     モデルが割当に無いときは別のモデルへ切り替えない。判定結果を返し、呼び出し側が扱う。
#   ]
# }
def resolve_use_case(settings: LlmUsageSettings, use_case: str) -> UseCaseResolution:
    _require_use_case(use_case)

    # 用途の割当を探す。割当が無い用途は LLM を使わない（安全側の既定値）
    assignment = next(
        (item for item in settings.assignments if item.use_case == use_case),
        None,
    )
    if assignment is None or not assignment.enabled:
        return UseCaseResolution(use_case=use_case, status=STATUS_DISABLED)

    # プロファイルが割り当てられていなければ、モデル未設定として返す
    if assignment.profile_id is None:
        return UseCaseResolution(use_case=use_case, status=STATUS_UNASSIGNED)

    # 割り当てたプロファイルが登録されていなければ、モデル欠落として返す
    profile = next(
        (item for item in settings.profiles if item.profile_id == assignment.profile_id),
        None,
    )
    if profile is None:
        return UseCaseResolution(use_case=use_case, status=STATUS_MODEL_MISSING)

    # 登録はあるがプロファイル自体が無効なら、用途は無効として扱う
    if not profile.enabled:
        return UseCaseResolution(use_case=use_case, status=STATUS_DISABLED)

    return UseCaseResolution(
        use_case=use_case,
        status=STATUS_READY,
        profile=profile,
    )


# {
#   責務: [resolve_all_use_cases: 既知の全用途について判定結果を用途順に返す]
#   処理: [
#     1: USE_CASES を名前順に並べる
#     2: 各用途について resolve_use_case で判定する
#   ]
#   引数: [
#     settings: 登録プロファイルと用途別の割当を持つ LlmUsageSettings
#   ]
#   戻り値: [
#     resolutions: 用途の名前順に並んだ UseCaseResolution の tuple
#   ]
#   エラー: []
# }
def resolve_all_use_cases(settings: LlmUsageSettings) -> tuple[UseCaseResolution, ...]:
    # 並び順を固定し、同じ設定からは必ず同じ結果列になるようにする
    return tuple(resolve_use_case(settings, use_case) for use_case in sorted(USE_CASES))
