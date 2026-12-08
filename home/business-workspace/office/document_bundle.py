"""Organize explicitly supplied business documents into a new local ZIP package."""
from __future__ import annotations

from io import BytesIO
import json
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from document_media import _artifact
from office_evidence import _object, _array, _text
from supplied_binary_review import _bytes, _metadata


_EXT = {"docx": "docx", "xlsx": "xlsx", "pptx": "pptx", "pdf": "pdf", "txt": "txt",
        "png": "png", "jpeg": "jpg", "webp": "webp", "wav": "wav"}
_RESERVED = {"CON", "PRN", "AUX", "NUL", *("COM" + str(n) for n in range(1, 10)), *("LPT" + str(n) for n in range(1, 10))}


def _segment(value):
    value = _text(value, "archive folder or filename stem")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", value) or value.upper() in _RESERVED:
        raise ValueError("Use simple portable folder names and file stems, not external paths")
    return value


def business_document_bundle_export(request):
    """F216 — actual local file/folder package and exact byte manifest; never cloud sharing."""
    data = _object(request, ("workspace_ref", "bundle_title", "entries"))
    workspace = _text(data["workspace_ref"], "workspace_ref")
    title = _text(data["bundle_title"], "bundle title")
    entries = _array(data["entries"])
    if not 1 <= len(entries) <= 200:
        raise ValueError("Supply 1–200 local document entries")
    files, manifest_entries, seen = [], [], set()
    total = 0
    for raw in entries:
        row = _object(raw, ("folder_parts", "file_stem", "file", "source_ref"))
        folder = [_segment(part) for part in _array(row["folder_parts"])]
        if len(folder) > 5:
            raise ValueError("Use at most five ordinary folder levels inside this package")
        stem = _segment(row["file_stem"])
        kind, payload = _bytes(row["file"])
        metadata = _metadata(kind, payload)
        name = "/".join(folder + [stem + "." + _EXT[kind]])
        if name.casefold() in seen:
            raise ValueError("Duplicate destination name in supplied package")
        seen.add(name.casefold())
        total += len(payload)
        if total > 64 * 1024 * 1024:
            raise ValueError("Supplied files exceed the local archive size budget")
        # Preserve the exact supplied bytes. No extraction, transformation or external retrieval.
        files.append((name, payload))
        manifest_entries.append({"path_in_bundle": name, "source_ref": _text(row["source_ref"], "source_ref"), **metadata})
    manifest = {"schema": "luch.local-document-bundle.v1", "workspace_ref": workspace, "title": title,
                "entries": sorted(manifest_entries, key=lambda row: row["path_in_bundle"]), "total_supplied_bytes": total,
                "note": "Only explicitly supplied bytes, organized into archive folders. Container recognition is not a malware scan or provider verification."}
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        def add(name, payload):
            item = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.compress_type = ZIP_DEFLATED
            item.external_attr = 0o600 << 16
            archive.writestr(item, payload)
        for name, payload in sorted(files, key=lambda item: item[0]):
            add(name, payload)
        add("manifest.json", (json.dumps(manifest, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"))
    return _artifact(manifest, stream.getvalue(), "zip")
