"""Typed local editable DOCX builder for explicit business document blocks (F217).

No arbitrary document import, filesystem access, external relationship, hyperlink,
macro, embedded executable format or provider operation is supported.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from typing import NamedTuple
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import re

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML = "http://www.w3.org/XML/1998/namespace"
ET.register_namespace("w", W)
MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_BYTES = 4 * 1024 * 1024
MAX_TABLE_CELLS = 20000
MAX_TEXT_RUNS = 60000


class DocumentArtifact(NamedTuple):
    data: bytes
    sha256: str


def _text(value):
    if not isinstance(value, str):
        raise ValueError("Document text must be a string")
    if any(not (ch in "\r\n\t" or 32 <= ord(ch) <= 0xD7FF or
                0xE000 <= ord(ch) <= 0xFFFD or 0x10000 <= ord(ch) <= 0x10FFFF) for ch in value):
        raise ValueError("Unsupported control character in document text")
    return value


def normalize_document(spec):
    if type(spec) is not dict or set(spec) != {"title", "blocks"}:
        raise ValueError("Expected {title, blocks}")
    title = _text(spec["title"])
    blocks = spec["blocks"]
    if type(blocks) is not list or not 1 <= len(blocks) <= 500:
        raise ValueError("Document must contain 1–500 typed blocks")
    clean, size = [], len(title.encode("utf-8"))
    cells_total = 0
    runs = 1 + title.count("\n") + title.count("\r") + title.count("\t")
    def account_text(value):
        nonlocal size, runs
        size += len(value.encode("utf-8"))
        runs += 1 + value.count("\n") + value.count("\r") + value.count("\t")
        if size > MAX_SOURCE_BYTES or runs > MAX_TEXT_RUNS:
            raise ValueError("Typed document exceeds its source/structure budget")
    for row in blocks:
        if type(row) is not dict:
            raise ValueError("Typed document block must be an object")
        kind = row.get("kind")
        if kind == "paragraph" and set(row) == {"kind", "text"}:
            value = _text(row["text"])
            account_text(value)
            clean.append({"kind": kind, "text": value})
        elif kind == "heading" and set(row) == {"kind", "level", "text"}:
            level = row["level"]
            if type(level) is not int or level not in (1, 2, 3):
                raise ValueError("Heading level must be 1, 2 or 3")
            value = _text(row["text"])
            account_text(value)
            clean.append({"kind": kind, "level": level, "text": value})
        elif kind == "table" and set(row) == {"kind", "rows"}:
            rows = row["rows"]
            if type(rows) is not list or not 1 <= len(rows) <= 200:
                raise ValueError("Invalid table row count")
            if type(rows[0]) is not list or not 1 <= len(rows[0]) <= 20:
                raise ValueError("Invalid table column count")
            width = len(rows[0])
            cells_total += len(rows) * width
            if cells_total > MAX_TABLE_CELLS:
                raise ValueError("Document table cell budget exceeded")
            typed = []
            for cells in rows:
                if type(cells) is not list or len(cells) != width:
                    raise ValueError("All table rows must have the same supplied width")
                text_cells = [_text(value) for value in cells]
                for value in text_cells:
                    account_text(value)
                typed.append(text_cells)
            clean.append({"kind": kind, "rows": typed})
        else:
            raise ValueError("Unsupported document block or fields")
        if size > MAX_SOURCE_BYTES or runs > MAX_TEXT_RUNS:
            raise ValueError("Typed document exceeds its source/structure budget")
    return {"title": title, "blocks": clean}


def _w(name):
    return "{" + W + "}" + name


def _node(parent, name, **values):
    return ET.SubElement(parent, _w(name), {_w(k): str(v) for k, v in values.items()})


def _paragraph(parent, text, style=None):
    p = _node(parent, "p")
    if style is not None:
        _node(_node(p, "pPr"), "pStyle", val=style)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for line_index, line in enumerate(text.split("\n")):
        if line_index:
            _node(_node(p, "r"), "br")
        for tab_index, segment in enumerate(line.split("\t")):
            if tab_index:
                _node(_node(p, "r"), "tab")
            run = _node(p, "r")
            t = _node(run, "t")
            t.set("{" + XML + "}space", "preserve")
            # Preserve literal OOXML escape-looking sequences as text.
            t.text = re.sub(r"_(?=x[0-9A-Fa-f]{4}_)", "_x005F_", segment)
    return p


def _table(parent, rows):
    tbl = _node(parent, "tbl")
    props = _node(tbl, "tblPr")
    _node(props, "tblW", w=0, type="auto")
    borders = _node(props, "tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        _node(borders, side, val="single", sz=4, color="D4E1E0")
    width = max(1, 9000 // len(rows[0]))
    grid = _node(tbl, "tblGrid")
    for _ in rows[0]:
        _node(grid, "gridCol", w=width)
    for row in rows:
        tr = _node(tbl, "tr")
        for text in row:
            tc = _node(tr, "tc")
            _node(_node(tc, "tcPr"), "tcW", w=width, type="dxa")
            _paragraph(tc, text)
    return tbl


def _styles():
    root = ET.Element(_w("styles"))
    normal = _node(root, "style", type="paragraph", default="1", styleId="Normal")
    _node(normal, "name", val="Normal")
    ppr = _node(normal, "pPr")
    _node(ppr, "spacing", after=100, line=276, lineRule="auto")
    rp = _node(normal, "rPr")
    _node(rp, "color", val="143C43")
    _node(rp, "sz", val=22)
    for style_id, name, size in (("Title", "Title", 44), ("Heading1", "heading 1", 34),
                                  ("Heading2", "heading 2", 28), ("Heading3", "heading 3", 24)):
        style = _node(root, "style", type="paragraph", styleId=style_id)
        _node(style, "name", val=name)
        _node(style, "basedOn", val="Normal")
        _node(style, "next", val="Normal")
        _node(style, "qFormat")
        p = _node(style, "pPr")
        _node(p, "keepNext")
        _node(p, "spacing", before=200, after=100)
        rr = _node(style, "rPr")
        _node(rr, "b")
        _node(rr, "color", val="143C43")
        _node(rr, "sz", val=size)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def create_docx(spec):
    clean = normalize_document(spec)
    document = ET.Element(_w("document"))
    body = _node(document, "body")
    if clean["title"]:
        _paragraph(body, clean["title"], "Title")
    for block in clean["blocks"]:
        if block["kind"] == "paragraph":
            _paragraph(body, block["text"])
        elif block["kind"] == "heading":
            _paragraph(body, block["text"], "Heading" + str(block["level"]))
        else:
            _table(body, block["rows"])
    section = _node(body, "sectPr")
    _node(section, "pgSz", w=11906, h=16838)
    _node(section, "pgMar", top=1080, right=1080, bottom=1080, left=1080,
          header=720, footer=720, gutter=0)
    types = b"""<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""
    root_rels = b"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    document_rels = b"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""
    parts = {
        "[Content_Types].xml": types,
        "_rels/.rels": root_rels,
        "word/document.xml": ET.tostring(document, encoding="utf-8", xml_declaration=True),
        "word/styles.xml": _styles(),
        "word/_rels/document.xml.rels": document_rels,
    }
    if sum(len(value) for value in parts.values()) > MAX_ARTIFACT_BYTES * 8:
        raise ValueError("Generated XML exceeds the document byte budget")
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for path, content in parts.items():
            entry = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, content)
    payload = stream.getvalue()
    if len(payload) > MAX_ARTIFACT_BYTES:
        raise ValueError("Generated document exceeds the artifact byte budget")
    return DocumentArtifact(payload, sha256(payload).hexdigest())


def edit_docx_block(spec, index, block):
    clean = normalize_document(spec)
    if type(index) is not int or not 0 <= index < len(clean["blocks"]):
        raise ValueError("Invalid zero-based block index")
    clean["blocks"][index] = block
    updated = normalize_document(clean)
    return updated, create_docx(updated)
