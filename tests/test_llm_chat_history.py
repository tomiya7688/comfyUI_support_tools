"""Tests for the pure chat history logic (role, content, order, and truncation)."""

import unittest

from src.comfyui_support_tools.shared.llm_chat_history import (
    ChatMessage,
    append_message,
    last_message,
    make_message,
    truncate_history,
)


# {
#   責務: [_contents: 履歴の本文を順序どおりに並べたリストを返す]
#   処理: [
#     1: 各メッセージの本文を取り出す
#   ]
#   引数: [
#     history: 対象の履歴（タプル）
#   ]
#   戻り値: [
#     contents: 本文の文字列リスト
#   ]
# }
def _contents(history: tuple[ChatMessage, ...]) -> list[str]:
    return [message.content for message in history]


# {
#   責務: [MakeMessageTest: make_message関数の役割・本文の検証と保持を確認するテスト群]
#   フィールド: [なし（テストメソッドだけを持ち、状態を保持しない）]
#   処理: [役割と本文の保持、定義済み役割の受理、未定義役割と非文字列本文の拒否を検証する]
# }
class MakeMessageTest(unittest.TestCase):
    # {
    #   責務: [test_keeps_role_and_content: 役割と本文がそのまま保持されることを確認する]
    #   処理: [
    #     1: user役割のメッセージを作る
    #     2: 役割と本文を比較する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_keeps_role_and_content(self) -> None:
        message = make_message("user", "こんにちは")
        self.assertEqual(message.role, "user")
        self.assertEqual(message.content, "こんにちは")

    # {
    #   責務: [test_accepts_all_defined_roles: 定義済みの3役割がすべて受理されることを確認する]
    #   処理: [
    #     1: system・user・assistantで順に生成する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_accepts_all_defined_roles(self) -> None:
        for role in ("system", "user", "assistant"):
            with self.subTest(role=role):
                self.assertEqual(make_message(role, "x").role, role)

    # {
    #   責務: [test_rejects_unknown_role: 未定義の役割がValueErrorになることを確認する]
    #   処理: [
    #     1: 未定義の役割で生成し、ValueErrorを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_unknown_role(self) -> None:
        with self.assertRaises(ValueError):
            make_message("tool", "x")

    # {
    #   責務: [test_rejects_non_string_content: 文字列以外の本文がValueErrorになることを確認する]
    #   処理: [
    #     1: 数値と None の本文で生成し、ValueErrorを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_string_content(self) -> None:
        with self.assertRaises(ValueError):
            make_message("user", 1)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            make_message("user", None)  # type: ignore[arg-type]


# {
#   責務: [AppendMessageTest: append_messageの末尾追加と入力不変性を確認するテスト群]
#   フィールド: [なし（テストメソッドだけを持ち、状態を保持しない）]
#   処理: [順序どおりの追加、元の履歴の不変、不正なmessageの拒否を検証する]
# }
class AppendMessageTest(unittest.TestCase):
    # {
    #   責務: [test_appends_to_end_in_order: 追加したメッセージが末尾に入り、順序が保たれることを確認する]
    #   処理: [
    #     1: 空の履歴に3件を順に追加する
    #     2: 本文の並びを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_appends_to_end_in_order(self) -> None:
        history: tuple[ChatMessage, ...] = ()
        for text in ("a", "b", "c"):
            history = append_message(history, make_message("user", text), 10)
        self.assertEqual(_contents(history), ["a", "b", "c"])

    # {
    #   責務: [test_does_not_mutate_input: 追加時に元の履歴が変わらないことを確認する]
    #   処理: [
    #     1: 1件の履歴に追加する
    #     2: 元の履歴の長さと内容を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_does_not_mutate_input(self) -> None:
        original = (make_message("user", "a"),)
        result = append_message(original, make_message("assistant", "b"), 10)
        self.assertEqual(_contents(original), ["a"])
        self.assertEqual(_contents(result), ["a", "b"])

    # {
    #   責務: [test_rejects_non_message: ChatMessage以外の追加がValueErrorになることを確認する]
    #   処理: [
    #     1: 文字列を追加しようとしてValueErrorを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_message(self) -> None:
        with self.assertRaises(ValueError):
            append_message((), "not a message", 10)  # type: ignore[arg-type]


# {
#   責務: [LastMessageTest: last_messageの末尾取得を確認するテスト群]
#   フィールド: [なし（テストメソッドだけを持ち、状態を保持しない）]
#   処理: [空履歴でNone、非空履歴で末尾を返すことを検証する]
# }
class LastMessageTest(unittest.TestCase):
    # {
    #   責務: [test_returns_none_for_empty: 空の履歴で末尾がNoneになることを確認する]
    #   処理: [
    #     1: 空のタプルで呼ぶ
    #     2: Noneを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_returns_none_for_empty(self) -> None:
        self.assertIsNone(last_message(()))

    # {
    #   責務: [test_returns_latest: 末尾のメッセージが返ることを確認する]
    #   処理: [
    #     1: 2件の履歴で末尾を取得する
    #     2: 2件目の本文を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_returns_latest(self) -> None:
        history = (make_message("user", "first"), make_message("assistant", "second"))
        latest = last_message(history)
        self.assertIsNotNone(latest)
        self.assertEqual(latest.content, "second")
        self.assertEqual(latest.role, "assistant")


# {
#   責務: [TruncateHistoryTest: truncate_historyの件数上限による切り詰めを確認するテスト群]
#   フィールド: [なし（テストメソッドだけを持ち、状態を保持しない）]
#   処理: [新しい順の保持、先頭systemの保持、入力不変性、不正な上限の拒否を検証する]
# }
class TruncateHistoryTest(unittest.TestCase):
    # {
    #   責務: [test_keeps_newest_when_over_limit: 上限超過時に新しいメッセージだけが残ることを確認する]
    #   処理: [
    #     1: 5件の履歴を上限3で切り詰める
    #     2: 新しい3件が順序どおり残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_keeps_newest_when_over_limit(self) -> None:
        history = tuple(make_message("user", str(i)) for i in range(5))
        self.assertEqual(_contents(truncate_history(history, 3)), ["2", "3", "4"])

    # {
    #   責務: [test_no_change_within_limit: 上限以内の履歴は変わらないことを確認する]
    #   処理: [
    #     1: 2件の履歴を上限3で切り詰める
    #     2: 全件が残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_change_within_limit(self) -> None:
        history = (make_message("user", "a"), make_message("assistant", "b"))
        self.assertEqual(_contents(truncate_history(history, 3)), ["a", "b"])

    # {
    #   責務: [test_keeps_leading_system_messages: 先頭のsystemメッセージは上限を超えても残ることを確認する]
    #   処理: [
    #     1: system 1件と会話4件の履歴を上限3で切り詰める
    #     2: systemが先頭に残り、会話は新しい2件だけになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_keeps_leading_system_messages(self) -> None:
        history = (
            make_message("system", "sys"),
            make_message("user", "u1"),
            make_message("assistant", "a1"),
            make_message("user", "u2"),
            make_message("assistant", "a2"),
        )
        result = truncate_history(history, 3)
        self.assertEqual(_contents(result), ["sys", "u2", "a2"])
        self.assertEqual(result[0].role, "system")

    # {
    #   責務: [test_system_only_history_capped: systemだけの履歴が上限で打ち切られることを確認する]
    #   処理: [
    #     1: system 3件を上限2で切り詰める
    #     2: 先頭2件だけが残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_system_only_history_capped(self) -> None:
        history = tuple(make_message("system", str(i)) for i in range(3))
        self.assertEqual(_contents(truncate_history(history, 2)), ["0", "1"])

    # {
    #   責務: [test_does_not_mutate_input: 切り詰めで元の履歴が変わらないことを確認する]
    #   処理: [
    #     1: 3件の履歴を上限1で切り詰める
    #     2: 元の履歴の件数を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_does_not_mutate_input(self) -> None:
        history = tuple(make_message("user", str(i)) for i in range(3))
        truncate_history(history, 1)
        self.assertEqual(len(history), 3)

    # {
    #   責務: [test_rejects_invalid_limit: 上限が不正な値のときValueErrorになることを確認する]
    #   処理: [
    #     1: 0・負数・bool・小数で切り詰めを呼ぶ
    #     2: それぞれValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_limit(self) -> None:
        history = (make_message("user", "a"),)
        for limit in (0, -1, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    truncate_history(history, limit)  # type: ignore[arg-type]


# {
#   責務: [AppendWithLimitTest: append_messageの件数上限適用を確認するテスト群]
#   フィールド: [なし（テストメソッドだけを持ち、状態を保持しない）]
#   処理: [追加時に上限が効くこと、不正な上限を拒否することを検証する]
# }
class AppendWithLimitTest(unittest.TestCase):
    # {
    #   責務: [test_append_applies_limit: 追加時に件数上限が適用されることを確認する]
    #   処理: [
    #     1: 上限2で4件を順に追加する
    #     2: 最後に残る本文が新しい2件であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_append_applies_limit(self) -> None:
        history: tuple[ChatMessage, ...] = ()
        for text in ("a", "b", "c", "d"):
            history = append_message(history, make_message("user", text), 2)
        self.assertEqual(_contents(history), ["c", "d"])

    # {
    #   責務: [test_append_rejects_invalid_limit: 追加時も上限の不正値がValueErrorになることを確認する]
    #   処理: [
    #     1: 上限0で追加し、ValueErrorを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_append_rejects_invalid_limit(self) -> None:
        with self.assertRaises(ValueError):
            append_message((), make_message("user", "a"), 0)


if __name__ == "__main__":
    unittest.main()
