"""Use real Home session cookies, HTTP and a temporary SQLite database."""
import concurrent.futures
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server


class SavedWorkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        server.DB = Path(self.tmp.name) / "home.db"
        server.initialize()
        self.home = server.BoundedServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.home.serve_forever, daemon=True).start()

    def tearDown(self):
        self.home.shutdown()
        self.home.server_close()
        self.tmp.cleanup()

    def api(self, path, data=None, auth=("", ""), origin=None):
        cookie, csrf = auth
        request = urllib.request.Request("http://127.0.0.1:%d/api/%s" % (self.home.server_port, path),
            data=json.dumps(data).encode() if data is not None else None, headers={
                "Cookie": cookie, "X-LUCH-CSRF": csrf, "Content-Type": "application/json", "Origin": origin or server.PUBLIC_ORIGIN})
        try:
            response = urllib.request.urlopen(request, timeout=5)
        except urllib.error.HTTPError as err:
            response = err
        with response:
            return response.status, json.load(response), response.headers

    def signup(self, username):
        status, body, headers = self.api("register", {"username": username,
            "password": "temporary-test-password-only", "accepted_terms": True})
        self.assertEqual(status, 200, body)
        return headers["Set-Cookie"].split(";")[0], body["csrf"]

    def test_account_scoped_work(self):
        self.assertEqual(self.api("cases")[0], 401)
        owner, other = self.signup("casewriter"), self.signup("secondwriter")
        self.assertEqual(self.api("cases", auth=owner)[1], {"cases": []})
        search = {"request_id": "search-req-01", "title": "Конференция", "entry": {
            "kind": "search", "question": "Где провести встречу?", "sources": ["https://example.org/a"]}}
        self.assertEqual(self.api("cases/save", search, (owner[0], "wrong"))[0], 403)
        self.assertEqual(self.api("cases/save", search, owner, origin="https://elsewhere.invalid")[0], 403)
        if server.PUBLIC_ORIGIN != "https://luchone.com":
            self.assertEqual(self.api("cases/save", search, owner, origin="https://luchone.com")[0], 403)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: self.api("cases/save", search, owner), range(2)))
        self.assertEqual(sorted(r[0] for r in responses), [200, 201])
        self.assertEqual(responses[0][1], responses[1][1])
        case_id, first_id = responses[0][1]["case_id"], responses[0][1]["entry_id"]
        self.assertEqual(self.api("cases/save", dict(search, title="Changed"), owner)[0], 409)
        self.assertEqual(self.api("cases", auth=other)[1], {"cases": []})
        self.assertEqual(self.api("cases/" + case_id, auth=other)[0], 404)
        decision = {"request_id": "decision-req-02", "case_id": case_id, "entry": {
            "kind": "decision", "question": "Где провести встречу?", "options": "Зал A или Б",
            "constraints": "95 человек", "result": "Detailed analysis. " * 300, "choice": "Зал Б",
            "revisit": "Если придёт больше 100 человек", "run_id": "run-42",
            "sources": ["https://example.org/b"]}}
        self.assertEqual(self.api("cases/save", decision, other)[0], 404)
        self.assertEqual(self.api("cases/save", decision, owner)[0], 201)
        invalid = dict(decision, entry=dict(decision["entry"], sources=["javascript:alert(1)"]))
        self.assertEqual(self.api("cases/save", invalid, owner)[0], 400)
        self.assertEqual(self.api("cases", auth=owner)[1]["cases"][0]["title"], "Конференция")
        server.initialize()
        item = self.api("cases/" + case_id, auth=owner)[1]["case"]
        self.assertEqual([entry["kind"] for entry in item["entries"]], ["search", "decision"])
        self.assertEqual(item["entries"][0]["id"], first_id)
        for key, value in decision["entry"].items():
            self.assertEqual(item["entries"][1][key], value.strip() if isinstance(value, str) else value)
        self.assertEqual(self.api("delete-account", {"username": "casewriter"}, owner)[0], 200)
        with server.connect_db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM home_case_entries").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
