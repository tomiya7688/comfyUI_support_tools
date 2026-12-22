from __future__ import annotations

import dataclasses
import unittest
from pathlib import PurePosixPath

from comfyui_support_tools.shared.pixiv_dataset.dedupe import (
    DuplicateGroup,
    group_exact_duplicates,
)
from comfyui_support_tools.shared.pixiv_dataset.layout import plan_work_layout
from comfyui_support_tools.shared.pixiv_dataset.models import (
    PERMISSION_UNKNOWN,
    WORK_TYPE_ILLUSTRATION,
    PixivWorkMetadata,
    SourceProvenance,
)

HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64


# {
#   責務: [_make_metadata: テスト用の有効な作品metadataを既定値から作る]
#   処理: [
#     1: 必須項目を揃えた既定値を用意する
#     2: 引数で渡された項目で既定値を上書きする
#     3: PixivWorkMetadataを生成して返す
#   ]
#   引数: [overrides: 上書きする項目名と値]
#   戻り値: [PixivWorkMetadata: テスト用の作品metadata]
# }
def _make_metadata(**overrides: object) -> PixivWorkMetadata:
    values: dict[str, object] = {
        "work_id": "12345",
        "title": "テスト作品",
        "user_id": "678",
        "user_name": "テスト投稿者",
        "work_type": WORK_TYPE_ILLUSTRATION,
        "page_count": 2,
        "tags": ("original", "landscape"),
    }
    values.update(overrides)
    return PixivWorkMetadata(**values)  # type: ignore[arg-type]


# {
#   責務: [PixivWorkMetadataTests: 作品metadataの検証と辞書化を確認する]
#   フィールド: [なし: 各testが個別にmetadataを作る]
# }
class PixivWorkMetadataTests(unittest.TestCase):
    # {
    #   責務: [test_valid_metadata_is_accepted: 正しい作品metadataを生成できることを確認する]
    #   処理: [
    #     1: 必須項目を揃えたmetadataを生成する
    #     2: 辞書化したときtagsが一覧になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_metadata_is_accepted(self) -> None:
        meta = _make_metadata()
        data = meta.to_dict()
        self.assertEqual(data["tags"], ["original", "landscape"])
        self.assertEqual(data["work_id"], "12345")

    # {
    #   責務: [test_non_numeric_work_id_is_rejected: 数字以外の作品IDを拒否することを確認する]
    #   処理: [
    #     1: 英字・記号・空文字を含むwork_idで生成を試みる
    #     2: いずれもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_numeric_work_id_is_rejected(self) -> None:
        for bad in ("abc", "../1", "", "12 3"):
            with self.subTest(work_id=bad), self.assertRaises(ValueError):
                _make_metadata(work_id=bad)

    # {
    #   責務: [test_invalid_work_type_and_page_count_are_rejected: 未知の種別と不正なページ数を拒否することを確認する]
    #   処理: [
    #     1: 未知のwork_typeで生成を試みてValueErrorになることを確認する
    #     2: page_countが0・上限超え・boolの場合にValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_work_type_and_page_count_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _make_metadata(work_type="novel")
        for bad in (0, 1001, True):
            with self.subTest(page_count=bad), self.assertRaises(ValueError):
                _make_metadata(page_count=bad)


# {
#   責務: [SourceProvenanceTests: 出典情報の既定権限と検証を確認する]
#   フィールド: [なし: 各testが個別にprovenanceを作る]
# }
class SourceProvenanceTests(unittest.TestCase):
    # {
    #   責務: [test_permissions_default_to_unknown: 許諾状態が推測されず unknown で保持されることを確認する]
    #   処理: [
    #     1: 許諾状態を指定せずにprovenanceを生成する
    #     2: 学習・再配布の両方が unknown であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_permissions_default_to_unknown(self) -> None:
        prov = SourceProvenance(work_id="12345", creator_id="678")
        self.assertEqual(prov.training_permission, PERMISSION_UNKNOWN)
        self.assertEqual(prov.redistribution_permission, PERMISSION_UNKNOWN)
        self.assertEqual(prov.source, "pixiv")

    # {
    #   責務: [test_unknown_permission_value_is_rejected: 未知の許諾状態を拒否することを確認する]
    #   処理: [
    #     1: 学習許諾に既知でない値を指定して生成を試みる
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_permission_value_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SourceProvenance(work_id="12345", creator_id="678", training_permission="yes")


# {
#   責務: [PlanWorkLayoutTests: 作品の保存先とページ順のファイル名を確認する]
#   フィールド: [なし: 各testが個別に計画を作る]
# }
class PlanWorkLayoutTests(unittest.TestCase):
    # {
    #   責務: [test_layout_uses_work_id_and_page_order: 保存先が作品IDとページ順だけで決まることを確認する]
    #   処理: [
    #     1: 2ページの作品の保存計画を作る
    #     2: 作品フォルダ・metadata・provenanceの保存先を確認する
    #     3: ファイル名がページ番号順の <work_id>_p<NNNN>.<ext> になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_layout_uses_work_id_and_page_order(self) -> None:
        layout = plan_work_layout(PurePosixPath("/data/ds"), _make_metadata(), ["JPG", "png"])
        self.assertEqual(layout.work_dir, PurePosixPath("/data/ds/works/12345"))
        self.assertEqual(layout.work_json, PurePosixPath("/data/ds/works/12345/work.json"))
        self.assertEqual(
            layout.provenance_json, PurePosixPath("/data/ds/works/12345/provenance.json")
        )
        self.assertEqual(
            layout.page_files,
            (
                PurePosixPath("/data/ds/works/12345/images/12345_p0001.jpg"),
                PurePosixPath("/data/ds/works/12345/images/12345_p0002.png"),
            ),
        )

    # {
    #   責務: [test_title_never_enters_path: タイトルや投稿者名がパスに入らないことを確認する]
    #   処理: [
    #     1: 区切り文字を含むタイトルと投稿者名で作品を生成する
    #     2: 計画したパスのどこにも危険な文字列が現れないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_title_never_enters_path(self) -> None:
        meta = _make_metadata(title="../../evil", user_name="a/b")
        layout = plan_work_layout("/data/ds", meta, ["jpg", "jpg"])
        for path in (layout.work_dir, layout.images_dir, *layout.page_files):
            self.assertNotIn("evil", str(path))
            self.assertNotIn("a/b", str(path))

    # {
    #   責務: [test_extension_mismatch_and_unknown_extension_are_rejected: 拡張子の数と種類の不正を拒否することを確認する]
    #   処理: [
    #     1: ページ数と拡張子の数が違う場合にValueErrorになることを確認する
    #     2: 未許可の拡張子（exe）でValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_extension_mismatch_and_unknown_extension_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            plan_work_layout("/data/ds", _make_metadata(), ["jpg"])
        with self.assertRaises(ValueError):
            plan_work_layout("/data/ds", _make_metadata(), ["jpg", "exe"])


# {
#   責務: [GroupExactDuplicatesTests: sha256による完全一致の重複グループ化を確認する]
#   フィールド: [なし: 各testが個別に入力を作る]
# }
class GroupExactDuplicatesTests(unittest.TestCase):
    # {
    #   責務: [test_groups_only_shared_hashes: 2件以上で共有されるハッシュだけがグループになることを確認する]
    #   処理: [
    #     1: ハッシュAを2件、Bを1件、Cを3件含む入力を作る
    #     2: AとCのグループだけが返り、キーが昇順に並ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_groups_only_shared_hashes(self) -> None:
        entries = [
            ("works/2/images/2_p0001.jpg", HASH_A),
            ("works/1/images/1_p0001.jpg", HASH_A),
            ("works/3/images/3_p0001.jpg", HASH_B),
            ("works/4/images/4_p0001.jpg", HASH_C),
            ("works/5/images/5_p0001.jpg", HASH_C),
            ("works/6/images/6_p0001.jpg", HASH_C),
        ]
        groups = group_exact_duplicates(entries)
        self.assertEqual(
            groups,
            (
                DuplicateGroup(
                    sha256=HASH_A,
                    members=("works/1/images/1_p0001.jpg", "works/2/images/2_p0001.jpg"),
                ),
                DuplicateGroup(
                    sha256=HASH_C,
                    members=(
                        "works/4/images/4_p0001.jpg",
                        "works/5/images/5_p0001.jpg",
                        "works/6/images/6_p0001.jpg",
                    ),
                ),
            ),
        )

    # {
    #   責務: [test_input_order_does_not_change_result: 入力順が結果を変えないことを確認する]
    #   処理: [
    #     1: 同じ内容の入力を逆順にして2回計算する
    #     2: 両方の結果が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_input_order_does_not_change_result(self) -> None:
        entries = [("x", HASH_A), ("y", HASH_A), ("z", HASH_B), ("w", HASH_B)]
        self.assertEqual(
            group_exact_duplicates(entries), group_exact_duplicates(list(reversed(entries)))
        )

    # {
    #   責務: [test_no_duplicates_returns_empty: 重複が無い入力で空の結果になることを確認する]
    #   処理: [
    #     1: 全て異なるハッシュの入力を作る
    #     2: 空タプルが返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_duplicates_returns_empty(self) -> None:
        self.assertEqual(group_exact_duplicates([("a", HASH_A), ("b", HASH_B)]), ())

    # {
    #   責務: [test_invalid_hash_and_duplicate_key_are_rejected: 不正なハッシュと重複キーを拒否することを確認する]
    #   処理: [
    #     1: 大文字・短すぎるハッシュでValueErrorになることを確認する
    #     2: 同じファイルキーが2回現れた場合にValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_hash_and_duplicate_key_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            group_exact_duplicates([("a", HASH_A.upper())])
        with self.assertRaises(ValueError):
            group_exact_duplicates([("a", "abc")])
        with self.assertRaises(ValueError):
            group_exact_duplicates([("a", HASH_A), ("a", HASH_B)])

    # {
    #   責務: [test_dataclass_is_frozen: 作品metadataが生成後に変更できないことを確認する]
    #   処理: [
    #     1: 作品metadataのtitleへ代入を試みる
    #     2: FrozenInstanceErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_dataclass_is_frozen(self) -> None:
        meta = _make_metadata()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            meta.title = "changed"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
