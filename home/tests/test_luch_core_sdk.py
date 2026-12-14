"""Exercise Core receipt framing over local HTTP with synthetic results."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading
import unittest

SDK = Path(__file__).resolve().parents[1] / "frontend" / "luch_core_sdk.py"
spec = importlib.util.spec_from_file_location("luch_core_sdk", SDK)
sdk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdk)


class ReceiptHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(request)
        content_type, body = self.server.response(request["id"])
        body = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def receipt(identifier, value="saved result"):
    return {"jsonrpc": "2.0", "id": identifier, "result": {"structuredContent": {"value": value}}}


def frame(identifier, value="saved result", separator="\n"):
    return "data: " + json.dumps(receipt(identifier, value), ensure_ascii=False) + separator * 2


class ReceiptFramingTests(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), ReceiptHandler)
        self.addCleanup(server.server_close)
        server.requests = []
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        self.server = server

    def call(self, response):
        self.server.response = response
        client = sdk.LuchCore(f"http://127.0.0.1:{self.server.server_port}/mcp", "synthetic-token", timeout=3)
        return client.call("fixture_saved_result", result_id="original-result")

    def assert_unconfirmed(self, response):
        calls = len(self.server.requests)
        with self.assertRaises(sdk.LuchMcpError) as blocked:
            self.call(response)
        self.assertEqual(blocked.exception.code, "MCP_RESPONSE_ID_MISMATCH")
        self.assertTrue(blocked.exception.outcome_unknown)
        self.assertFalse(blocked.exception.retryable)
        self.assertEqual(len(self.server.requests), calls + 1)
        self.assertEqual(self.server.requests[-1]["params"]["arguments"], {"result_id": "original-result"})

    def test_requires_a_blank_line_to_complete_sse_event(self):
        for ending in ("", "\n", "\r\n", "\r", "\n \n"):
            with self.subTest(ending=ending):
                self.assert_unconfirmed(lambda identifier: (
                    "text/event-stream", "data: " + json.dumps(receipt(identifier)) + ending
                ))

    def test_preserves_unicode_separators_inside_accepted_receipt(self):
        answer = "Сохранено\u2028следующая строка\u0085исходного ответа"
        self.assertEqual(self.call(lambda identifier: ("text/event-stream", frame(identifier, answer))),
                         {"value": answer})

    def test_does_not_accept_boolean_response_id_for_first_call(self):
        for content_type, envelope in (
            ("application/json", lambda: json.dumps(receipt(True))),
            ("text/event-stream", lambda: frame(True)),
        ):
            with self.subTest(content_type=content_type):
                self.assert_unconfirmed(lambda _: (content_type, envelope()))

    def test_ignores_boolean_id_alongside_exact_numeric_event(self):
        self.assertEqual(self.call(lambda identifier: (
            "text/event-stream", frame(True, "foreign receipt") + frame(identifier)
        )), {"value": "saved result"})
        self.assertEqual(len(self.server.requests), 1)

    def test_complete_receipt_survives_unterminated_trailing_event(self):
        self.assertEqual(self.call(lambda identifier: (
            "text/event-stream", frame(identifier) + "data: " + json.dumps(receipt(identifier, "late")) + "\n"
        )), {"value": "saved result"})
        self.assertEqual(len(self.server.requests), 1)

    def test_accepts_real_sse_line_endings_and_multiple_data_lines(self):
        for ending in ("\n", "\r\n", "\r"):
            with self.subTest(ending=ending):
                def response(identifier):
                    data = json.dumps(receipt(identifier), indent=2).split("\n")
                    event = [": ping", "event: message", *("data: " + line for line in data), "", ""]
                    return "text/event-stream", ending.join(event)

                self.assertEqual(self.call(response), {"value": "saved result"})


if __name__ == "__main__":
    unittest.main()
