"""学習テストの実行設定（デバイス・精度・ワーカー数・オフロード順）を検証する純粋ロジック。

学習そのものは実行せず、設定値の既定・拒否条件と完了報告に残す項目だけを扱う。
torch などGPU関連のライブラリはimportしない。
"""

from __future__ import annotations

from dataclasses import dataclass

# 未確認の計測値を完了報告へ表示する文字列
UNCONFIRMED_LABEL = "未確認"

DEVICE_CUDA = "cuda"
DEVICE_CPU = "cpu"
SUPPORTED_DEVICES: frozenset[str] = frozenset({DEVICE_CUDA, DEVICE_CPU})
DEFAULT_DEVICE = DEVICE_CUDA

# GTX 1080 は bf16 非対応のため、fp16 だけを許可する
PRECISION_FP16 = "fp16"
SUPPORTED_PRECISIONS: frozenset[str] = frozenset({PRECISION_FP16})
DEFAULT_PRECISION = PRECISION_FP16

# CPU側ワーカー数の既定値（データ読込など）
DEFAULT_WORKERS = 1

# メモリ不足時に適用するオフロード手法の固定順序。この順以外の並びは拒否する
OFFLOAD_ORDER: tuple[str, ...] = (
    "gradient_checkpointing",
    "gradient_accumulation",
    "optimizer_8bit",
    "cpu_offload",
)


# {
# 責務: [ TrainingTestConfigError: 学習テスト設定の不正を呼び出し元へ伝える例外 ]
# フィールド: [ なし ]
# 補足: [ ValueError を継承する ]
# }
class TrainingTestConfigError(ValueError):
    """学習テスト設定の不正を表す例外。"""


# {
# 責務: [ TrainingTestConfig: 学習テストの実行設定を不変の値として保持し、生成時に検証する ]
# フィールド: [ device: 実行デバイス（cuda / cpu）, device_reason: cpuを指定する理由, precision: 精度（fp16のみ）, workers: CPU側ワーカー数, workers_reason: 1より大きいワーカー数を許可する理由, offload_methods: 適用したオフロード手法（None は未確認）, memory_gib: 計測したメモリ量（GiB、None は未確認） ]
# 処理: [ 1: デバイスを検証する, 2: 精度を検証する, 3: ワーカー数と理由を検証する, 4: オフロード順を検証する, 5: メモリ量を検証する ]
# 補足: [ 不正な設定のインスタンスは作れない。既定値は cuda / fp16 / 1ワーカー / オフロードなし（未確認）]
# }
@dataclass(frozen=True)
class TrainingTestConfig:
    device: str = DEFAULT_DEVICE
    device_reason: str | None = None
    precision: str = DEFAULT_PRECISION
    workers: int = DEFAULT_WORKERS
    workers_reason: str | None = None
    offload_methods: tuple[str, ...] | None = None
    memory_gib: float | None = None

    # {
    # 責務: [ __post_init__: 生成直後に全フィールドを検証する ]
    # 処理: [ 1: デバイスを検証する, 2: 精度を検証する, 3: ワーカー数を検証する, 4: オフロード順を検証する, 5: メモリ量を検証する ]
    # 引数: [ self: 生成中の設定 ]
    # 戻り値: [ なし ]
    # エラー: [ TrainingTestConfigError: いずれかの検証に失敗した場合 ]
    # }
    def __post_init__(self) -> None:
        # 不正な組み合わせを早期に検出するため、生成直後にすべて検証する
        validate_device(self.device, self.device_reason)
        validate_precision(self.precision)
        validate_workers(self.workers, self.workers_reason)
        validate_offload_methods(self.offload_methods)
        validate_memory_gib(self.memory_gib)


# {
# 責務: [ validate_device: 実行デバイスを検証し、cpuなら理由が必須であることを確認する ]
# 処理: [ 1: 対応するデバイス名か確認する, 2: cpuの場合は理由が空でないか確認する ]
# 引数: [ device: 実行デバイス名, reason: cpuを指定する理由（cuda の場合は不要） ]
# 戻り値: [ なし ]
# エラー: [ TrainingTestConfigError: 未対応のデバイス、またはcpuで理由が無い場合 ]
# }
def validate_device(device: str, reason: str | None) -> None:
    if device not in SUPPORTED_DEVICES:
        raise TrainingTestConfigError(
            f"未対応のデバイスです: {device!r}（cuda または cpu を指定してください）"
        )
    if device == DEVICE_CPU and not _is_nonempty_text(reason):
        raise TrainingTestConfigError("cpu を指定する場合は、GPUを使えない理由（reason）が必須です")


# {
# 責務: [ validate_precision: 精度を検証し、bf16などGTX 1080で使えない精度を拒否する ]
# 処理: [ 1: bf16は理由付きで拒否する, 2: 対応する精度か確認する ]
# 引数: [ precision: 精度名 ]
# 戻り値: [ なし ]
# エラー: [ TrainingTestConfigError: 未対応の精度（bf16を含む）の場合 ]
# 補足: [ GTX 1080 は bf16 非対応のため、fp16 のみを許可する ]
# }
def validate_precision(precision: str) -> None:
    if precision == "bf16":
        raise TrainingTestConfigError(
            "bf16 は GTX 1080 で使えないため拒否します（fp16 を指定してください）"
        )
    if precision not in SUPPORTED_PRECISIONS:
        raise TrainingTestConfigError(f"未対応の精度です: {precision!r}（fp16 を指定してください）")


# {
# 責務: [ validate_workers: CPU側ワーカー数を検証し、1より大きい値は理由が無ければ拒否する ]
# 処理: [ 1: 整数で1以上か確認する, 2: 1より大きい場合は並列作業との競合を理由に指定されているか確認する ]
# 引数: [ workers: CPU側ワーカー数, reason: 1より大きい値を許可する理由 ]
# 戻り値: [ なし ]
# エラー: [ TrainingTestConfigError: 0以下、または理由なしで1より大きい場合 ]
# }
def validate_workers(workers: int, reason: str | None) -> None:
    if isinstance(workers, bool) or not isinstance(workers, int):
        raise TrainingTestConfigError(f"ワーカー数は整数で指定してください: {workers!r}")
    if workers <= 0:
        raise TrainingTestConfigError(f"ワーカー数は1以上で指定してください: {workers}")
    if workers > DEFAULT_WORKERS and not _is_nonempty_text(reason):
        raise TrainingTestConfigError(
            "既定の1を超えるワーカー数は、並列作業との競合を理由（workers_reason）に指定した場合だけ許可します"
        )


# {
# 責務: [ validate_offload_methods: オフロード手法の並びが固定順序に従い、重複や未知の名前が無いか検証する ]
# 処理: [ 1: Noneまたはtupleか確認する, 2: 各名前が既知の手法か確認する, 3: OFFLOAD_ORDERでの位置が厳密に増えるか確認する ]
# 引数: [ offload_methods: 適用するオフロード手法の並び（None は未確認） ]
# 戻り値: [ なし ]
# エラー: [ TrainingTestConfigError: 型が不正、未知の手法、重複、または順序違反の場合 ]
# }
def validate_offload_methods(offload_methods: tuple[str, ...] | None) -> None:
    if offload_methods is None:
        return
    if not isinstance(offload_methods, tuple):
        raise TrainingTestConfigError("オフロード手法は tuple で指定してください")
    previous_index = -1
    for method in offload_methods:
        if method not in OFFLOAD_ORDER:
            raise TrainingTestConfigError(f"未知のオフロード手法です: {method!r}")
        index = OFFLOAD_ORDER.index(method)
        if index <= previous_index:
            raise TrainingTestConfigError(
                "オフロード手法は固定順序 "
                f"{' → '.join(OFFLOAD_ORDER)} に従い、重複なしで並べてください: {offload_methods!r}"
            )
        previous_index = index


# {
# 責務: [ validate_memory_gib: 計測したメモリ量が正の数か検証する ]
# 処理: [ 1: Noneなら未確認として通す, 2: 数値で0より大きいか確認する ]
# 引数: [ memory_gib: 計測したメモリ量（GiB）、None は未確認 ]
# 戻り値: [ なし ]
# エラー: [ TrainingTestConfigError: 数値でない、または0以下の場合 ]
# }
def validate_memory_gib(memory_gib: float | None) -> None:
    if memory_gib is None:
        return
    if isinstance(memory_gib, bool) or not isinstance(memory_gib, (int, float)):
        raise TrainingTestConfigError(f"メモリ量は数値で指定してください: {memory_gib!r}")
    if memory_gib <= 0:
        raise TrainingTestConfigError(f"メモリ量は0より大きい値で指定してください: {memory_gib}")


# {
# 責務: [ CompletionReportItems: 完了報告に残す学習テスト設定の項目を表示用文字列として保持する ]
# フィールド: [ device: 実行デバイス（cpuの場合は理由を含む）, precision: 精度, workers: CPU側ワーカー数, offload_methods: 適用したオフロード手法, memory_gib: メモリ量（GiB） ]
# 補足: [ 未確認の項目は「未確認」と表示する ]
# }
@dataclass(frozen=True)
class CompletionReportItems:
    device: str
    precision: str
    workers: str
    offload_methods: str
    memory_gib: str


# {
# 責務: [ build_completion_report_items: 検証済みの学習テスト設定から完了報告の項目を作る ]
# 処理: [ 1: デバイスを表示文字列にする（cpuは理由を併記）, 2: 精度とワーカー数を文字列にする, 3: オフロード手法を並べる（None は未確認、空は なし）, 4: メモリ量を表示する（None は未確認） ]
# 引数: [ config: 検証済みの学習テスト設定 ]
# 戻り値: [ items: 完了報告に残す項目 ]
# }
def build_completion_report_items(config: TrainingTestConfig) -> CompletionReportItems:
    return CompletionReportItems(
        device=_describe_device(config),
        precision=config.precision,
        workers=str(config.workers),
        offload_methods=_describe_offload_methods(config.offload_methods),
        memory_gib=_describe_memory_gib(config.memory_gib),
    )


# {
# 責務: [ _describe_device: デバイスを完了報告用の文字列にする ]
# 処理: [ 1: cudaはそのまま返す, 2: cpuは理由を括弧内に併記する ]
# 引数: [ config: 検証済みの学習テスト設定 ]
# 戻り値: [ text: 表示用のデバイス名 ]
# }
def _describe_device(config: TrainingTestConfig) -> str:
    if config.device == DEVICE_CPU:
        return f"cpu（理由: {config.device_reason}）"
    return config.device


# {
# 責務: [ _describe_offload_methods: オフロード手法を完了報告用の文字列にする ]
# 処理: [ 1: Noneは未確認とする, 2: 空の並びはなしとする, 3: 並びを読点で連結する ]
# 引数: [ offload_methods: 適用したオフロード手法（None は未確認） ]
# 戻り値: [ text: 表示用の文字列 ]
# }
def _describe_offload_methods(offload_methods: tuple[str, ...] | None) -> str:
    if offload_methods is None:
        return UNCONFIRMED_LABEL
    if not offload_methods:
        return "なし"
    return "、".join(offload_methods)


# {
# 責務: [ _describe_memory_gib: メモリ量を完了報告用の文字列にする ]
# 処理: [ 1: Noneは未確認とする, 2: 数値はGiB単位で表示する ]
# 引数: [ memory_gib: 計測したメモリ量（GiB）、None は未確認 ]
# 戻り値: [ text: 表示用の文字列 ]
# }
def _describe_memory_gib(memory_gib: float | None) -> str:
    if memory_gib is None:
        return UNCONFIRMED_LABEL
    return f"{memory_gib:g} GiB"


# {
# 責務: [ _is_nonempty_text: 理由などの文字列が空白以外の内容を持つか判定する ]
# 処理: [ 1: Noneや文字列以外を不可とする, 2: 前後の空白を除いて空でないか確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ is_nonempty: 空白以外の内容があるならTrue ]
# }
def _is_nonempty_text(value: str | None) -> bool:
    return isinstance(value, str) and bool(value.strip())
