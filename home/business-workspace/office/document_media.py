"""Local document/visual/subtitle outputs from explicitly supplied business data.

No external images, links, provider calls, transcription or media publication.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
import re
from typing import NamedTuple

from document_docx import normalize_document


class Artifact(NamedTuple):
    data: bytes
    sha256: str


def _artifact(data, payload, extension):
    return data, Artifact(payload, sha256(payload).hexdigest()), extension


def _safe_text(value, *, blank=False):
    if not isinstance(value, str) or (not blank and not value.strip()):
        raise ValueError("Expected text")
    if any((ord(ch) < 32 and ch not in "\r\n\t") or 0xD800 <= ord(ch) <= 0xDFFF
           or ord(ch) in (0xFFFE, 0xFFFF) for ch in value):
        raise ValueError("Unsupported text character")
    return value


def _pdf_unicode_font():
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError as error:
        raise ValueError("PDF export requires the optional local ReportLab dependency") from error

    # Fixed trusted system font candidates; no caller-supplied path or font download.
    font = "LUCHOfflineSans"
    if font not in pdfmetrics.getRegisteredFontNames():
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans.ttf",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "C:/Windows/Fonts/arial.ttf",
        )
        for path in candidates:
            if Path(path).is_file():
                try:
                    pdfmetrics.registerFont(TTFont(font, path))
                    break
                except Exception:
                    continue
        if font not in pdfmetrics.getRegisteredFontNames():
            raise ValueError("A trusted local Unicode TrueType font is required for PDF export")
    return font


def pdf_document_export(request):
    """F248 — create a Unicode PDF from the retained typed business document."""
    clean = normalize_document(request)
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, LongTable, TableStyle
        from reportlab.platypus.doctemplate import LayoutError
    except ImportError as error:
        raise ValueError("PDF export requires the optional local ReportLab dependency") from error
    font = _pdf_unicode_font()

    palette = colors.HexColor("#143C43")
    body = ParagraphStyle("LUCHBody", fontName=font, fontSize=11, leading=16,
                          textColor=palette, spaceAfter=8)
    title = ParagraphStyle("LUCHTitle", fontName=font, fontSize=24, leading=30,
                           textColor=palette, spaceAfter=16, keepWithNext=True)
    headings = {
        level: ParagraphStyle("LUCHHeading" + str(level), fontName=font,
                              fontSize=size, leading=size + 5, textColor=palette,
                              spaceBefore=12, spaceAfter=8, keepWithNext=True)
        for level, size in ((1, 17), (2, 14), (3, 12))
    }

    def paragraph(value, style):
        # Escaped text only; the fixed line-break tags are authored here.
        value = escape(value.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    "), quote=True)
        return Paragraph(value.replace("\n", "<br/>") or "&#160;", style)

    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, leftMargin=48, rightMargin=48,
                            topMargin=46, bottomMargin=46, title=clean["title"] or "LUCH document")
    story = []
    if clean["title"]:
        story.append(paragraph(clean["title"], title))
    for block in clean["blocks"]:
        if block["kind"] == "paragraph":
            story.append(paragraph(block["text"], body))
        elif block["kind"] == "heading":
            story.append(paragraph(block["text"], headings[block["level"]]))
        else:
            rows = [[paragraph(value, body) for value in row] for row in block["rows"]]
            table = LongTable(rows, colWidths=[doc.width / len(rows[0])] * len(rows[0]), splitByRow=1)
            table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C8DEDA")),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#F3F7F5")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]))
            story.append(table)
    try:
        doc.build(story)
    except LayoutError as error:
        raise ValueError("A document block is too tall for the PDF page; split it in the typed source") from error
    payload = stream.getvalue()
    if len(payload) > 4 * 1024 * 1024:
        raise ValueError("Generated PDF exceeds the local artifact byte budget")
    return _artifact(clean, payload, "pdf")


def pdf_fillable_form_export(request):
    """F248 — create new interactive PDF text fields from an explicit local form definition."""
    if type(request) is not dict or set(request) != {"title", "fields"}:
        raise ValueError("Expected a title and an explicit field list")
    title = _safe_text(request["title"])
    fields = request["fields"]
    if not isinstance(fields, list) or not 1 <= len(fields) <= 100:
        raise ValueError("Supply 1–100 editable text fields")
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfgen import canvas
    except ImportError as error:
        raise ValueError("PDF export requires the optional local ReportLab dependency") from error
    font = _pdf_unicode_font()
    width, height = A4
    usable = width - 96
    if any(ch in title for ch in "\r\n\t") or pdfmetrics.stringWidth(title, font, 20) > usable:
        raise ValueError("Use a single-line title fitting the page width")
    clean, names = {"title": title, "fields": []}, set()
    for row in fields:
        if type(row) is not dict or set(row) != {"name", "label", "value", "max_length"}:
            raise ValueError("Each field requires name, label, value and max_length")
        name, maximum = row["name"], row["max_length"]
        label = _safe_text(row["label"])
        value = _safe_text(row["value"], blank=True)
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name)
                or name in names):
            raise ValueError("Use unique simple field identifiers")
        if type(maximum) is not int or not 1 <= maximum <= 256 or len(value) > maximum:
            raise ValueError("Invalid editable field length")
        # ReportLab's standard AcroForm Helvetica appearance does not use embedded
        # Unicode fonts. Labels use the Unicode font; initial values use printable ASCII.
        if any(not 32 <= ord(ch) <= 126 for ch in value):
            raise ValueError("Initial field values must be printable ASCII in this form writer; labels support Unicode")
        if any(ch in label for ch in "\r\n\t") or pdfmetrics.stringWidth(label, font, 11) > usable:
            raise ValueError("Use single-line field labels fitting the page width")
        names.add(name)
        clean["fields"].append({"name": name, "label": label, "value": value, "max_length": maximum})

    stream = BytesIO()
    pdf = canvas.Canvas(stream, pagesize=A4, pageCompression=1)
    pdf.setTitle(title)
    ink = colors.HexColor("#143C43")
    border = colors.HexColor("#77A6AA")
    background = colors.HexColor("#F3F7F5")

    def page_header(number):
        pdf.setFont(font, 20)
        pdf.setFillColor(ink)
        pdf.drawString(48, height - 58, title)
        pdf.setFont(font, 9)
        pdf.drawRightString(width - 48, 36, str(number))

    page, y = 1, height - 105
    page_header(page)
    for field in clean["fields"]:
        if y - 28 < 74:
            pdf.showPage()
            page += 1
            y = height - 105
            page_header(page)
        pdf.setFillColor(ink)
        pdf.setFont(font, 11)
        pdf.drawString(48, y + 7, field["label"])
        pdf.acroForm.textfield(name=field["name"], tooltip=field["label"],
                               value=field["value"], maxlen=field["max_length"],
                               x=48, y=y - 24, width=usable, height=26,
                               borderColor=border, fillColor=background, textColor=ink,
                               fontName="Helvetica", fontSize=11, borderWidth=1,
                               annotationFlags="print", fieldFlags="", forceBorder=True)
        y -= 57
    pdf.save()
    payload = stream.getvalue()
    return _artifact(clean, payload, "pdf")


def business_bar_chart(request):
    """F225 — editable static SVG of explicit business values, no external assets."""
    if set(request) != {"title", "unit", "series"} or not isinstance(request["series"], list):
        raise ValueError("Expected title, unit and series")
    title = _safe_text(request["title"])
    unit = _safe_text(request["unit"], blank=True)
    if len(title) > 64 or len(unit) > 20 or not 1 <= len(request["series"]) <= 12:
        raise ValueError("Supply a short title, unit and 1–12 values")
    rows = []
    seen = set()
    for entry in request["series"]:
        if type(entry) is not dict or set(entry) != {"label", "value", "source_ref"}:
            raise ValueError("Each observation requires label, value and source_ref")
        label = _safe_text(entry["label"])
        source = _safe_text(entry["source_ref"])
        raw = entry["value"]
        if label in seen or len(label) > 40 or not isinstance(raw, (str, int, float)) or isinstance(raw, bool):
            raise ValueError("Unique labels and decimal values required")
        if len(str(raw)) > 32:
            raise ValueError("Use a concise decimal representation")
        try:
            number = Decimal(str(raw))
        except InvalidOperation as error:
            raise ValueError("Invalid decimal amount") from error
        if not number.is_finite():
            raise ValueError("Values must be finite")
        seen.add(label)
        rows.append((label, number, source))

    with localcontext() as context:
        context.prec = 48
        low = min(Decimal(0), *(n for _, n, _ in rows))
        high = max(Decimal(0), *(n for _, n, _ in rows))
        span = high - low or Decimal(1)
        x = lambda n: 300 + 450 * float((n - low) / span)
        zero = x(Decimal(0))
        height = 125 + 50 * len(rows)
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="{height}" viewBox="0 0 1040 {height}">',
            f'<rect width="1040" height="{height}" rx="24" fill="#F3F7F5"/>',
            f'<text x="32" y="46" font-family="sans-serif" font-size="26" fill="#143C43">{escape(title)}</text>',
            f'<text x="32" y="75" font-family="sans-serif" font-size="16" fill="#286E70">{escape(unit)}</text>',
            f'<line x1="{zero:.2f}" x2="{zero:.2f}" y1="94" y2="{height-18}" stroke="#77A6AA" stroke-width="1"/>'
        ]
        for i, (label, number, _) in enumerate(rows):
            top = 100 + i * 50
            position = x(number)
            color = "#286E70" if number >= 0 else "#BA7659"
            parts.append(f'<text x="32" y="{top+20}" font-family="sans-serif" font-size="16" fill="#143C43">{escape(label)}</text>')
            parts.append(f'<rect x="{min(zero, position):.2f}" y="{top}" width="{abs(position-zero):.2f}" height="28" rx="4" fill="{color}"/>')
            parts.append(f'<text x="765" y="{top+20}" font-family="sans-serif" font-size="16" fill="#143C43">{escape(str(number))}</text>')
        parts.append("</svg>")
    return _artifact(request, "".join(parts).encode("utf-8"), "svg")


def _cue_time(ms, separator):
    hours, remainder = divmod(ms, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{millis:03}"


def subtitle_file_export(request):
    """F227 — editable SRT/WebVTT from supplied human transcript cues only."""
    if set(request) != {"format", "cues"} or request["format"] not in {"srt", "vtt"}:
        raise ValueError("Expected format (srt or vtt) and cues")
    cues = request["cues"]
    if not isinstance(cues, list) or not cues:
        raise ValueError("Supply at least one caption cue")
    extension = request["format"]
    sep = "," if extension == "srt" else "."
    out = ["WEBVTT", ""] if extension == "vtt" else []
    previous_start = -1
    for i, row in enumerate(cues, 1):
        if type(row) is not dict or set(row) != {"start_ms", "end_ms", "text"}:
            raise ValueError("Each cue requires start_ms, end_ms and text")
        start, end = row["start_ms"], row["end_ms"]
        if type(start) is not int or type(end) is not int or start < 0 or end <= start or start < previous_start:
            raise ValueError("Cue timestamps must be ordered integer milliseconds")
        previous_start = start
        text = _safe_text(row["text"]).replace("\r\n", "\n").replace("\r", "\n")
        if any(not line.strip() for line in text.split("\n")):
            raise ValueError("Blank lines inside a cue are not supported; use separate cues")
        if extension == "srt":
            out.append(str(i))
        out.extend([_cue_time(start, sep) + " --> " + _cue_time(end, sep), escape(text, quote=False), ""])
    payload = ("\n".join(out) + "\n").encode("utf-8")
    return _artifact(request, payload, extension)
