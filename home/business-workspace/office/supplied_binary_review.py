"""Operator-supplied binary business documents and media, offline only.

Input bytes are explicit base64 in the human-operated workspace. No arbitrary
input paths, archive extraction, provider retrieval, macros, formula execution,
shell command, browser or network action is exposed.
"""
from __future__ import annotations

import base64
import binascii
import math
import re
import wave
from datetime import date, datetime, time
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
from typing import NamedTuple
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


class Artifact(NamedTuple):
    data: bytes
    sha256: str


DOC_BYTES = 8 * 1024 * 1024
IMAGE_BYTES = 12 * 1024 * 1024
AUDIO_BYTES = 32 * 1024 * 1024
OOXML_BYTES = 48 * 1024 * 1024
TEXT_CHARS = 200000
_IMAGE_KINDS = {"png", "jpeg", "webp"}
_OFFICE_KINDS = {"docx", "xlsx", "pptx"}


def _object(raw, required, optional=()):
    if type(raw) is not dict:
        raise ValueError("Expected a JSON object")
    missing, extra = set(required) - raw.keys(), raw.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"Missing fields: {sorted(missing)}; unexpected: {sorted(extra)}")
    return raw


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in the supported range")
    return value


def _format_limit(kind):
    if kind == "wav":
        return AUDIO_BYTES
    if kind in _IMAGE_KINDS:
        return IMAGE_BYTES
    if kind in _OFFICE_KINDS or kind in {"pdf", "txt"}:
        return DOC_BYTES
    raise ValueError("Unsupported local file format")


def _bytes(value):
    item = _object(value, ("format", "content_base64"))
    kind, encoded = item["format"], item["content_base64"]
    if not isinstance(kind, str):
        raise ValueError("Explicit supported format required")
    limit = _format_limit(kind)
    if not isinstance(encoded, str) or len(encoded) > 4 * ((limit + 2) // 3):
        raise ValueError("Supplied binary input exceeds the local format budget")
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid base64 input") from error
    if not payload or len(payload) > limit:
        raise ValueError("Empty or oversized supplied binary input")
    return kind, payload


def _xml_text(data):
    # This local reader intentionally supports ordinary UTF-8 OOXML only.
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError as error:
        raise ValueError("Unsupported XML encoding in supplied Office document") from error
    upper = text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("DTD/entity declarations are not supported")
    return text


def _office_archive(payload, kind, *, inspect_xml=False):
    required = {"[Content_Types].xml", {"docx": "word/document.xml",
                 "xlsx": "xl/workbook.xml", "pptx": "ppt/presentation.xml"}[kind]}
    try:
        archive = ZipFile(BytesIO(payload))
    except BadZipFile as error:
        raise ValueError("Invalid Office ZIP container") from error
    try:
        records = archive.infolist()
        if len(records) > 512 or sum(item.file_size for item in records) > OOXML_BYTES:
            raise ValueError("Office archive exceeds the local entry/decompression budget")
        names = set()
        for item in records:
            name = item.filename
            p = PurePosixPath(name)
            lower = name.lower()
            if (name in names or p.is_absolute() or ".." in p.parts or "\\" in name
                    or ":" in name or item.flag_bits & 1):
                raise ValueError("Unsupported archive entry name, duplicate or encryption")
            if ("vbaproject" in lower or "/activex/" in lower or "/embeddings/" in lower):
                raise ValueError("Macro-enabled or embedded active Office content is not supported")
            names.add(name)
        if not required <= names:
            raise ValueError("The supplied container does not match the declared Office document type")
        if inspect_xml:
            for item in records:
                if item.filename.lower().endswith((".xml", ".rels")):
                    _xml_text(archive.read(item))
        return archive, len(records)
    except Exception:
        archive.close()
        raise


def _identify(kind, payload):
    if kind == "pdf":
        valid = payload.startswith(b"%PDF-")
    elif kind == "png":
        valid = payload.startswith(b"\x89PNG\r\n\x1a\n")
    elif kind == "jpeg":
        valid = payload.startswith(b"\xff\xd8\xff")
    elif kind == "webp":
        valid = len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP"
    elif kind == "wav":
        valid = len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WAVE"
    elif kind == "txt":
        try:
            payload.decode("utf-8")
            valid = True
        except UnicodeError:
            valid = False
    elif kind in _OFFICE_KINDS:
        archive, entries = _office_archive(payload, kind)
        archive.close()
        return {"recognized_format": kind, "container_entries": entries}
    else:
        valid = False
    if not valid:
        raise ValueError("Supplied file does not match the declared format")
    return {"recognized_format": kind}


def _metadata(kind, payload):
    return {"format": kind, "bytes": len(payload), "sha256": sha256(payload).hexdigest(),
            **_identify(kind, payload)}


def attachment_metadata_review(request):
    """F174 — fingerprint an explicitly supplied supported attachment, without transfer."""
    data = _object(request, ("file",))
    kind, payload = _bytes(data["file"])
    return {"ok": True, **_metadata(kind, payload),
            "provider_attachment_status": "not_verified",
            "note": "Container recognition and a content hash are not a provider receipt or malware scan. No attachment is fetched or sent."}


def pdf_supplied_text_review(request):
    """F248 — extract normal selectable text from supplied unencrypted PDF pages."""
    data = _object(request, ("file", "first_page", "last_page"))
    kind, payload = _bytes(data["file"])
    if kind != "pdf":
        raise ValueError("Expected a supplied PDF")
    metadata = _metadata(kind, payload)
    first = _integer(data["first_page"], "first_page", 1, 500)
    last = _integer(data["last_page"], "last_page", first, 500)
    if last - first + 1 > 40:
        raise ValueError("Select up to 40 pages in one local review")
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise ValueError("PDF reading requires the optional local pypdf dependency") from error
    try:
        reader = PdfReader(BytesIO(payload), strict=True)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported by this local interface")
        total = len(reader.pages)
        if total > 500 or last > total:
            raise ValueError("Requested range is outside the supported supplied document")
        remaining, pages = TEXT_CHARS, []
        for number in range(first, last + 1):
            value = reader.pages[number - 1].extract_text() or ""
            taken = value[:remaining]
            pages.append({"page": number, "text": taken, "text_truncated": len(taken) != len(value),
                          "selectable_text_present": bool(value.strip())})
            remaining -= len(taken)
            if remaining == 0:
                break
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Cannot extract supported selectable text from this supplied PDF") from error
    return {"ok": True, "file": metadata, "page_count": total, "pages": pages,
            "range_complete": bool(pages) and pages[-1]["page"] == last and not any(p["text_truncated"] for p in pages),
            "note": "No OCR, form actions, external links or attachments are processed. Absence of selectable text is not an empty scanned page."}


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(name):
    return "{" + W + "}" + name


def _word_paragraph(node):
    parts = []
    for child in node.iter():
        if child.tag == _w("t"):
            parts.append(child.text or "")
        elif child.tag == _w("tab"):
            parts.append("\t")
        elif child.tag in {_w("br"), _w("cr")}:
            parts.append("\n")
    return "".join(parts)


def docx_supplied_text_review(request):
    """F217 — read explicit paragraph/table text from supplied ordinary DOCX."""
    data = _object(request, ("file",))
    kind, payload = _bytes(data["file"])
    if kind != "docx":
        raise ValueError("Expected a supplied DOCX")
    archive, entry_count = _office_archive(payload, kind, inspect_xml=True)
    try:
        document_xml = _xml_text(archive.read("word/document.xml"))
    finally:
        archive.close()
    try:
        root = ET.fromstring(document_xml)
    except ET.ParseError as error:
        raise ValueError("Invalid Word document XML") from error
    body = root.find(_w("body"))
    if body is None:
        raise ValueError("Missing supported Word document body")
    blocks, used, omitted, truncated = [], 0, 0, False
    for element in body:
        if element.tag == _w("p"):
            text = _word_paragraph(element)
            pstyle = element.find("./" + _w("pPr") + "/" + _w("pStyle"))
            block = {"kind": "paragraph", "text": text,
                     "supplied_style_ref": None if pstyle is None else pstyle.get(_w("val"))}
            cost = len(text)
        elif element.tag == _w("tbl"):
            rows = []
            for row in element.findall(_w("tr")):
                rows.append(["\n".join(_word_paragraph(p) for p in cell.findall(_w("p"))) for cell in row.findall(_w("tc"))])
            block = {"kind": "table", "rows": rows}
            cost = sum(len(text) for row in rows for text in row)
        else:
            if element.tag != _w("sectPr"):
                omitted += 1
            continue
        if used + cost > TEXT_CHARS or len(blocks) >= 1000:
            truncated = True
            break
        used += cost
        blocks.append(block)
    return {"ok": True, "file": {"format": "docx", "bytes": len(payload), "sha256": sha256(payload).hexdigest(),
                                     "container_entries": entry_count},
            "blocks": blocks, "truncated": truncated, "other_body_nodes_omitted": omitted,
            "note": "Only ordinary body paragraph/table display text is extracted. No macros, images, link targets, field instructions or provider files are opened."}


def xlsx_supplied_cell_review(request):
    """F218 — local supplied Excel cell reading; no formula calculation or external links."""
    data = _object(request, ("file", "sheet_name", "row_limit", "column_limit"))
    kind, payload = _bytes(data["file"])
    if kind != "xlsx":
        raise ValueError("Expected a supplied XLSX")
    limit_rows = _integer(data["row_limit"], "row_limit", 1, 1000)
    limit_cols = _integer(data["column_limit"], "column_limit", 1, 64)
    if limit_rows * limit_cols > 20000:
        raise ValueError("Selected cell rectangle exceeds the local review budget")
    if not isinstance(data["sheet_name"], str):
        raise ValueError("Supply the exact worksheet name")
    archive, entry_count = _office_archive(payload, kind, inspect_xml=True)
    archive.close()
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise ValueError("XLSX reading requires the optional local openpyxl dependency") from error
    try:
        book = load_workbook(BytesIO(payload), read_only=True, data_only=False, keep_links=False)
    except Exception as error:
        raise ValueError("Cannot open the supplied supported workbook") from error
    try:
        if data["sheet_name"] not in book.sheetnames:
            return {"ok": False, "reason": "sheet_not_found", "supplied_sheet_names": book.sheetnames}
        sheet = book[data["sheet_name"]]
        actual_rows, actual_cols = sheet.max_row, sheet.max_column
        height = limit_rows if not isinstance(actual_rows, int) else min(limit_rows, actual_rows)
        width = limit_cols if not isinstance(actual_cols, int) else min(limit_cols, actual_cols)
        rows = []
        for i, cells in enumerate(sheet.iter_rows(min_row=1, max_row=height, min_col=1, max_col=width), 1):
            values = []
            for j, cell in enumerate(cells, 1):
                value = cell.value
                if value is None:
                    values.append(None)
                    continue
                cell_type = cell.data_type
                if isinstance(value, (date, datetime, time)):
                    value = value.isoformat()
                elif isinstance(value, Decimal):
                    value = str(value)
                elif isinstance(value, float) and not math.isfinite(value):
                    value = None
                elif not isinstance(value, (str, int, float, bool)):
                    value = str(value)
                values.append({"column": j, "supplied_cell_type": cell_type,
                               "value": value, "number_format": cell.number_format,
                               "formula_not_evaluated": cell_type == "f"})
            rows.append({"row": i, "cells": values})
    except Exception as error:
        raise ValueError("Cannot read the requested supported workbook range") from error
    finally:
        book.close()
    return {"ok": True, "file": {"format": "xlsx", "bytes": len(payload), "sha256": sha256(payload).hexdigest(),
                                     "container_entries": entry_count},
            "sheet_name": data["sheet_name"], "reported_max_row": actual_rows, "reported_max_column": actual_cols,
            "selected_row_limit": limit_rows, "selected_column_limit": limit_cols, "rows": rows,
            "note": "Formula strings are returned, never evaluated. No cached value, link destination or provider state is inferred."}


def pptx_supplied_slide_review(request):
    """F224 — extract explicitly selected slides' ordinary display text in deck order."""
    data = _object(request, ("file", "first_slide", "last_slide"))
    kind, payload = _bytes(data["file"])
    if kind != "pptx":
        raise ValueError("Expected a supplied PPTX")
    first = _integer(data["first_slide"], "first_slide", 1, 500)
    last = _integer(data["last_slide"], "last_slide", first, 500)
    if last - first + 1 > 40:
        raise ValueError("Select up to 40 slides in one local review")
    p = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    r = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    rel = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    slide_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
    archive, entry_count = _office_archive(payload, kind, inspect_xml=True)
    try:
        presentation = ET.fromstring(_xml_text(archive.read("ppt/presentation.xml")))
        relationships = ET.fromstring(_xml_text(archive.read("ppt/_rels/presentation.xml.rels")))
        targets = {}
        for item in relationships.findall(rel + "Relationship"):
            if item.get("Type") != slide_type:
                continue
            key, target = item.get("Id"), item.get("Target")
            if (not key or key in targets or item.get("TargetMode", "Internal") != "Internal"
                    or not isinstance(target, str)):
                raise ValueError("Unsupported slide relationship")
            if re.fullmatch(r"slides/slide[0-9]+\.xml", target):
                target = "ppt/" + target
            elif re.fullmatch(r"/ppt/slides/slide[0-9]+\.xml", target):
                target = target[1:]
            else:
                raise ValueError("Unsupported internal slide part")
            targets[key] = target
        ordered = [item.get(r + "id") for item in presentation.findall("./" + p + "sldIdLst/" + p + "sldId")]
        if len(ordered) > 500 or len(set(ordered)) != len(ordered) or any(key not in targets for key in ordered):
            raise ValueError("Unsupported or incomplete presentation slide order")
        if last > len(ordered):
            raise ValueError("Requested slide range is outside the supplied deck")
        slides, remaining = [], TEXT_CHARS
        for number in range(first, last + 1):
            root = ET.fromstring(_xml_text(archive.read(targets[ordered[number - 1]])))
            tree = root.find("./" + p + "cSld/" + p + "spTree")
            if tree is None:
                raise ValueError("Missing supported slide shape tree")
            paragraphs = []
            for paragraph in tree.iter(a + "p"):
                text = "".join((child.text or "") if child.tag == a + "t" else "\n"
                               for child in paragraph.iter() if child.tag in {a + "t", a + "br"})
                if text:
                    paragraphs.append(text)
            value = "\n".join(paragraphs)
            selection = value[:remaining]
            slides.append({"slide": number, "display_text": selection,
                           "text_truncated": len(selection) != len(value)})
            remaining -= len(selection)
            if remaining == 0:
                break
    except (ET.ParseError, KeyError) as error:
        raise ValueError("Incomplete or invalid supported presentation XML") from error
    finally:
        archive.close()
    return {"ok": True, "file": {"format": "pptx", "bytes": len(payload), "sha256": sha256(payload).hexdigest(),
                                     "container_entries": entry_count},
            "slide_count": len(ordered), "slides": slides,
            "range_complete": bool(slides) and slides[-1]["slide"] == last and not any(s["text_truncated"] for s in slides),
            "note": "Only ordinary slide display text is extracted. Layout, notes, external media, embedded objects and images are not processed."}


def image_crop_resize_export(request):
    """F225 — static crop/resize of explicitly supplied raster bytes, clean PNG output."""
    data = _object(request, ("file", "crop", "resize"))
    kind, payload = _bytes(data["file"])
    if kind not in _IMAGE_KINDS:
        raise ValueError("Supply one static PNG, JPEG or WebP")
    source = _metadata(kind, payload)
    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise ValueError("Raster editing requires the optional local Pillow dependency") from error
    try:
        with Image.open(BytesIO(payload)) as image:
            if image.format.lower() != kind or getattr(image, "n_frames", 1) != 1 or image.width * image.height > 30000000:
                raise ValueError("Unsupported raster type, animation or pixel budget")
            oriented = ImageOps.exif_transpose(image)
            clean = oriented.convert("RGBA" if "A" in oriented.getbands() or "transparency" in oriented.info else "RGB")
            source_size = [clean.width, clean.height]
            if data["crop"] is not None:
                crop = _object(data["crop"], ("left", "top", "right", "bottom"))
                left = _integer(crop["left"], "left", 0, clean.width - 1)
                top = _integer(crop["top"], "top", 0, clean.height - 1)
                right = _integer(crop["right"], "right", left + 1, clean.width)
                bottom = _integer(crop["bottom"], "bottom", top + 1, clean.height)
                clean = clean.crop((left, top, right, bottom))
            if data["resize"] is not None:
                size = _object(data["resize"], ("width", "height"))
                width = _integer(size["width"], "width", 1, 12000)
                height = _integer(size["height"], "height", 1, 12000)
                if width * height > 30000000:
                    raise ValueError("Requested output pixel budget exceeded")
                clean = clean.resize((width, height), Image.Resampling.LANCZOS)
            stream = BytesIO()
            clean.info.clear()
            clean.save(stream, format="PNG")
            output = stream.getvalue()
            output_size = [clean.width, clean.height]
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Cannot edit this supported supplied static raster") from error
    if len(output) > IMAGE_BYTES:
        raise ValueError("Generated PNG exceeds the local artifact budget")
    return {"source": source, "oriented_source_size": source_size, "output_size": output_size,
            "crop": data["crop"], "resize": data["resize"]}, Artifact(output, sha256(output).hexdigest()), "png"


def wav_clip_export(request):
    """F226 — local PCM WAV editing from explicit time intervals, no synthesis or ASR."""
    data = _object(request, ("file", "segments_ms"))
    kind, payload = _bytes(data["file"])
    if kind != "wav":
        raise ValueError("Supply PCM WAV")
    source = _metadata(kind, payload)
    segments = data["segments_ms"]
    if not isinstance(segments, list) or not segments:
        raise ValueError("Supply explicit nonempty edit intervals")
    try:
        with wave.open(BytesIO(payload), "rb") as audio:
            channels, width, rate, count = audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getnframes()
            if audio.getcomptype() != "NONE" or channels not in range(1, 9) or width not in (1, 2, 3, 4) or rate < 1:
                raise ValueError("Only ordinary uncompressed PCM WAV is supported")
            frame_bytes = channels * width
            if count * frame_bytes > AUDIO_BYTES:
                raise ValueError("Decoded audio size exceeds the local budget")
            spans, total, chunks = [], 0, []
            for value in segments:
                row = _object(value, ("start_ms", "end_ms"))
                a, b = row["start_ms"], row["end_ms"]
                if type(a) is not int or type(b) is not int or a < 0 or b <= a:
                    raise ValueError("Use ordered endpoints in integer milliseconds")
                # Choose frames entirely inside the supplied time interval.
                start = (a * rate + 999) // 1000
                end = (b * rate) // 1000
                if not 0 <= start < end <= count:
                    raise ValueError("Edit interval exceeds supplied audio or contains no complete frame")
                frames = end - start
                total += frames
                if total * frame_bytes > AUDIO_BYTES:
                    raise ValueError("Requested edited audio exceeds the local output budget")
                audio.setpos(start)
                chunk = audio.readframes(frames)
                if len(chunk) != frames * frame_bytes:
                    raise ValueError("Supplied WAV frame data is incomplete")
                chunks.append(chunk)
                spans.append({"start_frame": start, "end_frame": end, "requested_ms": [a, b]})
        stream = BytesIO()
        with wave.open(stream, "wb") as target:
            target.setnchannels(channels)
            target.setsampwidth(width)
            target.setframerate(rate)
            for chunk in chunks:
                target.writeframesraw(chunk)
        result = stream.getvalue()
    except (wave.Error, EOFError) as error:
        raise ValueError("Invalid supplied PCM WAV") from error
    return {"source": source, "rate": rate, "channels": channels, "sample_width": width,
            "segments": spans, "output_frames": total}, Artifact(result, sha256(result).hexdigest()), "wav"
