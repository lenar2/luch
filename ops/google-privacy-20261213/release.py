#!/usr/bin/env python3
"""Publish exactly three Google privacy HTML updates; never reload any service."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
SOURCE_ROOT = HERE.parents[1]
MANIFEST_PATH = HERE / "manifest.json"
ALLOWED = {"privacy/index.html", "en/privacy/index.html", "ru/privacy/index.html"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True), flush=True)


def public_readback(manifest, phase):
    records = []
    for rec in manifest["files"]:
        url = "https://luchone.com/" + rec["path"].removesuffix("index.html")
        req = urllib.request.Request(url, headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as response:
            data = response.read(150_001)
            if response.status != 200 or response.url != url:
                raise RuntimeError("Unexpected public response: " + rec["path"])
        actual = sha(data)
        if actual != rec[phase + "_sha256"]:
            raise RuntimeError("Public readback differs: " + rec["path"] + " " + actual)
        records.append({"url": url, "status": 200, "sha256": actual})
    emit({"public_readback": records, "phase": phase})


def regular(path):
    if path.resolve() != path or not path.is_file() or path.is_symlink():
        raise RuntimeError("Expected a regular file with no symlink path: " + str(path))
    return path.stat()


def replace_bytes(path, data, original_stat):
    fd, name = tempfile.mkstemp(prefix=".luch-google-privacy-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), stat.S_IMODE(original_stat.st_mode))
            os.fchown(stream.fileno(), original_stat.st_uid, original_stat.st_gid)
            os.fsync(stream.fileno())
        os.replace(name, path)
        parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "apply", "rollback"))
    parser.add_argument("--backup-dir", type=Path, help="Required for rollback; optional destination for apply.")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text())
    if {r["path"] for r in manifest["files"]} != ALLOWED or len(manifest["files"]) != 3:
        raise RuntimeError("The manifest must name exactly the three privacy pages.")
    root = Path(manifest["static_root"])
    if root != Path("/srv/luch-public-releases/20261205-aws-static-id72vho1") or root.resolve() != root:
        raise RuntimeError("Static root changed.")
    if sha(Path("/etc/caddy/Caddyfile").read_bytes()) != manifest["routing_sha256"]:
        raise RuntimeError("Routing changed; inspect the current public static route before applying.")
    payloads, originals, stats = {}, {}, {}
    for rec in manifest["files"]:
        source = SOURCE_ROOT / rec["source"]
        if rec["source"] != "website/" + rec["path"]:
            raise RuntimeError("Unexpected source path.")
        regular(source)
        data = source.read_bytes()
        if sha(data) != rec["after_sha256"] or data.count(b'id="google-data"') != 1:
            raise RuntimeError("Candidate content mismatch: " + rec["path"])
        path = root / rec["path"]
        stats[rec["path"]] = regular(path)
        originals[rec["path"]] = path.read_bytes()
        payloads[rec["path"]] = data
    current = {rec["path"]: sha(originals[rec["path"]]) for rec in manifest["files"]}
    all_before = all(current[r["path"]] == r["before_sha256"] for r in manifest["files"])
    all_after = all(current[r["path"]] == r["after_sha256"] for r in manifest["files"])
    if args.action == "check":
        if not (all_before or all_after):
            raise RuntimeError("Live files differ from the complete preimage or candidate.")
        public_readback(manifest, "after" if all_after else "before")
        emit({"state": "ALREADY_APPLIED" if all_after else "READY", "mutated": False, "restart": False})
        return
    if os.geteuid() != 0:
        raise RuntimeError("The target HTML files are root-owned; run this publication command as root.")
    lock_fd = os.open(manifest["lock"], os.O_RDWR | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Re-read after taking the existing public-static lock.
        for rec in manifest["files"]:
            if sha((root / rec["path"]).read_bytes()) != current[rec["path"]]:
                raise RuntimeError("Live file changed while acquiring the publication lock.")
        if args.action == "rollback":
            if args.backup_dir is None:
                raise RuntimeError("Pass the backup directory printed by apply.")
            for rec in manifest["files"]:
                path = root / rec["path"]
                if current[rec["path"]] not in (rec["before_sha256"], rec["after_sha256"]):
                    raise RuntimeError("Rollback would overwrite another publication: " + rec["path"])
                saved = (args.backup_dir / rec["path"]).read_bytes()
                if sha(saved) != rec["before_sha256"]:
                    raise RuntimeError("Backup preimage mismatch: " + rec["path"])
                payloads[rec["path"]] = saved
            for rec in manifest["files"]:
                if current[rec["path"]] == rec["after_sha256"]:
                    replace_bytes(root / rec["path"], payloads[rec["path"]], stats[rec["path"]])
            public_readback(manifest, "before")
            emit({"state": "ROLLED_BACK", "restart": False})
            return
        if all_after:
            public_readback(manifest, "after")
            emit({"state": "ALREADY_APPLIED", "mutated": False, "restart": False})
            return
        if not all_before:
            raise RuntimeError("Live preimage mismatch; no file was changed.")
        public_readback(manifest, "before")
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = args.backup_dir or Path("/var/backups/luch-google-privacy") / stamp
        backup.mkdir(parents=True, mode=0o700, exist_ok=False)
        for rec in manifest["files"]:
            dest = backup / rec["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(originals[rec["path"]])
        shutil.copyfile(MANIFEST_PATH, backup / "manifest.json")
        emit({"backup_dir": str(backup), "planned_files": sorted(ALLOWED)})
        changed = []
        try:
            for rec in manifest["files"]:
                path = root / rec["path"]
                if sha(path.read_bytes()) != rec["before_sha256"]:
                    raise RuntimeError("Preimage changed immediately before publication.")
                replace_bytes(path, payloads[rec["path"]], stats[rec["path"]])
                changed.append(rec)
            public_readback(manifest, "after")
        except Exception:
            restored, skipped = [], []
            for rec in reversed(changed):
                path = root / rec["path"]
                if sha(path.read_bytes()) == rec["after_sha256"]:
                    replace_bytes(path, originals[rec["path"]], stats[rec["path"]])
                    restored.append(rec["path"])
                else:
                    skipped.append(rec["path"])
            emit({"state": "PUBLICATION_FAILED", "restored_files": restored,
                  "concurrent_changes_preserved": skipped, "backup_dir": str(backup)})
            raise
        receipt = {"state": "APPLIED_AND_HTTP_VERIFIED", "backup_dir": str(backup),
                   "before_files": current,
                   "after_files": {r["path"]: r["after_sha256"] for r in manifest["files"]},
                   "restart": False, "completed_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
        (backup / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        emit(receipt)
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    main()
