"""Test the deployed adapter's read contract against a fixture SQLite account store."""
import importlib.util
import pathlib
import sqlite3
import sys
import threading
import types
import unittest
import uuid
from unittest.mock import patch

ADAPTER = pathlib.Path(__file__).resolve().parents[1] / "app" / "recovery_tasks.py"


def make_adapter():
    modules = {name: types.ModuleType(name) for name in (
        "extension_consent", "home_checklist", "home_github_grant", "home_github_issue",
        "home_issue_workflow", "home_telegram_delivery",
    )}
    modules["extension_consent"].initialize = lambda conn: None
    modules["home_github_issue"].initialize = lambda conn: None

    def delivery_schema(conn):
        conn.executescript("""
            ALTER TABLE home_recovery_tasks ADD COLUMN delivery_activity TEXT;
            CREATE TABLE home_telegram_delivery (scope TEXT, id TEXT,
                operation TEXT, state TEXT, telegram_message_id INTEGER);
        """)

    modules["home_telegram_delivery"].initialize = delivery_schema
    with patch.dict(sys.modules, modules):
        spec = importlib.util.spec_from_file_location("deployed_recovery_tasks", ADAPTER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class CoreFixture:
    CLIENT_ID = "fixture-home"
    mcp = types.SimpleNamespace(ENDPOINTS={"public": "fixture-public"})
    lock = threading.RLock()
    sessions = {}

    def _binding(self, conn, uid, sid):
        if sid != f"session-{uid}":
            return None, None
        return uid, {"subject": f"subject-{uid}", "catalog": {"tools": [
            {"name": "task_submit", "available": True}, {"name": "task_status", "available": True},
        ]}}


class WorkspaceHistory(unittest.TestCase):
    def setUp(self):
        self.adapter = make_adapter()
        self.core = CoreFixture()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("CREATE TABLE users (id TEXT PRIMARY KEY); INSERT INTO users VALUES ('a'), ('b');")
        self.adapter.initialize(self.db)
        self.scopes = {uid: self.adapter.account_scope(self.core, self.db, uid, self.core._binding(self.db, uid, f"session-{uid}")[1]) for uid in ("a","b")}

    def add(self, n, *, uid="a", surface="home", intent="Checklist", result="A real result in this fixture", created=1796780010):
        task_id = str(uuid.UUID(int=n))
        self.db.execute("""INSERT INTO home_recovery_tasks
            (scope,id,intent,created,state,result,next_try,surface) VALUES(?,?,?,?,'VERIFIED',?,0,?)""",
            (self.scopes[uid], task_id, intent, created, result, surface))
        self.db.commit()
        return task_id

    def call(self, data, *, uid="a", sid=None, panel=None):
        return self.adapter.history(self.core, self.db, uid, sid or f"session-{uid}", data, panel_subject=panel)

    def test_keyset_pages_have_no_duplicates_during_new_insert(self):
        expected = [self.add(i, surface="extension" if i % 3 == 0 else "home") for i in range(1,32)]
        wrong_account = self.add(100, uid="b")
        status, first = self.call({"view":"workspace-history"})
        self.assertEqual(status,200)
        self.assertEqual(len(first["tasks"]),12)
        self.assertTrue(all("result" not in task for task in first["tasks"]))
        self.add(200,created=1796780120)
        seen = [task["id"] for task in first["tasks"]]
        while first["next_cursor"]:
            status, first = self.call({"view":"workspace-history","cursor": first["next_cursor"]})
            self.assertEqual(status,200)
            seen.extend(task["id"] for task in first["tasks"])
        self.assertEqual(seen, list(reversed(expected)))
        self.assertNotIn(wrong_account,seen)

    def test_search_is_literal_unicode_aware_and_filters_the_real_source(self):
        extension = self.add(1,surface="extension",result="Проверка ПЛАНА 100%")
        web = self.add(2,surface="agent_web",result="Проверка плана 100%")
        self.add(3,surface="extension",result="Проверка плана 100X")
        for source, expected in (("extension", [extension]), ("web",[web]), ("all",[web,extension])):
            status, payload = self.call({"view":"workspace-history","source":source,"q":"пЛаНа 100%"})
            self.assertEqual(status,200)
            self.assertEqual([task["id"] for task in payload["tasks"]],expected)

    def test_open_exact_id_preserves_delivery_receipt_and_scope(self):
        task_id = self.add(1,surface="extension",result="Exact result")
        self.db.execute("UPDATE home_recovery_tasks SET operation='op-1',delivery='self_telegram' WHERE id=?",(task_id,))
        self.db.execute("INSERT INTO home_telegram_delivery VALUES(?,?,?,'delivered',17)",(self.scopes["a"],task_id,"op-1"))
        self.db.commit()
        request = {"view":"workspace-task","id":task_id}
        status, payload = self.call(request)
        self.assertEqual(status,200)
        self.assertEqual(payload["task"]["result"],"Exact result")
        self.assertEqual(payload["task"]["telegram_message_id"],17)
        self.assertEqual(payload["task"]["surface"],"extension")
        self.assertIsNone(self.call(request,uid="b")[1]["task"])
        self.assertEqual(self.call(request,sid="session-b")[0],403)
        self.db.execute("DELETE FROM home_recovery_tasks WHERE id=?",(task_id,))
        self.db.commit()
        self.assertIsNone(self.call(request)[1]["task"])

    def test_legacy_and_panel_contracts_still_resolve_separate_feeds(self):
        for i in range(25):
            self.add(i+1,created=1796780010+i)
        panel_task = self.add(100,surface="agent_web")
        self.add(101,surface="extension")
        status, legacy = self.call({})
        self.assertEqual(status,200)
        self.assertTrue(legacy["workspace_history"])
        self.assertEqual(len(legacy["tasks"]),20)
        self.assertNotIn("surface",legacy["tasks"][0])
        status, panel = self.call({},panel="subject-a")
        self.assertEqual(status,200)
        self.assertNotIn("workspace_history",panel)
        self.assertEqual([task["id"] for task in panel["tasks"]],[panel_task])
        self.assertEqual(self.call({"view":"workspace-history"},panel="subject-a")[0],400)
        self.assertEqual(self.call({},panel="subject-b")[0],403)

    def test_invalid_queries_and_cursors_fail_without_result(self):
        for options in ({"source":"telegram"},{"source":[]},{"q":"a"*121},{"q":"a\0b"},
                        {"cursor":{"created":True,"id":str(uuid.UUID(int=1))}},{"cursor":"bad"},{"other":1}):
            with self.subTest(options=options):
                self.assertEqual(self.call({"view":"workspace-history",**options})[0],400)
        self.assertEqual(self.call({"view":"workspace-task","id":"unscoped"})[0],400)


if __name__ == "__main__":
    unittest.main()
