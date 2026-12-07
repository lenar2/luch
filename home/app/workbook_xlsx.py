"""F219: bounded editable XLSX for typed, caller-owned workbook data.

Pure local compilation; no provider write, filesystem path, storage or new grant.
A host must bind the typed source to the current account and use its existing
verified artifact carrier. Edits regenerate that typed source, not arbitrary XLSX.
"""
from datetime import date
from hashlib import sha256
from io import BytesIO
from math import isfinite
from typing import NamedTuple
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
import re

MAX_BYTES = 2 * 1024 * 1024
MAX_SHEETS, MAX_ROWS, MAX_COLS, MAX_CELLS = 8, 1000, 64, 20000
MAX_TEXT_BYTES = 1024 * 1024
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
FORMATS = {"general": 0, "integer": 1, "decimal": 2, "percent": 3,
           "date": 4, "RUB": 5, "USD": 6, "EUR": 7}
CODES = ("0", "0.00", "0.00%", "yyyy-mm-dd", '#,##0.00 "₽"',
         '#,##0.00 "$"', '#,##0.00 "€"')
_REF = r"\$?([A-Z]{1,2})\$?([1-9][0-9]{0,3})"
_ATOM = r"(?:\$?[A-Z]{1,2}\$?[1-9][0-9]{0,3}|[0-9]{1,12}(?:\.[0-9]{1,8})?)"
_ARITH = re.compile(_ATOM + r"(?:[+\-*/]" + _ATOM + r"){0,15}", re.ASCII)
_AGG = re.compile(r"(?:SUM|AVERAGE|MIN|MAX|COUNT)\(" + _REF + r"(?::" + _REF + r")?\)", re.ASCII)
_XML_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_BAD_TITLE = re.compile(r"[\[\]:*?/\\]")

class WorkbookError(ValueError):
    pass

class WorkbookArtifact(NamedTuple):
    name: str
    data: bytes
    sha256: str

def _require(ok, code):
    if not ok:
        raise WorkbookError(code)

def _text(x, max_len=32767):
    _require(type(x) is str and len(x) <= max_len and not _XML_BAD.search(x),
             "workbook_invalid_text")
    return x

def _col(n):
    s = ""
    while n:
        n, r = divmod(n-1, 26)
        s = chr(65+r) + s
    return s

def _colnum(s):
    n = 0
    for ch in s:
        n = n*26 + ord(ch)-64
    return n

def _formula(x):
    _require(type(x) is str and 2 <= len(x) <= 256 and x.startswith("="),
             "workbook_unsupported_formula")
    f = x[1:]
    _require(bool(_ARITH.fullmatch(f) or _AGG.fullmatch(f)), "workbook_unsupported_formula")
    for col, row in re.findall(_REF, f):
        _require(_colnum(col) <= MAX_COLS and int(row) <= MAX_ROWS,
                 "workbook_formula_reference_out_of_bounds")
    return f

def _cell(value):
    if value is None:
        return None
    _require(type(value) is dict and {"type", "value"} <= set(value)
             and set(value) <= {"type", "value", "format"}, "workbook_invalid_cell")
    t, v = value["type"], value["value"]
    _require(type(t) is str, "workbook_invalid_cell")
    fmt = value.get("format", "date" if t == "date" else "general")
    _require(type(fmt) is str and fmt in FORMATS, "workbook_invalid_format")
    if t == "text":
        _text(v)
        _require(fmt == "general", "workbook_invalid_format")
    elif t == "boolean":
        _require(type(v) is bool and fmt == "general", "workbook_invalid_boolean")
    elif t == "number":
        _require(type(v) in (int, float) and abs(v) <= 1e15 and isfinite(v),
                 "workbook_invalid_number")
        _require(fmt != "date", "workbook_invalid_format")
    elif t == "date":
        _require(type(v) is str and bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v))
                 and fmt == "date", "workbook_invalid_date")
        try:
            d = date.fromisoformat(v)
        except ValueError:
            raise WorkbookError("workbook_invalid_date") from None
        _require(d >= date(1900, 3, 1), "workbook_invalid_date")
    elif t == "formula":
        _formula(v)
    else:
        raise WorkbookError("workbook_invalid_cell_type")
    return {"type": t, "value": v, "format": fmt}

def normalize(spec):
    _require(type(spec) is dict and set(spec) == {"sheets"}, "workbook_invalid_spec")
    sheets = spec["sheets"]
    _require(type(sheets) is list and 1 <= len(sheets) <= MAX_SHEETS, "workbook_sheet_limit")
    out, titles, count, text_bytes = [], set(), 0, 0
    for sheet in sheets:
        _require(type(sheet) is dict and set(sheet) == {"name", "rows"}, "workbook_invalid_sheet")
        name, rows = sheet["name"], sheet["rows"]
        _require(bool(_text(name, 31).strip()) and not _BAD_TITLE.search(name)
                 and name == name.strip() and not name.startswith("'") and not name.endswith("'")
                 and name.casefold() not in titles and name.casefold() != "history",
                 "workbook_invalid_sheet_name")
        titles.add(name.casefold())
        _require(type(rows) is list and len(rows) <= MAX_ROWS, "workbook_row_limit")
        result = []
        for row in rows:
            _require(type(row) is list and len(row) <= MAX_COLS, "workbook_column_limit")
            count += len(row)
            _require(count <= MAX_CELLS, "workbook_cell_limit")
            parsed = [_cell(v) for v in row]
            text_bytes += sum(len(c["value"].encode("utf-8")) for c in parsed
                              if c is not None and type(c["value"]) is str)
            _require(text_bytes <= MAX_TEXT_BYTES, "workbook_text_limit")
            result.append(parsed)
        out.append({"name": name, "rows": result})
    return {"sheets": out}

def edit_row(spec, sheet_name, row_number, cells):
    """Replace one existing row of the same owned typed document; no in-place write."""
    clean = normalize(spec)
    _require(type(sheet_name) is str and type(row_number) is int and row_number >= 1,
             "workbook_invalid_edit")
    for sheet in clean["sheets"]:
        if sheet["name"] == sheet_name:
            _require(row_number <= len(sheet["rows"]), "workbook_row_not_found")
            sheet["rows"][row_number-1] = cells
            return normalize(clean)
    raise WorkbookError("workbook_sheet_not_found")

def _xml(root):
    # Preserve literal carriage returns through XML 1.0 line-ending normalization.
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).replace(b"\r", b"&#13;")

def _sub(root, tag, **attrs):
    return ET.SubElement(root, tag, {k: str(v) for k,v in attrs.items()})

def _sheet(rows):
    root = ET.Element("worksheet", {"xmlns": NS})
    data = _sub(root, "sheetData")
    for ri, row in enumerate(rows, 1):
        rr = _sub(data, "row", r=ri)
        for ci, cell in enumerate(row, 1):
            if cell is None:
                continue
            t, v, fmt = cell["type"], cell["value"], cell["format"]
            c = _sub(rr, "c", r=f"{_col(ci)}{ri}", s=FORMATS[fmt])
            if t == "text":
                c.set("t", "inlineStr")
                inline = _sub(c, "is")
                txt = _sub(inline, "t")
                txt.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                # Escape OOXML's literal _xHHHH_ syntax before XML encoding.
                txt.text = re.sub(r"_(?=x[0-9A-Fa-f]{4}_)", "_x005F_", v)
            elif t == "formula":
                _sub(c, "f").text = _formula(v)
            elif t == "boolean":
                c.set("t", "b")
                _sub(c, "v").text = "1" if v else "0"
            elif t == "date":
                _sub(c, "v").text = str((date.fromisoformat(v)-date(1899,12,30)).days)
            else:
                _sub(c, "v").text = str(v)
    return _xml(root)

def _styles():
    r = ET.Element("styleSheet", {"xmlns": NS})
    fmts = _sub(r, "numFmts", count=len(CODES))
    for i, code in enumerate(CODES, 164):
        _sub(fmts, "numFmt", numFmtId=i, formatCode=code)
    fonts = _sub(r, "fonts", count=1)
    f = _sub(fonts, "font")
    _sub(f, "sz", val=11); _sub(f, "name", val="Calibri")
    fills = _sub(r, "fills", count=2)
    _sub(_sub(fills, "fill"), "patternFill", patternType="none")
    _sub(_sub(fills, "fill"), "patternFill", patternType="gray125")
    borders = _sub(r, "borders", count=1)
    border = _sub(borders, "border")
    for edge in ("left", "right", "top", "bottom", "diagonal"):
        _sub(border, edge)
    base = _sub(r, "cellStyleXfs", count=1)
    _sub(base, "xf", numFmtId=0, fontId=0, fillId=0, borderId=0)
    xfs = _sub(r, "cellXfs", count=8)
    for i in range(8):
        _sub(xfs, "xf", numFmtId=0 if i == 0 else 163+i, fontId=0,
             fillId=0, borderId=0, xfId=0, applyNumberFormat=1)
    _sub(_sub(r, "cellStyles", count=1), "cellStyle", name="Normal", xfId=0, builtinId=0)
    return _xml(r)

def create_xlsx(spec):
    clean = normalize(spec)
    book = ET.Element("workbook", {"xmlns": NS, "xmlns:r": REL})
    tabs = _sub(book, "sheets")
    rels = ET.Element("Relationships", {"xmlns": PKG})
    types = ET.Element("Types", {"xmlns": CT})
    _sub(types, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
    _sub(types, "Default", Extension="xml", ContentType="application/xml")
    _sub(types, "Override", PartName="/xl/workbook.xml",
         ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml")
    _sub(types, "Override", PartName="/xl/styles.xml",
         ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml")
    rootrels = ET.Element("Relationships", {"xmlns": PKG})
    _sub(rootrels, "Relationship", Id="rId1", Type=REL+"/officeDocument", Target="xl/workbook.xml")
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        for i, sheet in enumerate(clean["sheets"], 1):
            _sub(tabs, "sheet", name=sheet["name"], sheetId=i, **{"r:id": f"rId{i}"})
            path = f"worksheets/sheet{i}.xml"
            _sub(rels, "Relationship", Id=f"rId{i}", Type=REL+"/worksheet", Target=path)
            _sub(types, "Override", PartName="/xl/"+path,
                 ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
            z.writestr("xl/"+path, _sheet(sheet["rows"]))
        _sub(book, "calcPr", calcId=0, fullCalcOnLoad=1, forceFullCalc=1)
        _sub(rels, "Relationship", Id=f"rId{len(clean['sheets'])+1}", Type=REL+"/styles", Target="styles.xml")
        for path, data in (("[Content_Types].xml", _xml(types)), ("_rels/.rels", _xml(rootrels)),
                           ("xl/workbook.xml", _xml(book)), ("xl/_rels/workbook.xml.rels", _xml(rels)),
                           ("xl/styles.xml", _styles())):
            z.writestr(path, data)
    data = buf.getvalue()
    _require(len(data) <= MAX_BYTES, "workbook_artifact_limit")
    return WorkbookArtifact("workbook.xlsx", data, sha256(data).hexdigest())
