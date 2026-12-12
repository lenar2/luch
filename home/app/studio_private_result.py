"""Private Home result projection. No public client or separate writer."""
import json
import re
import time

from native_file_result import NATIVE_FILE_MAX_BYTES, NATIVE_JOB_ID

HEX32 = re.compile(r"[a-f0-9]{32}")
HEX64 = re.compile(r"[a-f0-9]{64}")


def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_private_results (
        run_id TEXT PRIMARY KEY, install_id TEXT NOT NULL
            REFERENCES studio_private_installs(id) ON DELETE CASCADE,
        configuration_revision TEXT NOT NULL, recorded_at INTEGER NOT NULL,
        result TEXT NOT NULL)""")
    # Upgrades keep accepted receipts in their original SQLite insertion order.
    # Wall-clock time remains presentation metadata.
    if "commit_order" not in {row[1] for row in c.execute("PRAGMA table_info(studio_private_results)")}:
        c.execute("ALTER TABLE studio_private_results ADD COLUMN commit_order INTEGER")
    c.execute("UPDATE studio_private_results SET commit_order=rowid WHERE commit_order IS NULL")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS studio_private_results_order
        ON studio_private_results(install_id, commit_order)""")


def record_isolated(c, *, install_handoff, uid, run_id, sdk_result, exact_handoff, release_notes=None):
    """Call only from the isolated runner after its in-process real scoped SDK call.

    No HTTP writer. A passed SDK CLI report from an arbitrary client is not trusted.
    This fixture record never attests an independent account's real consent.
    """
    if not HEX32.fullmatch(run_id) or not isinstance(sdk_result, dict):
        raise ValueError("invalid_reference_result")
    ident = install_handoff["install_id"]
    result = {k: sdk_result.get(k) for k in ("bytes", "sha256")}
    if (sdk_result.get("status") != "EXPECTED_RESULT_MATCH"
            or sdk_result.get("app_id") != install_handoff["sdk_config"]["app_id"]
            or type(result["bytes"]) is not int or not 1 <= result["bytes"] <= 2097152
            or not isinstance(result["sha256"], str) or not HEX64.fullmatch(result["sha256"])):
        raise ValueError("unverified_reference_result")
    if release_notes is not None:
        # Only the trusted isolated reference runner supplies this; retain bounded
        # presentation fields, never the source file, callback or bearer.
        if (type(release_notes) is not dict
                or release_notes.get("document_sha256") != result["sha256"]
                or not isinstance(release_notes.get("summary"), str)
                or not re.fullmatch(r"[0-9]{1,5} releases", release_notes["summary"])):
            raise ValueError("unverified_reference_report")
        version = release_notes.get("app_version")
        latest = release_notes.get("latest_release")
        expected = {"app_version", "document_sha256", "summary"}
        if version == "2.0.0":
            expected.add("latest_release")
            if latest is not None and (not isinstance(latest, str)
                    or not re.fullmatch(r"Release [0-9]{4}\.[0-9]{2}", latest)):
                raise ValueError("invalid_reference_heading")
        elif version != "1.0.0":
            raise ValueError("invalid_reference_version")
        if set(release_notes) != expected:
            raise ValueError("unexpected_reference_report")
        result["release_notes"] = {k: release_notes[k] for k in expected-{"document_sha256"}}
    payload = json.dumps(result, sort_keys=True, separators=(",", ":"))
    revision = install_handoff["configuration_revision"]
    with c:
        c.execute("BEGIN IMMEDIATE")
        status, current = exact_handoff(c, uid, ident)
        if status != 200 or current != install_handoff:
            raise ValueError("install_changed_or_not_owned")
        return _record(c, run_id, ident, revision, payload, "reference_run_conflict")


def _record(c, run_id, ident, revision, payload, conflict):
    old = c.execute("SELECT install_id,configuration_revision,result FROM studio_private_results WHERE run_id=?",
                    (run_id,)).fetchone()
    if old is not None:
        if tuple(old) != (ident, revision, payload):
            raise ValueError(conflict)
        return False
    c.execute("""INSERT INTO studio_private_results
                 (run_id,install_id,configuration_revision,recorded_at,result,commit_order)
                 SELECT ?,?,?,?,?,COALESCE(MAX(commit_order),0)+1
                 FROM studio_private_results WHERE install_id=?""",
              (run_id, ident, revision, int(time.time()), payload, ident))
    return True


def _hex64(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def _native_metadata(data):
    return (type(data["bytes"]) is int and 0 < data["bytes"] <= NATIVE_FILE_MAX_BYTES
            and _hex64(data["sha256"]) and _hex64(data["native_binding"]))


def record_fenced_native(c, *, install_handoff, uid, receipt, exact_handoff):
    """Existing native writer sink after complete_trusted_native_read only.

    The caller must own the verified shared fence and resolve the recipient
    internally. This routine does not acquire or test that fence, open another
    connection, commit, register an HTTP route, or accept an SDK report. The
    stored binding digest is internal; the recipient sees only bounded metadata.
    """
    if not c.in_transaction:
        raise ValueError("native_result_requires_writer_transaction")
    if (type(receipt) is not dict or set(receipt) != {
            "job_id", "install_id", "configuration_revision", "binding_sha256", "bytes", "sha256"}
            or type(receipt["job_id"]) is not str or not NATIVE_JOB_ID.fullmatch(receipt["job_id"])
            or not _hex64(receipt["configuration_revision"])):
        raise ValueError("invalid_native_result")
    ident = install_handoff["install_id"]
    revision = install_handoff["configuration_revision"]
    if (receipt["install_id"], receipt["configuration_revision"]) != (ident, revision):
        raise ValueError("native_result_install_mismatch")
    data = {"bytes": receipt["bytes"], "sha256": receipt["sha256"], "native_binding": receipt["binding_sha256"]}
    if not _native_metadata(data):
        raise ValueError("invalid_native_result")
    status, current = exact_handoff(c, uid, ident)
    if status != 200 or current != install_handoff:
        raise ValueError("install_changed_or_not_owned")
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return _record(c, receipt["job_id"], ident, revision, payload, "native_run_conflict")


def latest(c, uid, ident):
    row = c.execute("""SELECT r.run_id,r.configuration_revision,r.recorded_at,r.result
        FROM studio_private_results r
        JOIN studio_private_installs i ON r.install_id=i.id
        WHERE i.id=? AND i.recipient_id=?
        ORDER BY r.commit_order DESC LIMIT 1""", (ident, uid)).fetchone()
    if row is None:
        return None
    data = json.loads(row["result"])
    mode = "isolated_reference"
    if "native_binding" in data:
        if set(data) != {"bytes", "sha256", "native_binding"} or not _native_metadata(data):
            return None
        mode = "authoritative_native"
        data = {"bytes": data["bytes"], "sha256": data["sha256"]}
    return {**data, "mode":mode, "operation":"files_read",
            "run_id":row["run_id"], "configuration_revision":row["configuration_revision"],
            "recorded_at":row["recorded_at"]}
