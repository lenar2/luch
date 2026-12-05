"""Saved searches and decisions in the signed-in user's Home database."""
import hashlib
import json
import re
import time
import uuid
from urllib.parse import urlsplit

MAX_BODY = 256 * 1024
ID = re.compile(r"[0-9a-f]{32}")
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,100}")


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS home_cases (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, updated_at INTEGER NOT NULL, UNIQUE(user_id,id)
        );
        CREATE INDEX IF NOT EXISTS home_cases_recent ON home_cases(user_id,updated_at DESC);
        CREATE TABLE IF NOT EXISTS home_case_entries (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL, case_id TEXT NOT NULL,
          request_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
          created_at INTEGER NOT NULL, content TEXT NOT NULL,
          FOREIGN KEY(user_id,case_id) REFERENCES home_cases(user_id,id) ON DELETE CASCADE,
          UNIQUE(user_id,request_id)
        );
        CREATE INDEX IF NOT EXISTS home_case_entries_by_case ON home_case_entries(case_id);
    """)


def list_cases(db, user_id):
    rows = db.execute("""SELECT id,title,updated_at FROM home_cases
                         WHERE user_id=? ORDER BY updated_at DESC,rowid DESC""", (user_id,))
    return {"cases": [dict(row) for row in rows]}


def get_case(db, user_id, case_id):
    item = db.execute("SELECT id,title,updated_at FROM home_cases WHERE id=? AND user_id=?",
                      (case_id, user_id)).fetchone()
    if item is None:
        return 404, {"error": "Case not found."}
    rows = db.execute("""SELECT id,created_at,content FROM home_case_entries
                         WHERE user_id=? AND case_id=? ORDER BY rowid""", (user_id, case_id))
    entries = [dict(json.loads(row["content"]), id=row["id"], created_at=row["created_at"])
               for row in rows]
    return 200, {"case": dict(item, entries=entries)}


def value_text(value, maximum, required=False):
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError("Invalid or oversized text.")
    value = value.strip()
    if required and not value:
        raise ValueError("Missing required text.")
    return value


def validated(data):
    if set(data) not in ({"title", "entry", "request_id"}, {"case_id", "entry", "request_id"}):
        raise ValueError("Choose an existing case or name a new one.")
    request_id = value_text(data["request_id"], 100)
    if not REQUEST_ID.fullmatch(request_id):
        raise ValueError("Invalid request ID.")
    if "title" in data:
        target = {"title": value_text(data["title"], 160, required=True)}
    else:
        case_id = value_text(data["case_id"], 32)
        if not ID.fullmatch(case_id):
            raise ValueError("Invalid case ID.")
        target = {"case_id": case_id}

    entry = data["entry"]
    optional = {"result": 65536, "run_id": 512, "options": 16384, "constraints": 16384,
                "choice": 16384, "revisit": 16384}
    if not isinstance(entry, dict) or set(entry) - {"kind", "question", "sources", *optional}:
        raise ValueError("Invalid entry.")
    kind = entry.get("kind")
    if kind not in ("search", "decision"):
        raise ValueError("Unknown entry type.")
    clean = {"kind": kind, "question": value_text(entry.get("question"), 8192, required=True)}
    sources = entry.get("sources", [])
    if not isinstance(sources, list) or len(sources) > 64:
        raise ValueError("Invalid sources.")
    clean["sources"] = []
    for raw in sources:
        url = value_text(raw, 8192, required=True)
        parts = urlsplit(url)
        if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
                or parts.password is not None or "\\" in url or any(ch.isspace() or ord(ch) < 32 for ch in url)):
            raise ValueError("Invalid source URL.")
        if url not in clean["sources"]:
            clean["sources"].append(url)
    for name, maximum in optional.items():
        if name in entry:
            clean[name] = value_text(entry[name], maximum)
    return request_id, target, clean


def save(db, user_id, data):
    try:
        request_id, target, entry = validated(data)
        content = json.dumps(entry, ensure_ascii=False, sort_keys=True)
        fingerprint = hashlib.sha256((json.dumps(target, sort_keys=True) + content).encode()).hexdigest()
    except (ValueError, UnicodeError):
        return 400, {"error": "Invalid case or entry."}

    # Serialize lookup and creation, including a retry racing the original save.
    db.execute("BEGIN IMMEDIATE")
    previous = db.execute("""SELECT id,case_id,fingerprint FROM home_case_entries
                             WHERE user_id=? AND request_id=?""", (user_id, request_id)).fetchone()
    if previous:
        if fingerprint != previous["fingerprint"]:
            return 409, {"error": "This request ID was used for a different entry."}
        return 200, {"case_id": previous["case_id"], "entry_id": previous["id"]}

    now = int(time.time())
    case_id = target.get("case_id")
    if case_id is None:
        case_id = uuid.uuid4().hex
        db.execute("INSERT INTO home_cases(id,user_id,title,updated_at) VALUES(?,?,?,?)",
                   (case_id, user_id, target["title"], now))
    elif not db.execute("UPDATE home_cases SET updated_at=? WHERE id=? AND user_id=?",
                        (now, case_id, user_id)).rowcount:
        return 404, {"error": "Case not found."}
    entry_id = uuid.uuid4().hex
    db.execute("""INSERT INTO home_case_entries(id,user_id,case_id,request_id,fingerprint,created_at,content)
                  VALUES(?,?,?,?,?,?,?)""", (entry_id, user_id, case_id, request_id, fingerprint, now, content))
    db.commit()
    return 201, {"case_id": case_id, "entry_id": entry_id}
