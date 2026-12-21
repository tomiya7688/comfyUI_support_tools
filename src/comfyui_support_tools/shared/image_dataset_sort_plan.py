"""画像データセットの分類結果から、コピー/移動の計画を作る純粋関数群。

モデル呼び出しや実ファイル操作は行わず、分類結果を入力として受け取る。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from typing import Literal

from .dry_run_contract import ApplyPlan, PlannedAction, build_apply_plan, require_confirmation

UNCERTAIN_LABEL = "uncertain"
_FORBIDDEN_LABEL_CHARS = ("/", "\\", ":", "*", "?", '"', "<", ">", "|")

TransferMode = Literal["copy", "move"]
LayoutStrategy = Literal["nested", "flat"]
CollisionPolicy = Literal["suffix", "skip"]


# {
#   責務: [ImageClassification: 1画像分の分類結果（軸ごとの複数label・不確実フラグ・sidecar）を表す不変の値]
#   フィールド: [source_path: 元画像のパス, labels: 軸名から複数labelへの写像, uncertain: 利用者または分類器が不確実と判定したか, sidecar_paths: 画像に対応するsidecarの元パス, manually_corrected: 手動修正済みか]
#   処理: [生成時にsource_pathが空でないことを検証する]
#   エラー: [ValueError: source_pathが空白のみ、またはlabelsの値が文字列でない場合]
# }
@dataclass(frozen=True)
class ImageClassification:
    source_path: str
    labels: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    uncertain: bool = False
    sidecar_paths: tuple[str, ...] = ()
    manually_corrected: bool = False

    # {
    #   責務: [__post_init__: 生成直後に入力を検証し、内部表現を不変に固定する]
    #   処理: [source_pathが空白のみでないか確認する, labelsの値をタプルへ固定する, sidecar_pathsをタプルへ固定する]
    #   引数: []
    #   戻り値: [None]
    #   エラー: [ValueError: source_pathが空、またはlabelsの値が文字列の並びでない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.source_path, str) or not self.source_path.strip():
            raise ValueError("source_pathは空でない文字列で指定してください")
        normalized: dict[str, tuple[str, ...]] = {}
        for axis, values in self.labels.items():
            if isinstance(values, str):
                raise ValueError("labelsの値は文字列の並び（タプル等）で指定してください")
            normalized[axis] = tuple(values)
        object.__setattr__(self, "labels", normalized)
        object.__setattr__(self, "sidecar_paths", tuple(self.sidecar_paths))


# {
#   責務: [SortAction: 1件の計画済みコピー/移動操作（元・先・操作種別・画像かsidecarか）を表す不変の値]
#   フィールド: [source_path: 元パス, destination: 出力ルートからの相対先パス（posix形式）, operation: copyかmove, kind: imageかsidecar]
#   処理: [生成時に値の整合性を検証する]
#   エラー: [ValueError: source_path・destinationが空、またはoperation・kindが想定外の場合]
# }
@dataclass(frozen=True)
class SortAction:
    source_path: str
    destination: str
    operation: TransferMode
    kind: Literal["image", "sidecar"]

    # {
    #   責務: [__post_init__: 操作の入力値が有効かを検証する]
    #   処理: [source_pathとdestinationが空でないことを確かめる, operationとkindが許可値か確かめる]
    #   引数: []
    #   戻り値: [None]
    #   エラー: [ValueError: 空の値または許可されていない操作種別・種類の場合]
    # }
    def __post_init__(self) -> None:
        if not self.source_path.strip() or not self.destination.strip():
            raise ValueError("source_pathとdestinationは空でない文字列で指定してください")
        if self.operation not in ("copy", "move"):
            raise ValueError("operationはcopyまたはmoveで指定してください")
        if self.kind not in ("image", "sidecar"):
            raise ValueError("kindはimageまたはsidecarで指定してください")


# {
#   責務: [SortManifestEntry: 1画像分のmanifest記録（予測label・不確実フラグ・元と先のパス・操作）を表す不変の値]
#   フィールド: [source_path: 元画像のパス, destination: 先の画像パス（出力ルートからの相対）, labels: 軸ごとの採用label, uncertain: 不確実として隔離したか, manually_corrected: 手動修正が反映されたか, skipped: 衝突によりスキップしたか]
#   処理: [build_sort_planが生成し、以後は変更しない]
# }
@dataclass(frozen=True)
class SortManifestEntry:
    source_path: str
    destination: str | None
    labels: Mapping[str, tuple[str, ...]]
    uncertain: bool
    manually_corrected: bool
    skipped: bool


# {
#   責務: [SortPlan: 振り分け計画全体（操作列・manifest・適用計画・dry-run状態）を表す不変の値]
#   フィールド: [output_root: 出力ルートのパス, actions: 計画済み操作の不変タプル, manifest: 画像ごとのmanifest記録, apply_plan: 確認要否判定に使うApplyPlan, dry_run: 実行を行わない計画かどうか]
#   処理: [build_sort_planが生成し、以後は変更しない]
#   補足: [実ファイルへの適用は行わない。適用時はrequire_confirmationで確認を要求する]
# }
@dataclass(frozen=True)
class SortPlan:
    output_root: str
    actions: tuple[SortAction, ...]
    manifest: tuple[SortManifestEntry, ...]
    apply_plan: ApplyPlan
    dry_run: bool


# {
#   責務: [validate_label: 出力先パスの部品として安全なlabelかを検証する]
#   処理: [空白のみでないか確認する, パス区切りや禁止文字・「.」「..」を含まないか確認する]
#   引数: [label: 検証するlabel文字列]
#   戻り値: [None]
#   エラー: [ValueError: labelが空、または出力先パスとして不正な場合]
# }
def validate_label(label: str) -> None:
    if not isinstance(label, str) or not label.strip():
        raise ValueError("labelは空でない文字列で指定してください")
    if label in (".", "..") or any(char in label for char in _FORBIDDEN_LABEL_CHARS):
        raise ValueError(f"labelに出力先パスとして使えない文字があります: {label!r}")


# {
#   責務: [apply_manual_corrections: 手動修正を分類結果へ反映し、manifestに残せるようにする]
#   処理: [修正対象のsource_pathを分類結果から探す, 修正されたaxisのlabelを差し替える, manually_correctedをTrueにする, 修正が無い分類はそのまま返す]
#   引数: [classifications: 元の分類結果の列, corrections: source_pathから軸ごとの修正後labelへの写像]
#   戻り値: [list[ImageClassification]: 修正を反映した新しい分類結果の列（入力は変更しない）]
#   エラー: [ValueError: 修正対象のsource_pathが分類結果に無い場合、または修正labelが不正な場合]
# }
def apply_manual_corrections(
    classifications: Iterable[ImageClassification],
    corrections: Mapping[str, Mapping[str, tuple[str, ...]]],
) -> list[ImageClassification]:
    items = list(classifications)
    known = {item.source_path for item in items}
    missing = [path for path in corrections if path not in known]
    if missing:
        raise ValueError(f"修正対象の画像が分類結果にありません: {missing[0]}")

    result: list[ImageClassification] = []
    for item in items:
        axis_fixes = corrections.get(item.source_path)
        if not axis_fixes:
            result.append(item)
            continue
        new_labels = dict(item.labels)
        for axis, values in axis_fixes.items():
            for value in values:
                validate_label(value)
            new_labels[axis] = tuple(values)
        result.append(replace(item, labels=new_labels, manually_corrected=True))
    return result


# {
#   責務: [_resolve_axis_labels: 1軸ぶんの採用labelを決める（不確実なら専用labelへ隔離し、強制分類しない）]
#   処理: [不確実フラグがTrueなら隔離labelを返す, 候補が空なら隔離labelを返す, 先頭labelを採用する]
#   引数: [item: 対象の分類結果, axis: 軸名]
#   戻り値: [str: 採用する出力用label]
#   エラー: [ValueError: 採用labelが出力先パスとして不正な場合]
# }
def _resolve_axis_label(item: ImageClassification, axis: str) -> str:
    candidates = item.labels.get(axis, ())
    if item.uncertain or not candidates:
        return UNCERTAIN_LABEL
    chosen = candidates[0]
    validate_label(chosen)
    return chosen


# {
#   責務: [_directory_for: 採用labelから出力先の相対ディレクトリを組み立てる]
#   処理: [nestedなら軸名とlabelを交互に並べる, flatなら軸順のlabelを「__」で連結する]
#   引数: [chosen: 軸名から採用labelへの順序付き写像, layout: 出力レイアウト]
#   戻り値: [str: 出力ルートからの相対ディレクトリ（posix形式）]
#   エラー: [ValueError: layoutが想定外の場合]
# }
def _directory_for(chosen: Mapping[str, str], layout: LayoutStrategy) -> str:
    if layout == "nested":
        parts: list[str] = []
        for axis, label in chosen.items():
            parts.extend([axis, label])
        return str(PurePosixPath(*parts))
    if layout == "flat":
        return "__".join(chosen.values())
    raise ValueError("layoutはnestedまたはflatで指定してください")


# {
#   責務: [_sidecar_suffix: sidecarのファイル名から画像stemを除いた接尾辞を取り出す]
#   処理: [sidecar名が画像stemで始まるか確認する, 始まる場合は残りを接尾辞として返す]
#   引数: [image_stem: 画像のstem, sidecar_name: sidecarのファイル名]
#   戻り値: [str: 接尾辞（例: .txt）]
#   エラー: [ValueError: sidecar名が画像stemで始まらない場合]
# }
def _sidecar_suffix(image_stem: str, sidecar_name: str) -> str:
    if not sidecar_name.startswith(image_stem):
        raise ValueError(f"sidecarの名前が画像stemで始まっていません: {sidecar_name}")
    return sidecar_name[len(image_stem) :]


# {
#   責務: [build_sort_plan: 分類結果からcopy/moveの振り分け計画とmanifestを作る（純粋関数・I/Oなし）]
#   処理: [入力の検証と元パスの重複確認をする, 画像ごとに軸別の採用labelと先ディレクトリを決める, 同名衝突をsuffixまたはskipで解決する, 画像とsidecarの操作を作る, 確認要否判定用のApplyPlanを作る]
#   引数: [classifications: ImageClassificationの列, output_root: 出力ルートのパス, axis_order: 出力に使う軸名の順序, mode: copyかmove, layout: nestedかflat, collision: 同名時の方針（suffixは連番付与、skipは付与せず除外）, existing_destinations: 出力ルート内に既に存在する先の相対パス集合, dry_run: 実行しない計画としてマークするか（既定True）]
#   戻り値: [SortPlan: 操作列・manifest・適用計画・dry-run状態を持つ不変の計画]
#   エラー: [ValueError: 入力の不備（重複元パス、不正なlabel、sidecar名の不整合、想定外のmode・layout・collision）]
#   副作用: [なし。ファイルは読み書きしない]
#   補足: [既存ファイルは上書きしない。moveの操作は破壊的として適用計画に含まれる]
# }
def build_sort_plan(
    classifications: Iterable[ImageClassification],
    *,
    output_root: str,
    axis_order: Iterable[str],
    mode: TransferMode = "copy",
    layout: LayoutStrategy = "nested",
    collision: CollisionPolicy = "suffix",
    existing_destinations: Iterable[str] = (),
    dry_run: bool = True,
) -> SortPlan:
    if mode not in ("copy", "move"):
        raise ValueError("modeはcopyまたはmoveで指定してください")
    if layout not in ("nested", "flat"):
        raise ValueError("layoutはnestedまたはflatで指定してください")
    if collision not in ("suffix", "skip"):
        raise ValueError("collisionはsuffixまたはskipで指定してください")
    if not output_root.strip():
        raise ValueError("output_rootは空でない文字列で指定してください")

    items = list(classifications)
    axes = tuple(axis_order)
    if not axes:
        raise ValueError("axis_orderには1つ以上の軸名を指定してください")
    seen_sources: set[str] = set()
    for item in items:
        if item.source_path in seen_sources:
            raise ValueError(f"元パスが重複しています: {item.source_path}")
        seen_sources.add(item.source_path)

    # 既存の先と、この計画内で既に確保した先の名前を同じ集合で管理する
    taken: set[str] = {PurePosixPath(path).as_posix() for path in existing_destinations}
    actions: list[SortAction] = []
    manifest: list[SortManifestEntry] = []
    transfer = "move" if mode == "move" else "copy"

    for item in items:
        # 軸ごとの採用labelを、軸順を保ったまま決める
        chosen = {axis: _resolve_axis_label(item, axis) for axis in axes}
        directory = _directory_for(chosen, layout)
        source = PurePosixPath(item.source_path.replace("\\", "/"))
        image_stem = source.stem
        sidecar_suffixes = [
            (sidecar, _sidecar_suffix(image_stem, PurePosixPath(sidecar.replace("\\", "/")).name))
            for sidecar in item.sidecar_paths
        ]

        # 画像名とsidecar名が全て未使用になる最初の連番stemを選ぶ
        chosen_stem: str | None = None
        index = 1
        while chosen_stem is None:
            stem = image_stem if index == 1 else f"{image_stem}_{index}"
            names = [f"{stem}{source.suffix}"] + [
                f"{stem}{suffix}" for _, suffix in sidecar_suffixes
            ]
            paths = [f"{directory}/{name}" for name in names]
            if not any(path in taken for path in paths):
                chosen_stem = stem
                taken.update(paths)
            elif collision == "skip":
                break
            index += 1

        if chosen_stem is None:
            manifest.append(
                SortManifestEntry(
                    source_path=item.source_path,
                    destination=None,
                    labels=dict(item.labels),
                    uncertain=item.uncertain,
                    manually_corrected=item.manually_corrected,
                    skipped=True,
                )
            )
            continue

        image_dest = f"{directory}/{chosen_stem}{source.suffix}"
        actions.append(SortAction(item.source_path, image_dest, transfer, "image"))
        for sidecar, suffix in sidecar_suffixes:
            actions.append(
                SortAction(sidecar, f"{directory}/{chosen_stem}{suffix}", transfer, "sidecar")
            )
        manifest.append(
            SortManifestEntry(
                source_path=item.source_path,
                destination=image_dest,
                labels=dict(item.labels),
                uncertain=item.uncertain,
                manually_corrected=item.manually_corrected,
                skipped=False,
            )
        )

    planned = [
        PlannedAction(
            target=action.destination,
            operation=action.operation,
            destructive=action.operation == "move",
        )
        for action in actions
    ]
    return SortPlan(
        output_root=output_root,
        actions=tuple(actions),
        manifest=tuple(manifest),
        apply_plan=build_apply_plan(planned),
        dry_run=dry_run,
    )


# {
#   責務: [confirm_sort_plan: 振り分け計画の適用前に利用者の確認状態を検証する]
#   処理: [require_confirmationへ適用計画と確認状態を渡す]
#   引数: [plan: build_sort_planの結果, confirmed: 利用者が適用を確認済みならTrue]
#   戻り値: [None]
#   エラー: [PermissionError: 移動や一括操作を含み、確認が無い場合]
#   副作用: [なし]
# }
def confirm_sort_plan(plan: SortPlan, confirmed: bool) -> None:
    require_confirmation(plan.apply_plan, confirmed)
    return None
