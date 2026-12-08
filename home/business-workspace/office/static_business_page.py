"""A self-contained local informational page from explicit business-owned content.

No forms, credentials, scripts, external resources, redirect, hosting or publication.
"""
from __future__ import annotations

from html import escape

from document_media import _artifact, _safe_text
from office_evidence import _object, _array


_STYLE = """
:root{color-scheme:light;--ink:#143c43;--muted:#557176;--line:#d5e2e0;--accent:#286e70;--paper:#f8faf8}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;line-height:1.55}
.shell{width:min(calc(100% - 40px),980px);margin-inline:auto}header{padding:24px 0;border-bottom:1px solid var(--line);font-size:18px;font-weight:650;letter-spacing:-.02em}
.hero{padding:clamp(52px,10vw,112px) 0 42px;max-width:760px}h1{font-size:clamp(36px,6.8vw,66px);line-height:1.08;letter-spacing:-.045em;margin:0 0 24px;overflow-wrap:anywhere}
.intro{font-size:clamp(17px,2.2vw,22px);color:var(--muted);max-width:690px;margin:0;white-space:pre-line;overflow-wrap:anywhere}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:16px;margin:12px 0 50px;padding:0;list-style:none}
.fact{background:#fff;border:1px solid var(--line);border-radius:16px;padding:22px;overflow-wrap:anywhere}.fact strong{display:block;color:var(--accent);font-size:24px;letter-spacing:-.02em}.fact span{color:var(--muted);font-size:14px}
.section{padding:28px 0;border-top:1px solid var(--line);max-width:780px}h2{font-size:clamp(22px,3vw,32px);line-height:1.2;letter-spacing:-.02em;margin:0 0 14px;overflow-wrap:anywhere}
.section p{font-size:17px;margin:0;color:var(--muted);white-space:pre-line;overflow-wrap:anywhere}.faq{margin-top:24px}.faq h3{margin:0 0 8px;font-size:18px;overflow-wrap:anywhere}.faq p{margin-bottom:20px}
footer{margin-top:40px;padding:24px 0 40px;border-top:1px solid var(--line);font-size:14px;color:var(--muted)}
@media print{body{background:white}.shell{width:100%;margin:0}.hero{padding:24px 0}.section,.fact{break-inside:avoid}footer{margin-top:20px}}
"""


def _short(value, maximum):
    value = _safe_text(value)
    if len(value) > maximum:
        raise ValueError("Supplied page text exceeds the supported field size")
    return value


def business_information_page_export(request):
    """F244 — produce actual standalone HTML for an owner's informational page."""
    data = _object(request, ("locale", "business_name", "title", "intro", "facts", "sections", "faq"))
    locale = data["locale"]
    if locale not in {"en", "ru"}:
        raise ValueError("Use en or ru locale")
    clean = {"locale": locale, "business_name": _short(data["business_name"], 100),
             "title": _short(data["title"], 140), "intro": _short(data["intro"], 1600),
             "facts": [], "sections": [], "faq": []}
    if len(_array(data["facts"])) > 12 or not 1 <= len(_array(data["sections"])) <= 12 or len(_array(data["faq"])) > 12:
        raise ValueError("Supply 1–12 informational sections and at most 12 facts/FAQ items")
    for raw in data["facts"]:
        row = _object(raw, ("label", "value"))
        clean["facts"].append({"label": _short(row["label"], 80), "value": _short(row["value"], 100)})
    for raw in data["sections"]:
        row = _object(raw, ("heading", "body"))
        clean["sections"].append({"heading": _short(row["heading"], 140), "body": _short(row["body"], 4000)})
    for raw in data["faq"]:
        row = _object(raw, ("question", "answer"))
        clean["faq"].append({"question": _short(row["question"], 200), "answer": _short(row["answer"], 1600)})

    esc = lambda text: escape(text, quote=True)
    parts = ['<!doctype html>', f'<html lang="{locale}"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             f'<title>{esc(clean["title"])} — {esc(clean["business_name"])}</title>',
             f'<style>{_STYLE}</style></head><body><div class="shell">',
             f'<header>{esc(clean["business_name"])}</header><main>',
             f'<div class="hero"><h1>{esc(clean["title"])}</h1><p class="intro">{esc(clean["intro"])}</p></div>']
    if clean["facts"]:
        parts.append('<ul class="facts">')
        for fact in clean["facts"]:
            parts.append(f'<li class="fact"><strong>{esc(fact["value"])}</strong><span>{esc(fact["label"])}</span></li>')
        parts.append('</ul>')
    for section in clean["sections"]:
        parts.append(f'<section class="section"><h2>{esc(section["heading"])}</h2><p>{esc(section["body"])}</p></section>')
    if clean["faq"]:
        heading = "Ответы на вопросы" if locale == "ru" else "Frequently asked questions"
        parts.append(f'<section class="section"><h2>{heading}</h2><div class="faq">')
        for item in clean["faq"]:
            parts.append(f'<h3>{esc(item["question"])}</h3><p>{esc(item["answer"])}</p>')
        parts.append('</div></section>')
    parts.append(f'</main><footer>{esc(clean["business_name"])}</footer></div></body></html>')
    return _artifact(clean, "\n".join(parts).encode("utf-8"), "html")
