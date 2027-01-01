"""hash_cache の純粋関数（ハッシュ計算・キー生成・hit/miss/stale 判定）を検証する。"""

import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[1] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

from hash_cache import (  # noqa: E402
    HIT,
    MISS,
    STALE,
    build_cache_key,
    compute_content_hash,
    judge_cache,
    normalize_cache,
    store_cache_entry,
)


# {
#   責務: [compute_content_hash が sha256 の既知値を返し、同一内容では同一値になることを検証する]
#   フィールド: []
# }
class ContentHashTests(unittest.TestCase):
    # {
    #   責務: [str と bytes の sha256 が既知の値と一致することを確認する]
    #   処理: [空文字列と "abc" のハッシュを既知値と比べ、str と bytes が同じ結果になることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_known_sha256_values(self):
        self.assertEqual(
            compute_content_hash(""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )
        self.assertEqual(
            compute_content_hash("abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )
        self.assertEqual(compute_content_hash("abc"), compute_content_hash(b"abc"))

    # {
    #   責務: [同一内容は同一ハッシュ、内容が1文字でも違えば別ハッシュになることを検証する]
    #   処理: [同じ入力を2回ハッシュし、末尾1文字だけ違う入力と比べる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_same_content_same_hash_and_change_detected(self):
        self.assertEqual(
            compute_content_hash("def f(): pass"), compute_content_hash("def f(): pass")
        )
        self.assertNotEqual(
            compute_content_hash("def f(): pass"), compute_content_hash("def f(): pass ")
        )


# {
#   責務: [build_cache_key が種別と識別子からキーを作り、不正入力を拒否することを検証する]
#   フィールド: []
# }
class CacheKeyTests(unittest.TestCase):
    # {
    #   責務: [正しい種別と識別子から "種別:識別子" のキーが作られることを確認する]
    #   処理: [file 種別のキーを作り、期待する文字列と比べる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_builds_kind_and_identifier_key(self):
        self.assertEqual(
            build_cache_key("file", "tools/context/hash_cache.py"),
            "file:tools/context/hash_cache.py",
        )

    # {
    #   責務: [空の種別・識別子、および種別に区切り文字を含む入力が拒否されることを検証する]
    #   処理: [不正な組み合わせを順に渡し、ValueError が出ることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_invalid_parts(self):
        for kind, identifier in (("", "a"), ("file", ""), ("fi:le", "a")):
            with self.subTest(kind=kind, identifier=identifier):
                with self.assertRaises(ValueError):
                    build_cache_key(kind, identifier)


# {
#   責務: [judge_cache が未登録を miss、同一ハッシュを hit、変更ありを stale と判定することを検証する]
#   フィールド: []
# }
class JudgeCacheTests(unittest.TestCase):
    # {
    #   責務: [3種類の判定結果が期待どおり返ることを確認する]
    #   処理: [未登録キー、一致ハッシュ、不一致ハッシュの各ケースを判定する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_miss_hit_stale(self):
        cache = {"file:a.py": "h1"}
        self.assertEqual(judge_cache(cache, "file:b.py", "h1"), MISS)
        self.assertEqual(judge_cache(cache, "file:a.py", "h1"), HIT)
        self.assertEqual(judge_cache(cache, "file:a.py", "h2"), STALE)

    # {
    #   責務: [判定関数が引数の辞書を変更しないことを確認する]
    #   処理: [判定前後で辞書の内容を比べる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_judge_does_not_mutate_cache(self):
        cache = {"file:a.py": "h1"}
        judge_cache(cache, "file:b.py", "h1")
        self.assertEqual(cache, {"file:a.py": "h1"})


# {
#   責務: [normalize_cache が破損したキャッシュ値から有効な項目だけを残すことを検証する]
#   フィールド: []
# }
class NormalizeCacheTests(unittest.TestCase):
    # {
    #   責務: [辞書以外の入力は空になり、辞書では不正な項目だけが除かれることを確認する]
    #   処理: [None、リスト、混在した辞書を渡して結果を比べる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_drops_corrupt_entries(self):
        self.assertEqual(normalize_cache(None), {})
        self.assertEqual(normalize_cache(["file:a.py", "h1"]), {})
        self.assertEqual(
            normalize_cache({"file:a.py": "h1", "file:b.py": 3, 4: "h2", "file:c.py": None}),
            {"file:a.py": "h1"},
        )


# {
#   責務: [store_cache_entry が新しい辞書へ登録し、元の辞書を変えないことを検証する]
#   フィールド: []
# }
class StoreCacheEntryTests(unittest.TestCase):
    # {
    #   責務: [登録結果に新しい項目が含まれ、元の辞書は変わらないことを確認する]
    #   処理: [既存辞書へ項目を登録し、戻り値と元の辞書を比べる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_returns_new_dict_with_entry(self):
        original = {"file:a.py": "h1"}
        updated = store_cache_entry(original, "file:a.py", "h2")
        self.assertEqual(updated, {"file:a.py": "h2"})
        self.assertEqual(original, {"file:a.py": "h1"})
        self.assertEqual(judge_cache(updated, "file:a.py", "h2"), HIT)


if __name__ == "__main__":
    unittest.main()
