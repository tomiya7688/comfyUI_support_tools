from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# 消去対象の種別（物体・属性・状態・印・文字・アーティファクト）
TARGET_TYPES: tuple[str, ...] = ("object", "attribute", "state", "mark", "text", "artifact")
# 同じ候補が複数ある場合の選択方針
MATCH_POLICIES: tuple[str, ...] = (
    "remove_all",
    "remove_selected",
    "remove_all_except_selected",
    "review_before_erase",
)
# 消去後の補完方針（autoは周囲文脈から自動推定する）
FILL_POLICIES: tuple[str, ...] = (
    "auto",
    "restore_natural_skin",
    "restore_cloth",
    "restore_background",
    "neutral_clean",
    "custom_prompt",
)
# 消去対象外として保護する項目
PRESERVE_RULES: tuple[str, ...] = (
    "identity",
    "expression",
    "hair",
    "clothing",
    "background",
    "style",
)
# 候補が消去対象外になった理由
EXCLUSION_REASONS: tuple[str, ...] = ("low_confidence", "out_of_range", "protected")
# 消去結果の状態
RECORD_STATUSES: tuple[str, ...] = ("applied", "needs_review", "rejected", "no_match")
# 残存確認後の次の行動
RESIDUAL_ACTIONS: tuple[str, ...] = ("accept", "expand_mask_retry", "report_residual")
# 検索語の最大文字数（正規化後）
MAX_QUERY_LENGTH = 200
# 補完指示の最大文字数
MAX_FILL_PROMPT_LENGTH = 500


# {
# 責務: [ _require_int: 値がboolではない整数であることを検証する ]
# 処理: [ 1: boolを除外する, 2: intでなければ例外にする ]
# 引数: [ name: エラー文に出す項目名, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 整数でない場合 ]
# }
def _require_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}は整数で指定してください")


# {
# 責務: [ _require_unit_float: 値がbool以外の数値で0〜1の範囲かを検証する ]
# 処理: [ 1: boolを除外する, 2: 数値型でなければ例外にする, 3: 0〜1の範囲かを確認する ]
# 引数: [ name: エラー文に出す項目名, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 数値でない、または0〜1の範囲外の場合 ]
# }
def _require_unit_float(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")
    if not 0 <= value <= 1:
        raise ValueError(f"{name}は0〜1の範囲で指定してください: {value}")


# {
# 責務: [ _as_tuple: 反復可能な値を不変のtupleへ変換し、非反復の値を拒否する ]
# 処理: [ 1: 値をtupleへ変換を試みる, 2: 非反復（TypeError）なら利用者向けのValueErrorへ変換する ]
# 引数: [ name: エラー文に出す項目名, value: 変換する値 ]
# 戻り値: [ tuple: 変換後の不変の列 ]
# エラー: [ ValueError: 値が反復可能でない場合（None・数値など） ]
# }
def _as_tuple(name: str, value: object) -> tuple:
    try:
        return tuple(value)  # type: ignore[call-overload]
    except TypeError as exc:
        raise ValueError(f"{name}は列（反復可能な値）で指定してください") from exc


# {
# 責務: [ normalize_tag: 検索語（タグ・自然文）を比較用の正規形へ変換する ]
# 処理: [ 1: 文字列かを確認する, 2: 連続空白を1つにまとめ前後を除く, 3: 小文字へ統一する, 4: 空と長すぎる値を拒否する ]
# 引数: [ query: 利用者が入力した検索語 ]
# 戻り値: [ str: 正規化された検索語 ]
# エラー: [ ValueError: 文字列でない、空、または最大長を超える場合 ]
# 補足: [ 自然文から属性・対象を抽出する処理は含まない。後続段階のSemantic Query Resolverが担う ]
# }
def normalize_tag(query: str) -> str:
    if not isinstance(query, str):
        raise ValueError("queryは文字列で指定してください")
    # 空白を正規化して小文字にする（同じ語を同じ形で比較できるようにする）
    normalized = " ".join(query.split()).lower()
    if not normalized:
        raise ValueError("queryは空にできません")
    if len(normalized) > MAX_QUERY_LENGTH:
        raise ValueError(f"queryは{MAX_QUERY_LENGTH}文字以内で指定してください")
    return normalized


# {
# 責務: [ RectRange: 画素座標の半開矩形（左上を含み右下を含まない）を表す不変の範囲 ]
# フィールド: [ left: 左端のx座標, top: 上端のy座標, right: 右端のx座標（含まない）, bottom: 下端のy座標（含まない） ]
# 処理: [ 1: 各座標が整数かを検証する, 2: 負の座標を拒否する, 3: 幅と高さが正かを検証する ]
# 補足: [ 範囲制約（tag + range）と候補の矩形に使う。自然文の位置指定はこの矩形へ変換済みである前提 ]
# }
@dataclass(frozen=True)
class RectRange:
    left: int
    top: int
    right: int
    bottom: int

    # {
    # 責務: [ __post_init__: 生成直後の矩形が整数座標で幅・高さが正かを検証する ]
    # 処理: [ 1: 各座標を整数として確認する, 2: 負の座標を拒否する, 3: right > left と bottom > top を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 座標が整数でない、負、または幅・高さが0以下の場合 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (
            ("left", self.left),
            ("top", self.top),
            ("right", self.right),
            ("bottom", self.bottom),
        ):
            _require_int(name, value)
        if self.left < 0 or self.top < 0:
            raise ValueError("範囲の座標は0以上で指定してください")
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("範囲の幅と高さは1以上で指定してください")

    # {
    # 責務: [ intersects: 2つの矩形が1画素以上重なるかを判定する ]
    # 処理: [ 1: x方向の重なりを確認する, 2: y方向の重なりを確認する, 3: 両方が重なれば真を返す ]
    # 引数: [ other: 比較対象の矩形 ]
    # 戻り値: [ bool: 重なる場合 True ]
    # }
    def intersects(self, other: RectRange) -> bool:
        return (
            self.left < other.right
            and other.left < self.right
            and self.top < other.bottom
            and other.top < self.bottom
        )

    # {
    # 責務: [ center_inside: 自身の中心点が別の矩形の内側にあるかを判定する ]
    # 処理: [ 1: 中心の2倍座標を整数で求める, 2: 別矩形の2倍座標と比較する, 3: 半開区間で判定する ]
    # 引数: [ other: 包含先の矩形 ]
    # 戻り値: [ bool: 中心点が other の内側にある場合 True ]
    # 補足: [ 候補が範囲をまたぐ場合は中心点で所属を決め、判定を決定的にする ]
    # }
    def center_inside(self, other: RectRange) -> bool:
        # 中心の2倍座標にすると、整数演算だけで半開区間の判定ができる
        center_x2 = self.left + self.right
        center_y2 = self.top + self.bottom
        return (
            2 * other.left <= center_x2 < 2 * other.right
            and 2 * other.top <= center_y2 < 2 * other.bottom
        )


# {
# 責務: [ MaskSpec: 画像と同じ大きさの二値マスクを不変に保持する ]
# フィールド: [ width: 横幅, height: 縦幅, bits: 行優先の二値画素列（長さは width × height） ]
# 処理: [ 1: 寸法と画素数を検証する, 2: 各画素がboolかを検証する, 3: 前景の外接矩形を求める ]
# 補足: [ 手動修正マスクと自動生成マスクの共通形。画像サイズとの一致は validate_target_for_image で確認する ]
# }
@dataclass(frozen=True)
class MaskSpec:
    width: int
    height: int
    bits: tuple[bool, ...]

    # {
    # 責務: [ __post_init__: マスクの寸法・画素数・画素の型を検証し、画素列を不変のtupleにする ]
    # 処理: [ 1: 画素列を反復可能か確かめてtupleへ変換する, 2: 寸法が1以上の整数かを確認する, 3: 画素数が幅×高さと一致するかを確認する, 4: 各画素がboolかを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 画素列が反復可能でない、寸法・画素数・画素の型が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "bits", _as_tuple("bits", self.bits))
        for name, value in (("width", self.width), ("height", self.height)):
            _require_int(name, value)
            if value < 1:
                raise ValueError(f"{name}は1以上で指定してください")
        if len(self.bits) != self.width * self.height:
            raise ValueError("マスクの画素数が幅×高さと一致しません")
        if any(not isinstance(bit, bool) for bit in self.bits):
            raise ValueError("マスクの画素はboolで指定してください")

    # {
    # 責務: [ bounding_box: 前景画素の外接矩形を返す ]
    # 処理: [ 1: 前景画素の座標を行優先で走査する, 2: 最小と最大の座標を求める, 3: 前景が無ければNoneを返す ]
    # 引数: [ なし ]
    # 戻り値: [ RectRange | None: 前景の外接矩形、前景が無い場合はNone ]
    # }
    def bounding_box(self) -> RectRange | None:
        xs: list[int] = []
        ys: list[int] = []
        for index, bit in enumerate(self.bits):
            if bit:
                ys.append(index // self.width)
                xs.append(index % self.width)
        if not xs:
            return None
        return RectRange(min(xs), min(ys), max(xs) + 1, max(ys) + 1)


# {
# 責務: [ SemanticEraseTarget: 消去対象の意味指定（タグ・範囲・方針）を不変に保持する ]
# フィールド: [ query: 利用者の入力（正規化前）, normalized_tag: 正規化済みの検索語, target_type: 消去対象の種別, match_policy: 同一候補の選択方針, fill_policy: 消去後の補完方針, range_constraint: 位置制約の矩形（無ければNone）, mask: 手動または自動の二値マスク（無ければNone）, fill_prompt: 補完指示（custom_promptでは必須）, preserve_rules: 保護する項目の列, confidence_threshold: 候補を採用する最低信頼度 ]
# 処理: [ 1: 検索語の正規化結果と normalized_tag の一致を確認する, 2: 種別・方針・補完方針の値域を確認する, 3: 範囲・マスク・補完指示の型と組み合わせを確認する, 4: 保護項目の値域と重複を確認する, 5: 信頼度の範囲を確認する ]
# 補足: [ 直接生成せず build_target を通すことを想定する ]
# }
@dataclass(frozen=True)
class SemanticEraseTarget:
    query: str
    normalized_tag: str
    target_type: str
    match_policy: str
    fill_policy: str = "auto"
    range_constraint: RectRange | None = None
    mask: MaskSpec | None = None
    fill_prompt: str | None = None
    preserve_rules: tuple[str, ...] = ()
    confidence_threshold: float = 0.5

    # {
    # 責務: [ __post_init__: 消去対象の全項目が仕様の値域と組み合わせに収まるかを検証する ]
    # 処理: [ 1: 正規化済みの検索語を確認する, 2: 種別・方針・補完方針の値域を確認する, 3: 範囲とマスクの型を確認する, 4: 補完指示の組み合わせを確認する, 5: 保護項目を列へ変換して確認する, 6: 信頼度を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: いずれかの項目が仕様外の場合、または保護項目が反復可能でない場合 ]
    # }
    def __post_init__(self) -> None:
        if normalize_tag(self.query) != self.normalized_tag:
            raise ValueError("normalized_tagがqueryの正規化結果と一致しません")
        if self.target_type not in TARGET_TYPES:
            raise ValueError(f"target_typeは{TARGET_TYPES}のいずれかで指定してください")
        if self.match_policy not in MATCH_POLICIES:
            raise ValueError(f"match_policyは{MATCH_POLICIES}のいずれかで指定してください")
        if self.fill_policy not in FILL_POLICIES:
            raise ValueError(f"fill_policyは{FILL_POLICIES}のいずれかで指定してください")
        if self.range_constraint is not None and not isinstance(self.range_constraint, RectRange):
            raise ValueError("range_constraintはRectRangeで指定してください")
        if self.mask is not None and not isinstance(self.mask, MaskSpec):
            raise ValueError("maskはMaskSpecで指定してください")
        # 補完指示は custom_prompt のとき必須、それ以外は任意（指定時も長さだけ確認する）
        if self.fill_policy == "custom_prompt":
            if not isinstance(self.fill_prompt, str) or not self.fill_prompt.strip():
                raise ValueError("custom_promptの補完指示は空にできません")
        if self.fill_prompt is not None:
            if not isinstance(self.fill_prompt, str):
                raise ValueError("fill_promptは文字列で指定してください")
            if len(self.fill_prompt) > MAX_FILL_PROMPT_LENGTH:
                raise ValueError(f"fill_promptは{MAX_FILL_PROMPT_LENGTH}文字以内で指定してください")
        # 保護項目は既定の一覧に含まれ、同じ項目を重複させないこと
        rules = _as_tuple("preserve_rules", self.preserve_rules)
        object.__setattr__(self, "preserve_rules", rules)
        for rule in rules:
            if rule not in PRESERVE_RULES:
                raise ValueError(f"preserve_rulesは{PRESERVE_RULES}の要素で指定してください")
        if len(set(rules)) != len(rules):
            raise ValueError("preserve_rulesに重複があります")
        _require_unit_float("confidence_threshold", self.confidence_threshold)


# {
# 責務: [ build_target: 利用者の入力から正規化済みのSemanticEraseTargetを作る ]
# 処理: [ 1: queryを正規化する, 2: 正規化結果を保持してSemanticEraseTargetを生成する, 3: 生成時の検証を通す ]
# 引数: [ query: 検索語, target_type: 消去対象の種別, match_policy: 選択方針, fill_policy: 補完方針, range_constraint: 位置制約の矩形, mask: 二値マスク, fill_prompt: 補完指示, preserve_rules: 保護項目の列, confidence_threshold: 採用する最低信頼度 ]
# 戻り値: [ SemanticEraseTarget: 検証済みの消去対象 ]
# エラー: [ ValueError: 入力のいずれかが仕様外の場合、または保護項目の列が反復可能でない場合 ]
# }
def build_target(
    query: str,
    *,
    target_type: str,
    match_policy: str,
    fill_policy: str = "auto",
    range_constraint: RectRange | None = None,
    mask: MaskSpec | None = None,
    fill_prompt: str | None = None,
    preserve_rules: Sequence[str] = (),
    confidence_threshold: float = 0.5,
) -> SemanticEraseTarget:
    return SemanticEraseTarget(
        query=query,
        normalized_tag=normalize_tag(query),
        target_type=target_type,
        match_policy=match_policy,
        fill_policy=fill_policy,
        range_constraint=range_constraint,
        mask=mask,
        fill_prompt=fill_prompt,
        preserve_rules=_as_tuple("preserve_rules", preserve_rules),
        confidence_threshold=confidence_threshold,
    )


# {
# 責務: [ validate_target_for_image: 消去対象の範囲とマスクが対象画像の大きさに収まるかを検証する ]
# 処理: [ 1: 画像寸法を整数として確認する, 2: 範囲が画像内かを確認する, 3: マスクの寸法が画像と一致するかを確認する ]
# 引数: [ target: 検証する消去対象, image_width: 画像の横幅, image_height: 画像の縦幅 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 画像寸法が不正、範囲が画像外、またはマスク寸法が不一致の場合 ]
# }
def validate_target_for_image(
    target: SemanticEraseTarget, image_width: int, image_height: int
) -> None:
    _require_int("image_width", image_width)
    _require_int("image_height", image_height)
    if image_width < 1 or image_height < 1:
        raise ValueError("画像の幅と高さは1以上で指定してください")
    rng = target.range_constraint
    if rng is not None and (rng.right > image_width or rng.bottom > image_height):
        raise ValueError("range_constraintが画像の外に出ています")
    mask = target.mask
    if mask is not None and (mask.width != image_width or mask.height != image_height):
        raise ValueError("maskの寸法が画像と一致しません")


# {
# 責務: [ RegionCandidate: 検出・分割で得た消去候補の矩形と信頼度を不変に保持する ]
# フィールド: [ candidate_id: 候補の識別子, bbox: 候補の外接矩形, confidence: 検出の信頼度（0〜1）, source: 候補を作った手段（例: manual, grounding）]
# 処理: [ 1: 識別子と由来が空でないかを確認する, 2: 矩形の型を確認する, 3: 信頼度の範囲を確認する ]
# 補足: [ 検出器やマスク生成の実装は後続段階。本段階は結果の形だけを定義する ]
# }
@dataclass(frozen=True)
class RegionCandidate:
    candidate_id: str
    bbox: RectRange
    confidence: float
    source: str

    # {
    # 責務: [ __post_init__: 候補の識別子・矩形・信頼度・由来が仕様どおりかを検証する ]
    # 処理: [ 1: 識別子と由来が空でない文字列かを確認する, 2: 矩形の型を確認する, 3: 信頼度が0〜1かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: いずれかの項目が仕様外の場合 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (("candidate_id", self.candidate_id), ("source", self.source)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name}は空でない文字列で指定してください")
        if not isinstance(self.bbox, RectRange):
            raise ValueError("bboxはRectRangeで指定してください")
        _require_unit_float("confidence", self.confidence)


# {
# 責務: [ MatchPlan: 候補の選択結果（消去・確認待ち・除外）を不変に保持する ]
# フィールド: [ erase: 今回消去する候補, review: 利用者の確認を待つ候補, excluded: 除外された候補の（識別子, 理由）の列 ]
# 処理: [ 1: 各候補の所属をタプルとして保持する ]
# 補足: [ 除外理由は EXCLUSION_REASONS のいずれか ]
# }
@dataclass(frozen=True)
class MatchPlan:
    erase: tuple[RegionCandidate, ...]
    review: tuple[RegionCandidate, ...]
    excluded: tuple[tuple[str, str], ...]


# {
# 責務: [ plan_matches: 候補に信頼度・範囲・保護領域・選択方針を適用し、消去計画を作る ]
# 処理: [ 1: 候補の識別子の重複を拒否する, 2: 信頼度・範囲・保護領域の順に除外する, 3: review_before_erase なら全候補を確認待ちにする, 4: remove_all は残りを全て消去する, 5: remove_selected と remove_all_except_selected は選択IDを基準に分ける ]
# 引数: [ candidates: 検出された候補の列, target: 消去対象, protected_regions: 保護領域の矩形の列, selected_id: 利用者が選んだ候補のID（選択系の方針で必須） ]
# 戻り値: [ MatchPlan: 消去・確認待ち・除外の計画 ]
# エラー: [ ValueError: 候補の型が不正、候補IDが重複、選択IDが無い・除外済みの場合 ]
# 補足: [ 範囲は候補の中心点で判定する。保護領域は候補の矩形が1画素でも重なれば除外する（安全側） ]
# }
def plan_matches(
    candidates: Sequence[RegionCandidate],
    target: SemanticEraseTarget,
    protected_regions: Sequence[RectRange] = (),
    selected_id: str | None = None,
) -> MatchPlan:
    # 候補の型を先に確認し、属性エラーを外へ漏らさない
    for candidate in candidates:
        if not isinstance(candidate, RegionCandidate):
            raise ValueError("candidatesの要素はRegionCandidateで指定してください")
    ids = [candidate.candidate_id for candidate in candidates]
    if len(set(ids)) != len(ids):
        raise ValueError("候補のcandidate_idが重複しています")

    eligible: list[RegionCandidate] = []
    excluded: list[tuple[str, str]] = []
    for candidate in candidates:
        # 信頼度が閾値未満の候補は採用しない
        if candidate.confidence < target.confidence_threshold:
            excluded.append((candidate.candidate_id, "low_confidence"))
            continue
        # 範囲制約がある場合は、中心点が範囲内の候補だけを残す
        rng = target.range_constraint
        if rng is not None and not candidate.bbox.center_inside(rng):
            excluded.append((candidate.candidate_id, "out_of_range"))
            continue
        # 保護領域に少しでも重なる候補は消去しない
        if any(candidate.bbox.intersects(region) for region in protected_regions):
            excluded.append((candidate.candidate_id, "protected"))
            continue
        eligible.append(candidate)

    policy = target.match_policy
    if policy == "review_before_erase":
        return MatchPlan(erase=(), review=tuple(eligible), excluded=tuple(excluded))
    if policy == "remove_all":
        return MatchPlan(erase=tuple(eligible), review=(), excluded=tuple(excluded))

    # 選択系の方針は、選択IDが適格な候補の中に存在することを要求する
    eligible_ids = {candidate.candidate_id for candidate in eligible}
    if selected_id is None or selected_id not in eligible_ids:
        raise ValueError("選択IDが無いか、消去対象の候補ではありません")
    if policy == "remove_selected":
        erase = [c for c in eligible if c.candidate_id == selected_id]
    else:
        # remove_all_except_selected: 選択した候補だけを残す
        erase = [c for c in eligible if c.candidate_id != selected_id]
    return MatchPlan(erase=tuple(erase), review=(), excluded=tuple(excluded))


# {
# 責務: [ EraseRecord: 1回の消去操作の結果を不変の履歴レコードとして保持する ]
# フィールド: [ operation_index: 操作の通し番号（1始まり）, normalized_tag: 正規化済みの検索語, target_type: 消去対象の種別, status: 結果の状態, erased_ids: 消去した候補のID, review_ids: 確認待ちの候補のID, excluded: 除外された候補の（ID, 理由）, residual_score: 残存確認の信頼度（未確認ならNone）, original_kept: 元画像を保持したか ]
# 処理: [ 1: 操作番号・状態・残存信頼度を検証する, 2: original_kept が真であることを確認する ]
# 補足: [ 消去は破壊的上書きにせず、元画像を保持する履歴として扱う（original_kept は常に真） ]
# }
@dataclass(frozen=True)
class EraseRecord:
    operation_index: int
    normalized_tag: str
    target_type: str
    status: str
    erased_ids: tuple[str, ...]
    review_ids: tuple[str, ...]
    excluded: tuple[tuple[str, str], ...]
    residual_score: float | None = None
    original_kept: bool = True

    # {
    # 責務: [ __post_init__: 履歴レコードの値域と非破壊の不変条件を検証する ]
    # 処理: [ 1: 操作番号が1以上の整数かを確認する, 2: 状態の値域を確認する, 3: 残存信頼度が無いか0〜1かを確認する, 4: original_kept が真かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: いずれかが仕様外、または元画像を保持しない設定の場合 ]
    # }
    def __post_init__(self) -> None:
        _require_int("operation_index", self.operation_index)
        if self.operation_index < 1:
            raise ValueError("operation_indexは1以上で指定してください")
        if self.status not in RECORD_STATUSES:
            raise ValueError(f"statusは{RECORD_STATUSES}のいずれかで指定してください")
        if self.residual_score is not None:
            _require_unit_float("residual_score", self.residual_score)
        # 非破壊の不変条件: 元画像を上書きする記録は許容しない
        if self.original_kept is not True:
            raise ValueError("元画像は保持する必要があります（破壊的上書きは非対応）")


# {
# 責務: [ build_erase_record: 消去計画と残存確認の結果から1回分の履歴レコードを作る ]
# 処理: [ 1: 確認待ちがあれば needs_review とする, 2: 消去があれば applied とする, 3: 除外のみなら rejected とする, 4: どちらも無ければ no_match としてレコードを作る ]
# 引数: [ operation_index: 操作の通し番号, target: 消去対象, plan: plan_matches の結果, residual_score: 残存確認の信頼度（未確認ならNone）]
# 戻り値: [ EraseRecord: 作成した履歴レコード ]
# エラー: [ ValueError: 操作番号・残存信頼度が仕様外の場合 ]
# }
def build_erase_record(
    operation_index: int,
    target: SemanticEraseTarget,
    plan: MatchPlan,
    residual_score: float | None = None,
) -> EraseRecord:
    if plan.review:
        status = "needs_review"
    elif plan.erase:
        status = "applied"
    elif plan.excluded:
        status = "rejected"
    else:
        status = "no_match"
    return EraseRecord(
        operation_index=operation_index,
        normalized_tag=target.normalized_tag,
        target_type=target.target_type,
        status=status,
        erased_ids=tuple(c.candidate_id for c in plan.erase),
        review_ids=tuple(c.candidate_id for c in plan.review),
        excluded=plan.excluded,
        residual_score=residual_score,
    )


# {
# 責務: [ decide_residual_action: 消去後に再検出した残存信頼度から次の行動を決める ]
# 処理: [ 1: 入力の型と範囲を確認する, 2: 残存信頼度が閾値未満なら accept とする, 3: 試行回数が上限未満なら expand_mask_retry とする, 4: それ以外は report_residual とする ]
# 引数: [ residual_score: 再検出での残存信頼度, confidence_threshold: 残存とみなす閾値, attempt: 現在の試行回数（1始まり）, max_attempts: 試行の上限 ]
# 戻り値: [ str: RESIDUAL_ACTIONS のいずれか ]
# エラー: [ ValueError: 入力が仕様外の場合 ]
# 補足: [ 残存とみなすのは residual_score が閾値以上の場合。全画像の再生成は行わず、マスク拡張による局所retryだけを選ぶ ]
# }
def decide_residual_action(
    residual_score: float,
    confidence_threshold: float,
    attempt: int,
    max_attempts: int,
) -> str:
    _require_unit_float("residual_score", residual_score)
    _require_unit_float("confidence_threshold", confidence_threshold)
    _require_int("attempt", attempt)
    _require_int("max_attempts", max_attempts)
    if attempt < 1 or max_attempts < 1:
        raise ValueError("attemptとmax_attemptsは1以上で指定してください")
    # 閾値未満なら対象は残っていないとみなす
    if residual_score < confidence_threshold:
        return "accept"
    # 残存時は、試行上限まで局所のマスク拡張で再試行する
    if attempt < max_attempts:
        return "expand_mask_retry"
    return "report_residual"
