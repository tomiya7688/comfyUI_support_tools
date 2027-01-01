from __future__ import annotations

from dataclasses import dataclass

# チャットメッセージの役割。順序や表示には依存せず、値の検証にだけ使う
CHAT_ROLES: tuple[str, ...] = ("system", "user", "assistant")


# {
#   責務: [ChatMessage: チャット履歴の1件（役割と本文）を表す不変の値]
#   フィールド: [
#     role: 役割（system / user / assistant のいずれか）
#     content: 本文（文字列）
#   ]
#   処理: [
#     1: 生成時に役割と本文の型・値を検証する
#   ]
# }
@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str

    # {
    #   責務: [__post_init__: 役割と本文が有効なことを生成時に保証する]
    #   処理: [
    #     1: 役割がCHAT_ROLESに含まれるか確認する
    #     2: 本文が文字列か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 役割が不正、または本文が文字列でない場合]
    # }
    def __post_init__(self) -> None:
        # 役割は定義済みの3種類だけを許可する
        if self.role not in CHAT_ROLES:
            raise ValueError(f"roleは {', '.join(CHAT_ROLES)} のいずれかで指定してください")
        # 本文は文字列のみを許可する
        if not isinstance(self.content, str):
            raise ValueError("contentは文字列で指定してください")


# {
#   責務: [make_message: 役割と本文から検証済みのチャットメッセージを作る]
#   処理: [
#     1: ChatMessageを生成し、役割と本文を検証する
#   ]
#   引数: [
#     role: 役割（system / user / assistant）
#     content: 本文（文字列）
#   ]
#   戻り値: [
#     message: 検証済みのChatMessage
#   ]
#   エラー: [ValueError: 役割が不正、または本文が文字列でない場合]
# }
def make_message(role: str, content: str) -> ChatMessage:
    return ChatMessage(role=role, content=content)


# {
#   責務: [append_message: 履歴の末尾へメッセージを追加し、件数上限を超えた分を古い順に切り詰める]
#   処理: [
#     1: 上限が1以上の整数か検証する
#     2: 履歴の末尾にmessageを加えた新しいタプルを作る
#     3: truncate_historyで件数上限を適用する
#   ]
#   引数: [
#     history: 既存の履歴（タプル。変更しない）
#     message: 追加するChatMessage
#     max_messages: 保持する件数の上限（1以上の整数）
#   ]
#   戻り値: [
#     history: 追加と切り詰めを適用した新しい履歴タプル
#   ]
#   エラー: [ValueError: max_messagesが1未満または整数でない場合、messageがChatMessageでない場合]
# }
def append_message(
    history: tuple[ChatMessage, ...],
    message: ChatMessage,
    max_messages: int,
) -> tuple[ChatMessage, ...]:
    # 上限の検証は切り詰めと同じ条件で行う
    _check_max_messages(max_messages)
    if not isinstance(message, ChatMessage):
        raise ValueError("messageはChatMessageで指定してください")
    # 元の履歴は変更せず、末尾へ加えた新しいタプルを作る
    return truncate_history(tuple(history) + (message,), max_messages)


# {
#   責務: [truncate_history: 履歴の件数を上限以内に収める]
#   処理: [
#     1: 上限が1以上の整数か検証する
#     2: 先頭から連続するsystemメッセージは残す
#     3: それ以外は新しいものから上限まで残し、古いものを落とす
#     4: 残した順序のまま新しいタプルを返す
#   ]
#   引数: [
#     history: 切り詰め対象の履歴（タプル。変更しない）
#     max_messages: 保持する件数の上限（1以上の整数）
#   ]
#   戻り値: [
#     history: 上限以内に収めた新しい履歴タプル
#   ]
#   エラー: [ValueError: max_messagesが1未満または整数でない場合]
# }
def truncate_history(
    history: tuple[ChatMessage, ...],
    max_messages: int,
) -> tuple[ChatMessage, ...]:
    _check_max_messages(max_messages)
    messages = tuple(history)
    # 履歴の先頭にある連続したsystemメッセージ（基本のsystem prompt）は上限を超えても残す
    head_count = 0
    while head_count < len(messages) and messages[head_count].role == "system":
        head_count += 1
    # 上限をすでに先頭の分が使い切る場合は、先頭分だけを上限まで残す
    if head_count >= max_messages:
        return messages[:max_messages]
    # 残りは新しいものから上限分だけ取り、古いものを落とす
    tail_limit = max_messages - head_count
    tail = messages[head_count:]
    if len(tail) > tail_limit:
        tail = tail[len(tail) - tail_limit :]
    return messages[:head_count] + tail


# {
#   責務: [last_message: 履歴の末尾のメッセージを返す]
#   処理: [
#     1: 履歴が空ならNoneを返す
#     2: 末尾の要素を返す
#   ]
#   引数: [
#     history: 対象の履歴（タプル）
#   ]
#   戻り値: [
#     message: 末尾のChatMessage、履歴が空の場合はNone
#   ]
# }
def last_message(history: tuple[ChatMessage, ...]) -> ChatMessage | None:
    # 空の履歴は末尾が存在しないためNoneを返す
    if not history:
        return None
    return history[-1]


# {
#   責務: [_check_max_messages: 件数上限が1以上の整数であることを確認する]
#   処理: [
#     1: 整数でない場合（bool含む）はエラーにする
#     2: 1未満の場合はエラーにする
#   ]
#   引数: [
#     max_messages: 確認する件数上限
#   ]
#   戻り値: []
#   エラー: [ValueError: max_messagesが1未満または整数でない場合]
# }
def _check_max_messages(max_messages: int) -> None:
    # bool は int の部分型なので、真偽値も不正として扱う
    if isinstance(max_messages, bool) or not isinstance(max_messages, int):
        raise ValueError("max_messagesは整数で指定してください")
    if max_messages < 1:
        raise ValueError("max_messagesは1以上で指定してください")
