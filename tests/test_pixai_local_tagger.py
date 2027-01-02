"""Tests for the built-in PixAI local tagger (model state, provider choice, result shape)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from comfyui_support_tools.shared.pixai_local_model import (
    METADATA_FILE_NAME,
    MODEL_FILE_NAME,
    STATE_CHECKSUM_MISMATCH,
    STATE_INVALID_METADATA,
    STATE_MISSING_METADATA,
    STATE_MISSING_MODEL,
    STATE_READ_ERROR,
    STATE_READY,
    PixaiLabel,
    PixaiModelMetadata,
    inspect_model_dir,
    parse_metadata,
    select_providers,
    sha256_of_file,
)
from comfyui_support_tools.shared.pixai_local_tagger import (
    PixaiThresholds,
    normalize_probabilities,
    open_local_tagger,
)

# テスト用のラベル表（カテゴリ別に並べ、確率列と同じ順序にする）
_LABELS = (
    PixaiLabel("1girl", "general"),
    PixaiLabel("smile", "general"),
    PixaiLabel("outdoors", "general"),
    PixaiLabel("hatsune_miku", "character"),
    PixaiLabel("vocaloid", "copyright"),
    PixaiLabel("general", "rating"),
    PixaiLabel("explicit", "rating"),
)
_PROBS = (0.9, 0.4, 0.1, 0.95, 0.5, 0.2, 0.7)


# {
#   責務: [_metadata: テスト用の有効なメタデータを作る]
#   処理: [既定値のラベル表と前処理条件を持つPixaiModelMetadataを返す]
#   引数: [sha256: 期待するSHA-256（省略時は照合しない）]
#   戻り値: [PixaiModelMetadata: テスト用メタデータ]
# }
def _metadata(sha256: str = "") -> PixaiModelMetadata:
    return PixaiModelMetadata(
        version="0.9",
        input_size=448,
        layout="NHWC",
        mean=(0.5, 0.5, 0.5),
        std=(0.5, 0.5, 0.5),
        labels=_LABELS,
        sha256=sha256,
    )


# {
#   責務: [_write_model_dir: テスト用のモデル置き場を作り、必要なファイルを書き込む]
#   処理: [
#     1: 指定されたファイルだけを一時ディレクトリへ書き込む
#     2: ディレクトリのパスを返す
#   ]
#   引数: [
#     root: 一時ディレクトリのパス
#     model: model.onnxに書く内容（Noneなら書かない）
#     metadata: metadata.jsonに書く辞書（Noneなら書かない）
#     raw_metadata: metadata.jsonへそのまま書く文字列（指定時はmetadataより優先）
#   ]
#   戻り値: [Path: モデル置き場のディレクトリ]
# }
def _write_model_dir(
    root: Path, model: bytes | None, metadata: dict | None, raw_metadata: str | None = None
) -> Path:
    model_dir = root / "pixai"
    model_dir.mkdir(parents=True, exist_ok=True)
    if model is not None:
        (model_dir / MODEL_FILE_NAME).write_bytes(model)
    if raw_metadata is not None:
        (model_dir / METADATA_FILE_NAME).write_text(raw_metadata, encoding="utf-8")
    elif metadata is not None:
        (model_dir / METADATA_FILE_NAME).write_text(json.dumps(metadata), encoding="utf-8")
    return model_dir


# {
#   責務: [_metadata_dict: テスト用のmetadata.json相当の辞書を作る]
#   処理: [_metadataと同じ内容を辞書へ変換し、sha256を任意で入れる]
#   引数: [sha256: 期待するSHA-256（省略時は空文字）]
#   戻り値: [dict: metadata.json相当の辞書]
# }
def _metadata_dict(sha256: str = "") -> dict:
    return {
        "version": "0.9",
        "input_size": 448,
        "layout": "NHWC",
        "mean": [0.5, 0.5, 0.5],
        "std": [0.5, 0.5, 0.5],
        "labels": [{"name": label.name, "category": label.category} for label in _LABELS],
        "sha256": sha256,
    }


# {
#   責務: [FakeSession: ONNXセッションの代わりに固定の確率列を返す試験用セッション]
#   フィールド: [outputs: run が返す固定出力、calls: run の呼出し履歴]
#   処理: [
#     1: get_inputs で入力名を返す
#     2: run で入力を記録し、固定出力を返す
#   ]
#   引数: []
#   戻り値: []
# }
class FakeSession:
    # {
    #   責務: [__init__: 返す出力と呼出し履歴を初期化する]
    #   処理: [固定出力を保持し、呼出し履歴を空にする]
    #   引数: [outputs: run が返す固定出力]
    #   戻り値: []
    # }
    def __init__(self, outputs):
        self._outputs = outputs
        self.calls = []

    # {
    #   責務: [get_inputs: 入力の名前を返す]
    #   処理: [固定名の入力を1件含むリストを返す]
    #   引数: []
    #   戻り値: [list: 入力名を持つ要素のリスト]
    # }
    def get_inputs(self):
        # {
        #   責務: [_Input: 入力名だけを持つ試験用の入力記述]
        #   フィールド: []
        #   処理: [name属性を固定値で持つ]
        #   引数: []
        #   戻り値: []
        # }
        class _Input:
            name = "input"

        return [_Input()]

    # {
    #   責務: [run: 入力を記録して固定の出力を返す]
    #   処理: [入力の形状を履歴へ残し、固定出力を返す]
    #   引数: [output_names: 出力名（未使用）、feed: 入力の辞書]
    #   戻り値: [list: 固定出力]
    # }
    def run(self, output_names, feed):
        self.calls.append(feed)
        return self._outputs


# {
#   責務: [ModelStateTest: モデル配置の状態判定とメタデータ検証を単体で確認する]
#   フィールド: []
#   処理: [未配置・未検証・不一致・有効な配置をそれぞれ判定する]
#   引数: []
#   戻り値: []
# }
class ModelStateTest(unittest.TestCase):
    """モデル配置の状態判定とメタデータ検証を確認する。"""

    # {
    #   責務: [test_missing_model_is_explicit: モデル未配置が明確な状態として返ることを確認する]
    #   処理: [空のディレクトリで判定し、missing_modelとモデルパスを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_model_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            status = inspect_model_dir(Path(tmp))
            self.assertEqual(status.state, STATE_MISSING_MODEL)
            self.assertFalse(status.is_ready())
            self.assertIn(MODEL_FILE_NAME, status.message)

    # {
    #   責務: [test_missing_metadata_is_explicit: メタデータ未配置が明確な状態として返ることを確認する]
    #   処理: [モデルだけを置いて判定し、missing_metadataを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_metadata_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = _write_model_dir(Path(tmp), b"model", None)
            self.assertEqual(inspect_model_dir(model_dir).state, STATE_MISSING_METADATA)

    # {
    #   責務: [test_invalid_metadata_is_reported: 壊れたメタデータが invalid_metadata になることを確認する]
    #   処理: [JSONとして不正な文字列と、値域外の入力サイズの2通りで判定する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_metadata_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = _write_model_dir(Path(tmp), b"model", None, raw_metadata="{not json")
            self.assertEqual(inspect_model_dir(model_dir).state, STATE_INVALID_METADATA)
        with tempfile.TemporaryDirectory() as tmp:
            bad = _metadata_dict()
            bad["input_size"] = 0
            model_dir = _write_model_dir(Path(tmp), b"model", bad)
            self.assertEqual(inspect_model_dir(model_dir).state, STATE_INVALID_METADATA)

    # {
    #   責務: [test_checksum_mismatch_blocks_ready: SHA-256不一致でreadyにならないことを確認する]
    #   処理: [不一致のsha256を書いたメタデータで判定し、checksum_mismatchを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_checksum_mismatch_blocks_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = _write_model_dir(Path(tmp), b"model", _metadata_dict("0" * 64))
            self.assertEqual(inspect_model_dir(model_dir).state, STATE_CHECKSUM_MISMATCH)

    # {
    #   責務: [test_unreadable_model_is_read_error: モデルを読めない場合にSHA-256不一致と区別してread_errorになることを確認する]
    #   処理: [sha256_of_fileを読込失敗に差し替え、read_errorと不一致と違う案内文を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_unreadable_model_is_read_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = _write_model_dir(Path(tmp), b"model", _metadata_dict("0" * 64))
            with patch(
                "comfyui_support_tools.shared.pixai_local_model.sha256_of_file",
                side_effect=OSError("permission denied"),
            ):
                status = inspect_model_dir(model_dir)
            self.assertEqual(status.state, STATE_READ_ERROR)
            self.assertFalse(status.is_ready())
            self.assertNotIn("SHA-256", status.message)
            self.assertNotIn("配置し直", status.message)

    # {
    #   責務: [test_ready_with_matching_checksum: 配置が揃いSHA-256も一致すればreadyになることを確認する]
    #   処理: [モデルのハッシュを計算してメタデータへ書き、readyとメタデータの読込を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_ready_with_matching_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = _write_model_dir(Path(tmp), b"model-bytes", _metadata_dict())
            digest = sha256_of_file(model_dir / MODEL_FILE_NAME)
            (model_dir / METADATA_FILE_NAME).write_text(
                json.dumps(_metadata_dict(digest)), encoding="utf-8"
            )
            status = inspect_model_dir(model_dir)
            self.assertEqual(status.state, STATE_READY)
            self.assertIsNotNone(status.metadata)
            self.assertEqual(status.metadata.version, "0.9")

    # {
    #   責務: [test_parse_metadata_rejects_bad_values: メタデータの不正値が拒否されることを確認する]
    #   処理: [layout・カテゴリ・sha256・mean長の不正をそれぞれ与えて ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_parse_metadata_rejects_bad_values(self):
        bad_layout = _metadata_dict()
        bad_layout["layout"] = "HWC"
        bad_category = _metadata_dict()
        bad_category["labels"][0]["category"] = "unknown"
        bad_sha = _metadata_dict("ABC")
        bad_mean = _metadata_dict()
        bad_mean["mean"] = [0.5, 0.5]
        for payload in (bad_layout, bad_category, bad_sha, bad_mean):
            with self.subTest(
                payload=payload.get("layout") or payload.get("sha256") or payload["mean"]
            ):
                with self.assertRaises(ValueError):
                    parse_metadata(payload)


# {
#   責務: [ProviderSelectionTest: GPU優先とCPUフォールバックの選択を確認する]
#   フィールド: []
#   処理: [利用可能なプロバイダごとに実行順を判定する]
#   引数: []
#   戻り値: []
# }
class ProviderSelectionTest(unittest.TestCase):
    """GPU優先とCPUフォールバックの選択を確認する。"""

    # {
    #   責務: [test_gpu_preferred_when_available: CUDAが使えGPU希望ならCUDAを先頭にCPUを残すことを確認する]
    #   処理: [CUDAを含む一覧で判定し、順序を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_gpu_preferred_when_available(self):
        providers = select_providers(
            ["CUDAExecutionProvider", "CPUExecutionProvider"], prefer_gpu=True
        )
        self.assertEqual(providers, ("CUDAExecutionProvider", "CPUExecutionProvider"))

    # {
    #   責務: [test_cpu_fallback: GPUが無い・希望されない場合にCPUだけになることを確認する]
    #   処理: [CUDA無し一覧とprefer_gpu=Falseの2通りで判定する]
    #   引数: []
    #   戻り値: []
    # }
    def test_cpu_fallback(self):
        self.assertEqual(
            select_providers(["CPUExecutionProvider"], prefer_gpu=True), ("CPUExecutionProvider",)
        )
        self.assertEqual(
            select_providers(["CUDAExecutionProvider", "CPUExecutionProvider"], prefer_gpu=False),
            ("CPUExecutionProvider",),
        )


# {
#   責務: [NormalizeProbabilitiesTest: 確率列から外部APIと同じ形のタグ結果へ変換する処理を確認する]
#   フィールド: []
#   処理: [閾値適用・rating選択・不正入力を判定する]
#   引数: []
#   戻り値: []
# }
class NormalizeProbabilitiesTest(unittest.TestCase):
    """確率列から外部APIと同じ形のタグ結果へ変換する処理を確認する。"""

    # {
    #   責務: [test_result_matches_external_shape: 結果が NormalizedTagResult の全項目を持つことを確認する]
    #   処理: [既定の閾値で変換し、カテゴリ別の採用・rating最大・captionを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_result_matches_external_shape(self):
        result = normalize_probabilities(_metadata(), _PROBS, PixaiThresholds(), "0.9")
        self.assertEqual(type(result).__name__, "NormalizedTagResult")
        self.assertEqual(result.backend, "pixai_local")
        self.assertEqual(result.model, "0.9")
        self.assertEqual(result.content_tags, ("1girl", "smile"))
        self.assertEqual(result.character_tags, ("hatsune_miku",))
        self.assertEqual(result.copyright_tags, ("vocaloid",))
        self.assertEqual(result.rating, "explicit")
        self.assertEqual(result.caption, "1girl, smile")
        self.assertEqual([s.name for s in result.content_scores], ["1girl", "smile", "outdoors"])

    # {
    #   責務: [test_threshold_boundary_and_order: 閾値の境界値と決定的な並び順を確認する]
    #   処理: [閾値を0.4に下げ、同確率を含む採用タグの順序を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_threshold_boundary_and_order(self):
        # smileの確率0.4は閾値0.4と等しいので採用される（以上の判定）
        at_boundary = normalize_probabilities(
            _metadata(), _PROBS, PixaiThresholds(general=0.4), "0.9"
        )
        self.assertEqual(at_boundary.content_tags, ("1girl", "smile"))
        above = normalize_probabilities(_metadata(), _PROBS, PixaiThresholds(general=0.5), "0.9")
        self.assertEqual(above.content_tags, ("1girl",))
        self.assertEqual(above.caption, "1girl")

    # {
    #   責務: [test_length_mismatch_rejected: 確率数がラベル数と一致しない入力を拒否することを確認する]
    #   処理: [確率列を1件short にして ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_length_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            normalize_probabilities(_metadata(), _PROBS[:-1], PixaiThresholds(), "0.9")

    # {
    #   責務: [test_threshold_range_rejected: 範囲外の閾値を拒否することを確認する]
    #   処理: [1.5 と bool を閾値に与えて ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_threshold_range_rejected(self):
        with self.assertRaises(ValueError):
            PixaiThresholds(general=1.5)
        with self.assertRaises(ValueError):
            PixaiThresholds(character=True)

    # {
    #   責務: [test_rating_threshold_filters_candidates: ratingが閾値以上の候補から最大スコアを選ぶことを確認する]
    #   処理: [閾値0.8では該当なしで空文字、閾値0.6では最大スコアのexplicitを採用し、rating_scoresは全件を保つことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rating_threshold_filters_candidates(self):
        # explicitの確率0.7は閾値0.8未満なので候補に残らない
        none_passed = normalize_probabilities(
            _metadata(), _PROBS, PixaiThresholds(rating=0.8), "0.9"
        )
        self.assertEqual(none_passed.rating, "")
        self.assertEqual([s.name for s in none_passed.rating_scores], ["explicit", "general"])
        # 閾値0.6ならexplicit（0.7）だけが候補になる
        passed = normalize_probabilities(_metadata(), _PROBS, PixaiThresholds(rating=0.6), "0.9")
        self.assertEqual(passed.rating, "explicit")


# {
#   責務: [OpenLocalTaggerTest: open_local_taggerの状態分岐とセッション注入を確認する]
#   フィールド: []
#   処理: [未配置・準備済みの2通りで判定する]
#   引数: []
#   戻り値: []
# }
class OpenLocalTaggerTest(unittest.TestCase):
    """open_local_tagger の状態分岐と、ONNX非依存でのセッション注入を確認する。"""

    # {
    #   責務: [test_missing_model_returns_no_tagger: モデル未配置ではTaggerもセッションも作られないことを確認する]
    #   処理: [空のディレクトリで開き、Noneと状態、セッション生成が呼ばれないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_model_returns_no_tagger(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            status, tagger = open_local_tagger(
                Path(tmp),
                session_factory=lambda path, providers: calls.append(providers),
                provider_lister=lambda: ["CPUExecutionProvider"],
            )
        self.assertEqual(status.state, STATE_MISSING_MODEL)
        self.assertIsNone(tagger)
        self.assertEqual(calls, [])

    # {
    #   責務: [test_ready_model_uses_gpu_order_and_fake_session: 準備済みモデルでGPU優先の順序を渡しTaggerを返すことを確認する]
    #   処理: [CUDA有りの一覧を与え、渡されたプロバイダ順と生成されたTaggerのbackendを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_ready_model_uses_gpu_order_and_fake_session(self):
        seen = {}
        fake = FakeSession([[list(_PROBS)]])

        # {
        #   責務: [factory: 渡されたプロバイダ順を記録し、試験用セッションを返す]
        #   処理: [providersを辞書へ保存して固定のFakeSessionを返す]
        #   引数: [path: モデルパス、providers: プロバイダ順]
        #   戻り値: [FakeSession: 試験用セッション]
        # }
        def factory(path, providers):
            seen["providers"] = tuple(providers)
            return fake

        with tempfile.TemporaryDirectory() as tmp:
            model_dir = _write_model_dir(Path(tmp), b"model", _metadata_dict())
            status, tagger = open_local_tagger(
                model_dir,
                prefer_gpu=True,
                session_factory=factory,
                provider_lister=lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"],
            )
        self.assertEqual(status.state, STATE_READY)
        self.assertEqual(seen["providers"], ("CUDAExecutionProvider", "CPUExecutionProvider"))
        self.assertIsNotNone(tagger)
        self.assertEqual(tagger.backend_id, "pixai_local")


# {
#   責務: [InterrogateTest: 画像1枚の推論経路（前処理・セッション・正規化）を外部APIなしで確認する]
#   フィールド: []
#   処理: [PILで作った画像を固定出力のセッションで推論する]
#   引数: []
#   戻り値: []
# }
class InterrogateTest(unittest.TestCase):
    """画像1枚の推論経路（前処理・セッション・正規化）を、外部APIなしで確認する。"""

    # {
    #   責務: [test_interrogate_without_external_api: 画像からローカルだけでタグ結果を得られることを確認する]
    #   処理: [PILで小さな画像を作り、固定出力のセッションで推論して結果と入力形状を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_interrogate_without_external_api(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillowが未導入のため画像前処理を確認できません")
        from comfyui_support_tools.shared.pixai_local_tagger import PixaiLocalTagger

        with tempfile.TemporaryDirectory() as tmp:
            image_path = Path(tmp) / "sample.png"
            Image.new("RGB", (64, 32), (200, 10, 10)).save(image_path)
            fake = FakeSession([[list(_PROBS)]])
            tagger = PixaiLocalTagger(_metadata(), fake, PixaiThresholds())
            result = tagger.interrogate(image_path)
        self.assertEqual(result.content_tags, ("1girl", "smile"))
        self.assertEqual(result.backend, "pixai_local")
        shape = fake.calls[0]["input"].shape
        self.assertEqual(tuple(shape), (1, 448, 448, 3))

    # {
    #   責務: [test_transparent_image_composited_on_white: 透過画像が黒へ潰れず白背景へ合成されることを確認する]
    #   処理: [RGBAの全透過（黒）画像と、パレット透過画像をそれぞれ前処理し、入力テンソルが白（1.0）になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_transparent_image_composited_on_white(self):
        try:
            import numpy as np
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow・NumPyが未導入のため画像前処理を確認できません")
        from comfyui_support_tools.shared.pixai_local_tagger import preprocess_image

        with tempfile.TemporaryDirectory() as tmp:
            rgba_path = Path(tmp) / "transparent_rgba.png"
            Image.new("RGBA", (32, 32), (0, 0, 0, 0)).save(rgba_path)
            palette_path = Path(tmp) / "transparent_palette.png"
            palette = Image.new("P", (32, 32), 0)
            palette.putpalette([0, 0, 0] * 256)
            palette.save(palette_path, transparency=0)
            for path in (rgba_path, palette_path):
                with self.subTest(image=path.name):
                    tensor = preprocess_image(path, _metadata())
                    # 白（255）は前処理で(1.0-0.5)/0.5=1.0になる。黒へ潰れていれば-1.0になる
                    self.assertTrue(np.allclose(tensor, 1.0, atol=1e-3))

    # {
    #   責務: [test_exif_orientation_applied_before_conversion: EXIF向きがRGB変換の前に補正されることを確認する]
    #   処理: [横長のJPEGにorientation=6を書き、補正後の幅と高さが入れ替わることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_exif_orientation_applied_before_conversion(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillowが未導入のため画像前処理を確認できません")
        from comfyui_support_tools.shared.pixai_local_tagger import _load_rgb

        with tempfile.TemporaryDirectory() as tmp:
            image_path = Path(tmp) / "rotated.jpg"
            exif = Image.Exif()
            # 0x0112 は Orientation。6 は時計回り90度の回転を意味する
            exif[0x0112] = 6
            Image.new("RGB", (64, 32), (10, 200, 10)).save(image_path, exif=exif)
            loaded = _load_rgb(image_path)
        self.assertEqual(loaded.mode, "RGB")
        self.assertEqual(loaded.size, (32, 64))


if __name__ == "__main__":
    unittest.main()
