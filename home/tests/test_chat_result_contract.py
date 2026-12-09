"""Exercise a pinned Home chat-result handler against an isolated SQLite store."""

import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import threading


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    content = args.source.read_bytes()
    assert sha256(content).hexdigest() == args.sha256

    tree = ast.parse(content)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in {"chat_result", "_chat_row"}]
    assert {node.name for node in functions} == {"chat_result", "_chat_row"}

    with sqlite3.connect(":memory:") as database:
        database.row_factory = sqlite3.Row
        database.execute("""CREATE TABLE home_core_chat (
            user_id, id, subject, state, job_id, provider, thread,
            message, reply, receipt, device, created)""")
        known, revoked, foreign, absent = (char * 32 for char in "1234")
        native_id = "00000000-0000-4000-8000-000000000001"
        message = "Show the library schedule."
        database.executemany("INSERT INTO home_core_chat VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
            ("home-a", known, "core-a", "pending", native_id, "chatgpt", "table", message, None, None, "desk", 1),
            ("home-a", revoked, "core-a", "revoked", None, "chatgpt", "table", "", None, None, "desk", 1),
            ("home-a", foreign, "core-b", "done", None, "chatgpt", "table", "private", "private", None, "desk", 1),
        ])
        database.commit()
        binding = {"subject": "core-a"}
        upstream = {"ok": False, "error": "job_not_found", "jobId": native_id}
        upstream_reads = []

        def find_binding(_, uid, sid):
            return None, binding if (uid, sid) == ("home-a", "session-a") else None

        def read_result(_connect, _uid, _sid, _binding_value, tool, payload):
            upstream_reads.append((tool, payload))
            return upstream

        namespace = {
            "re": re, "lock": threading.RLock(), "_binding": find_binding,
            "_chat_call": read_result, "_digest": lambda text: sha256(text.encode()).hexdigest(),
        }
        exec(compile(ast.Module(body=functions, type_ignores=[]), args.source, "exec"), namespace)
        handle = namespace["chat_result"]

        def read(id_, sid="session-a"):
            return handle(lambda: database, "home-a", sid, {"id": id_})

        assert read(known, "other-session")[0] == 403
        for id_ in (absent, foreign, revoked):
            assert read(id_) == (404, {"error": "Message not found."})
        assert not upstream_reads

        assert read(known) == (503, {"error": "Result not confirmed."})
        assert database.execute("SELECT state FROM home_core_chat WHERE id=?", (known,)).fetchone()["state"] == "pending"
        upstream = {"ok": True, "done": True, "executionProven": False, "jobId": native_id}
        assert read(known)[1]["job"]["state"] == "unknown"
        proof = "a" * 64
        upstream = {
            "ok": True, "done": True, "executionProven": True, "jobId": native_id, "receiptSha256": proof,
            "result": {"provider": "chatgpt", "thread": "table",
                       "messageSha256": sha256(message.encode()).hexdigest(), "reply": "A verified reply."},
        }
        status, confirmed = read(known)
        assert status == 200 and confirmed["job"]["id"] == known and confirmed["job"]["state"] == "done"
        assert confirmed["job"]["receipt"] == proof and confirmed["job"]["reply"] == "A verified reply."
        assert upstream_reads == [("chat_bridge_result", {"jobId": native_id})] * 3
        print(json.dumps({"checks": 7, "source_sha256": args.sha256, "upstream_reads": 3,
                          "scoped_absence_http": 404, "upstream_missing_http": 503}))


if __name__ == "__main__":
    main()
