"""Verify a bounded files_read artifact returned for an authenticated native Core job."""

import base64
import binascii
import hashlib
import json
import re
import struct
import zlib
from typing import NamedTuple
from unicodedata import category


NATIVE_FILE_MAX_BYTES = 2 * 1024 * 1024
NATIVE_JOB_ID = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", re.I)
ARTIFACT_VIEW = "artifact-bytes-v1"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}


class NativeFileError(ValueError):
    pass


class NativeFile(NamedTuple):
    name: str
    data: bytes
    sha256: str
    preferred_name: str | None = None


def _require(condition):
    if not condition:
        raise NativeFileError("NATIVE_FILE_UNVERIFIED")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def artifact_status_args(job_id, descriptors):
    """Use the compact view when the released job_status descriptor advertises it."""
    args = {"jobId": job_id}
    for descriptor in descriptors:
        if not isinstance(descriptor, dict) or descriptor.get("name") != "job_status":
            continue
        schema = descriptor.get("inputSchema")
        properties = schema.get("properties") if isinstance(schema, dict) else None
        view = properties.get("view") if isinstance(properties, dict) else None
        if not isinstance(view, dict) or view.get("type", "string") != "string":
            break
        if view.get("const", ARTIFACT_VIEW) != ARTIFACT_VIEW:
            break
        values = view.get("enum")
        if "enum" in view:
            if isinstance(values, list) and ARTIFACT_VIEW in values:
                args["view"] = ARTIFACT_VIEW
        elif "const" in view:
            args["view"] = ARTIFACT_VIEW
        break
    return args


def _checksum_matches(receipt, encoding, data):
    return (isinstance(receipt, dict) and receipt.get("encoding") == encoding
            and type(receipt.get("bytes")) is int and receipt["bytes"] == len(data)
            and receipt.get("sha256") == hashlib.sha256(data).hexdigest())


def previewable_png(data):
    """Check the container and bounds before the browser decodes verified bytes."""
    if not 45 <= len(data) <= NATIVE_FILE_MAX_BYTES or not data.startswith(PNG_SIGNATURE):
        return False
    if data[8:16] != b"\x00\x00\x00\x0dIHDR":
        return False
    width, height, depth, colour, compression, filtering, interlace = struct.unpack_from(">IIBBBBB", data, 16)
    if not (1 <= width <= 4096 and 1 <= height <= 4096 and depth in PNG_DEPTHS.get(colour, ())
            and compression == filtering == 0 and interlace in (0, 1)):
        return False

    cursor, has_pixels = len(PNG_SIGNATURE), False
    chunks = memoryview(data)
    for _ in range(1024):
        if cursor + 12 > len(data):
            return False
        size, kind = struct.unpack_from(">I4s", data, cursor)
        checksum = cursor + 8 + size
        end = checksum + 4
        if end > len(data) or kind in (b"acTL", b"fcTL", b"fdAT"):
            return False
        if zlib.crc32(chunks[cursor + 4:checksum]) != struct.unpack_from(">I", data, checksum)[0]:
            return False
        if kind == b"IEND":
            return has_pixels and size == 0 and end == len(data)
        if kind == b"IHDR" and cursor != len(PNG_SIGNATURE):
            return False
        has_pixels = has_pixels or (kind == b"IDAT" and size > 0)
        cursor = end
    return False


def verify_native_file(reply, job_id, subject, requested_view=None):
    """Return verified file bytes from a job_status reply already obtained as subject."""
    try:
        _require(isinstance(job_id, str) and NATIVE_JOB_ID.fullmatch(job_id)
                 and isinstance(subject, str) and bool(subject))
        _require(isinstance(reply, dict) and reply.get("ok") is True)
        job = reply.get("job")
        _require(isinstance(job, dict) and job.get("id") == job_id and job.get("tool") == "files_read"
                 and job.get("state") == "DONE" and job.get("error") == ""
                 and job.get("resultByteBinding") == "VERIFIED")
        _require(requested_view in (None, ARTIFACT_VIEW))
        projection = job.get("resultProjection")
        if "resultProjection" in job:
            _require(projection == requested_view == ARTIFACT_VIEW)
        device = job.get("deviceId")
        receipt = job.get("resultByteReceipt")
        _require(isinstance(device, str) and bool(device) and isinstance(receipt, dict)
                 and receipt.get("schema") == "luch.core.native-result-bytes.v1"
                 and receipt.get("jobId") == job_id and receipt.get("executionSubject") == subject
                 and receipt.get("deviceId") == device)

        result = job.get("result")
        _require(isinstance(result, dict) and result.get("isError") is False)
        parts = result.get("content")
        _require(isinstance(parts, list) and len(parts) == 1 and isinstance(parts[0], dict))
        part = parts[0]
        text = part.get("text")
        _require(part.get("type") == "text" and isinstance(text, str))
        _require(_checksum_matches(receipt.get("result"), "utf8", text.encode("utf-8")))
        payload = json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=lambda _: _require(False))
        _require(isinstance(payload, dict))
        if projection is None or "structuredContent" in result:
            structured = result.get("structuredContent")
            _require(isinstance(structured, dict))
            _require(json.dumps(payload, sort_keys=True, allow_nan=False)
                     == json.dumps(structured, sort_keys=True, allow_nan=False))
        _require(payload.get("ok") is True and payload.get("provider") == "luch.files.v0.1"
                 and payload.get("operation") == "read")

        file = payload.get("result")
        _require(isinstance(file, dict) and file.get("encoding") == "base64"
                 and file.get("truncated") is False)
        size = file.get("size")
        encoded = file.get("data")
        _require(type(size) is int and 0 <= size <= NATIVE_FILE_MAX_BYTES
                 and isinstance(encoded, str) and len(encoded) == 4 * ((size + 2) // 3))
        data = base64.b64decode(encoded, validate=True)
        _require(base64.b64encode(data).decode("ascii") == encoded and len(data) == size)
        artifact = receipt.get("artifact")
        _require(_checksum_matches(artifact, "base64-content", data) and artifact["sha256"] == file.get("sha256"))
        original_path = file.get("path")
        _require(isinstance(original_path, str) and original_path.startswith("/"))
        basename = original_path.rsplit("/", 1)[-1]
        name = re.sub(r"[^A-Za-z0-9._ -]", "_", basename).strip(" .")
        if not name or len(name) > 180:
            name = "artifact.bin"
        preferred_name = basename.strip(" .")
        if (preferred_name.isascii() or not all(c in "._ -" or category(c)[0] in "LMN" for c in preferred_name)
                or len(preferred_name.encode("utf-8")) > 180):
            preferred_name = None
        return NativeFile(name, data, artifact["sha256"], preferred_name)
    except NativeFileError:
        raise
    except (ValueError, TypeError, RecursionError, binascii.Error):
        raise NativeFileError("NATIVE_FILE_UNVERIFIED") from None
