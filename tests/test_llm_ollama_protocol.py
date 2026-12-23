from __future__ import annotations

import unittest

from comfyui_support_tools.shared.llm.ollama_protocol import (
    DEFAULT_BASE_URL,
    LLMAdapterError,
    LLMErrorKind,
    StreamChunk,
    build_chat_request,
    build_generate_request,
    build_tags_request,
    build_version_request,
    classify_status,
    classify_transport_failure,
    normalize_base_url,
    parse_chat_text,
    parse_generate_text,
    parse_model_names,
    parse_stream_line,
    parse_version,
)


# {
#   責務: [OllamaProtocolTests: Ollama External LLM Adapter の純粋ロジックを通信なしで検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class OllamaProtocolTests(unittest.TestCase):
    # {
    #   責務: [test_normalize_base_url_accepts_plain_base: 正しいベースURLをそのまま正規化することを検証する]
    #   処理: [既定URLと末尾スラッシュ付きURLを正規化し、scheme://netloc になることを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_normalize_base_url_accepts_plain_base(self):
        self.assertEqual(normalize_base_url(DEFAULT_BASE_URL), "http://127.0.0.1:11434")
        self.assertEqual(
            normalize_base_url("https://ollama.local:8443/"), "https://ollama.local:8443"
        )

    # {
    #   責務: [test_normalize_base_url_rejects_unsafe_values: 不正なベースURLを拒否することを検証する]
    #   処理: [空文字、スキーム違い、認証情報、クエリ、パス付きの値で ValueError になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_normalize_base_url_rejects_unsafe_values(self):
        for value in [
            "",
            "   ",
            None,
            "ftp://host",
            "http://",
            "http://u:p@host",
            "http://h?x=1",
            "http://h/api",
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_base_url(value)

    # {
    #   責務: [test_tags_and_version_requests: 一覧とバージョンの要求がGETで正しいURLになることを検証する]
    #   処理: [build_tags_request と build_version_request の method、url、body を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_tags_and_version_requests(self):
        tags = build_tags_request("http://h:1/")
        self.assertEqual((tags.method, tags.url, tags.body), ("GET", "http://h:1/api/tags", None))
        version = build_version_request("http://h:1")
        self.assertEqual((version.method, version.url), ("GET", "http://h:1/api/version"))

    # {
    #   責務: [test_generate_request_body: 生成要求の本文が従来の既定値（stream=False）を保つことを検証する]
    #   処理: [build_generate_request の本文を組み立て、model、prompt、stream、options を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_generate_request_body(self):
        request = build_generate_request(
            DEFAULT_BASE_URL, " m1 ", " hello ", options={"temperature": 0.2}
        )
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.url, "http://127.0.0.1:11434/api/generate")
        self.assertEqual(
            request.body,
            {"model": "m1", "prompt": "hello", "stream": False, "options": {"temperature": 0.2}},
        )

    # {
    #   責務: [test_generate_request_rejects_empty_input: 空のモデル名・入力文を拒否することを検証する]
    #   処理: [モデル名と入力文をそれぞれ空にして ValueError になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_generate_request_rejects_empty_input(self):
        with self.assertRaises(ValueError):
            build_generate_request(DEFAULT_BASE_URL, " ", "x")
        with self.assertRaises(ValueError):
            build_generate_request(DEFAULT_BASE_URL, "m", "")

    # {
    #   責務: [test_chat_request_body: 会話要求の本文とメッセージ検証を確認する]
    #   処理: [正しいメッセージで本文を作り、role が空のメッセージで ValueError になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_chat_request_body(self):
        request = build_chat_request(
            DEFAULT_BASE_URL, "m", [{"role": "user", "content": "hi"}], stream=True
        )
        self.assertEqual(request.url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(
            request.body,
            {"model": "m", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        )
        with self.assertRaises(ValueError):
            build_chat_request(DEFAULT_BASE_URL, "m", [{"role": "", "content": "x"}])

    # {
    #   責務: [test_parse_model_names_skips_blank: モデル一覧の解析で空名を除外し順序を保つことを検証する]
    #   処理: [空名と欠けた名前を含む応答から名前だけを取り出し、結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_model_names_skips_blank(self):
        data = {"models": [{"name": "b:1"}, {"name": " "}, {}, {"name": "a:2"}]}
        self.assertEqual(parse_model_names(data), ["b:1", "a:2"])
        self.assertEqual(parse_model_names({"models": []}), [])

    # {
    #   責務: [test_parse_model_names_rejects_bad_shape: 一覧の形が不正な場合に INVALID_RESPONSE になることを検証する]
    #   処理: [models がない応答と dict でない応答で LLMAdapterError の分類を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_model_names_rejects_bad_shape(self):
        for data in [{}, {"models": "x"}, []]:
            with self.subTest(data=data), self.assertRaises(LLMAdapterError) as ctx:
                parse_model_names(data)
            self.assertEqual(ctx.exception.kind, LLMErrorKind.INVALID_RESPONSE)

    # {
    #   責務: [test_parse_version_and_texts: 版数・生成文・会話文の取り出しを検証する]
    #   処理: [各解析関数に正しい応答を渡し、前後の空白を除いた値になることを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_version_and_texts(self):
        self.assertEqual(parse_version({"version": " 0.5.1 "}), "0.5.1")
        self.assertEqual(parse_generate_text({"response": " a, b "}), "a, b")
        self.assertEqual(
            parse_chat_text({"message": {"role": "assistant", "content": " ok "}}), "ok"
        )

    # {
    #   責務: [test_parse_texts_reject_empty: 空の応答文や欠けた項目を INVALID_RESPONSE として扱うことを検証する]
    #   処理: [版数・生成文・会話文のそれぞれに空や欠損を与え、分類を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_texts_reject_empty(self):
        cases = [
            (parse_version, {"version": ""}),
            (parse_generate_text, {"response": "  "}),
            (parse_chat_text, {"message": {"content": ""}}),
            (parse_chat_text, {}),
        ]
        for parser, data in cases:
            with (
                self.subTest(parser=parser.__name__, data=data),
                self.assertRaises(LLMAdapterError) as ctx,
            ):
                parser(data)
            self.assertEqual(ctx.exception.kind, LLMErrorKind.INVALID_RESPONSE)

    # {
    #   責務: [test_parse_stream_line: NDJSON の1行から増分と完了フラグを取り出すことを検証する]
    #   処理: [generate と chat の形式、空行、完了行、不正なJSONを解析し、結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_stream_line(self):
        self.assertEqual(
            parse_stream_line('{"response":"ab","done":false}'), StreamChunk("ab", False)
        )
        self.assertEqual(
            parse_stream_line('{"message":{"content":"c"},"done":true}'), StreamChunk("c", True)
        )
        self.assertEqual(parse_stream_line("   "), StreamChunk())
        with self.assertRaises(LLMAdapterError) as ctx:
            parse_stream_line("{not json")
        self.assertEqual(ctx.exception.kind, LLMErrorKind.INVALID_RESPONSE)

    # {
    #   責務: [test_parse_stream_line_raises_on_error_record: ストリーム中の error 行を例外として扱うことを検証する]
    #   処理: [error を含む NDJSON 行で SERVER_ERROR の LLMAdapterError が送出され、説明に失敗理由が含まれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_stream_line_raises_on_error_record(self):
        with self.assertRaises(LLMAdapterError) as ctx:
            parse_stream_line('{"error":"model runner has unexpectedly stopped"}')
        self.assertEqual(ctx.exception.kind, LLMErrorKind.SERVER_ERROR)
        self.assertIn("model runner has unexpectedly stopped", ctx.exception.message)

    # {
    #   責務: [test_parse_stream_line_keeps_normal_chunks: 通常のチャンクと完了行が error 対応の後も従来どおり解析されることを検証する]
    #   処理: [response・message.content の増分行と done 行を解析し、従来の StreamChunk と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_stream_line_keeps_normal_chunks(self):
        self.assertEqual(
            parse_stream_line('{"response":"x","done":false}'), StreamChunk("x", False)
        )
        self.assertEqual(
            parse_stream_line('{"message":{"role":"assistant","content":"y"},"done":false}'),
            StreamChunk("y", False),
        )
        self.assertEqual(
            parse_stream_line('{"response":"","done":true,"done_reason":"stop"}'),
            StreamChunk("", True),
        )

    # {
    #   責務: [test_classify_status: HTTPステータスの分類を検証する]
    #   処理: [404、他の4xx、5xx、想定外の値をそれぞれ分類し、結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_classify_status(self):
        self.assertEqual(classify_status(404), LLMErrorKind.MODEL_NOT_FOUND)
        self.assertEqual(classify_status(400), LLMErrorKind.BAD_REQUEST)
        self.assertEqual(classify_status(503), LLMErrorKind.SERVER_ERROR)
        self.assertEqual(classify_status(200), LLMErrorKind.UNKNOWN)

    # {
    #   責務: [test_transport_failure_is_unavailable: 接続不可やタイムアウトが unavailable に分類されることを検証する]
    #   処理: [classify_transport_failure の戻り値を UNAVAILABLE と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_transport_failure_is_unavailable(self):
        self.assertEqual(classify_transport_failure(), LLMErrorKind.UNAVAILABLE)


if __name__ == "__main__":
    unittest.main()
