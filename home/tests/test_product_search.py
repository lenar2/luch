"""Guest route and provider contracts. The local upstream serves test data only."""
import http.client
import json
import os
import pathlib
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))
import product_search
import server


class SearchTests(unittest.TestCase):
    def test_guest_receives_sources_in_provider_order_without_account(self):
        class Upstream(BaseHTTPRequestHandler):
            def do_GET(self):
                self.server.query = self.path
                self.server.incoming_cookie = self.headers.get("Cookie")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"results": [
                    {"url": "https://example.org/article", "title": "A &amp; B", "content": "<b>Public</b> article",
                     "engines": ["fixture"]},
                    {"url": "https://example.org/article", "title": "Identical URL"},
                    {"url": "https://127.0.0.1/only-for-owner", "title": "Local host"},
                    {"url": "https://example.com/main", "title": "Another source", "engine": "source B"},
                ]}).encode())

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Upstream) as source, server.BoundedServer(("127.0.0.1", 0), server.Handler) as home:
            for service in (source, home):
                threading.Thread(target=service.serve_forever, daemon=True).start()
                self.addCleanup(service.shutdown)
            endpoint = f"http://127.0.0.1:{source.server_port}/search"
            conn = http.client.HTTPConnection("127.0.0.1", home.server_port, timeout=3)
            try:
                with patch.dict(os.environ, LUCH_SEARCH_SEARXNG_URL=endpoint):
                    conn.request("POST", product_search.ROUTE, json.dumps({"query_text": "mountains & rivers"}),
                                 {"Content-Type": "application/json", "Cookie": "private=not-forwarded"})
                    response = conn.getresponse()
                    result = json.load(response)
                self.assertEqual(response.status, 200)
                self.assertIsNone(response.getheader("Set-Cookie"))
                self.assertEqual(result["ordering"], "BASELINE_RETRIEVAL_ORDER")
                self.assertEqual(result["scope"], "public_web")
                self.assertEqual(result["provider"], "SearXNG")
                self.assertEqual([r["title"] for r in result["results"]], ["A & B", "Another source"])
                self.assertEqual(result["results"][0]["providers"], ["fixture"])
                self.assertEqual(result["results"][0]["snippet"], "Public article")
                self.assertIn("q=mountains+%26+rivers", source.query)
                self.assertIsNone(source.incoming_cookie)
            finally:
                conn.close()

    def test_discovery_stays_unavailable_without_a_web_provider(self):
        with patch.dict(os.environ, LUCH_SEARCH_SEARXNG_URL=""):
            code, body = product_search.search({"query_text": "conference"}, fetch=lambda *_: self.fail("query forwarded"))
        self.assertEqual(code, 503)
        self.assertEqual(body["available_scopes"], ["encyclopedia"])

    def test_explicit_publisher_scope_preserves_query_language_and_order(self):
        def source(endpoint, params):
            self.assertEqual(endpoint, "https://ru.wikipedia.org/w/api.php")
            self.assertEqual(params["gsrsearch"], "горы")
            return {"batchcomplete": True, "query": {"pages": [
                {"index": 2, "title": "Другая статья", "fullurl": "https://ru.wikipedia.org/wiki/B"},
                {"index": 1, "title": "Гора", "fullurl": "https://ru.wikipedia.org/wiki/A"},
            ]}}
        code, body = product_search.search({"query_text": "горы", "locale": "ru", "scope": "encyclopedia"}, fetch=source)
        self.assertEqual(code, 200)
        self.assertEqual(body["coverage"], "ru.wikipedia.org")
        self.assertEqual(body["provider"], "Wikipedia")
        self.assertEqual([r["title"] for r in body["results"]], ["Гора", "Другая статья"])

    def test_empty_results_are_distinct_from_upstream_failure(self):
        with patch.dict(os.environ, LUCH_SEARCH_SEARXNG_URL="https://search.example/search"):
            for response, expected in [({"results": []}, 200), ({"results": [], "unresponsive_engines": [["a", "timeout"]]}, 503),
                                       ({}, 503), ({"results": [{"url": "javascript:bad", "title": "invalid"}]}, 503)]:
                with self.subTest(response=response):
                    code, _ = product_search.search({"query_text":"xyz"}, fetch=lambda *_: response)
                    self.assertEqual(code, expected)
        code, body = product_search.search({"query_text":"xyz","scope":"encyclopedia"},
                                          fetch=lambda *_: {"batchcomplete": True})
        self.assertEqual((code, body["results"]), (200, []))

    def test_query_must_be_discovery_only(self):
        for invalid in [{"query_text":""}, {"query_text":"api","scope":"private"},
                        {"query_text":"api","required_evidence_use_class":"PROVEN"},
                        {"locale":"https://another.example","query_text":"hi"}]:
            self.assertEqual(product_search.search(invalid, fetch=lambda *_: self.fail("forwarded"))[0], 400)


if __name__ == "__main__":
    unittest.main()
