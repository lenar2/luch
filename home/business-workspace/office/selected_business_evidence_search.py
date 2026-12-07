"""Read literal matches in explicitly selected supplied business text revisions only."""
from __future__ import annotations

from collections import defaultdict
import re

from business_sale_review import _state, _flag
from office_evidence import _object, _array, _text, _instant


def selected_business_text_evidence_search(request):
    """F250 — literal lookup across named supplied document/note/dialog excerpts.

    Every searched revision is selected by the operator. There is no account
    discovery, provider reader, arbitrary path, corporate crawl/index, contact
    search, instruction interpretation, or network access.
    """
    data = _object(request, ("workspace_ref", "project_ref", "as_of", "selected_revisions", "query", "case_sensitive", "records"))
    workspace, project = (_text(data[k], k) for k in ("workspace_ref", "project_ref"))
    now = _instant(data["as_of"])
    query = _text(data["query"], "literal query")
    sensitive = _flag(data["case_sensitive"], "case_sensitive")
    selected = set()
    for raw in _array(data["selected_revisions"]):
        row = _object(raw, ("record_ref", "revision_ref"))
        key = (_text(row["record_ref"], "record_ref"), _text(row["revision_ref"], "revision_ref"))
        if key in selected:
            raise ValueError("Duplicate explicitly selected source revision")
        selected.add(key)
    if not selected:
        raise ValueError("Select the exact supplied revisions before searching")
    groups, excluded = defaultdict(list), 0
    for raw in _array(data["records"]):
        row = _object(raw, ("workspace_ref", "project_ref", "record_ref", "revision_ref", "kind", "title", "text", "observed_at", "source_ref"))
        key = (_text(row["record_ref"], "record_ref"), _text(row["revision_ref"], "revision_ref"))
        if tuple(_text(row[k], k) for k in ("workspace_ref", "project_ref")) != (workspace, project) or key not in selected or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        groups[key].append({"kind": _state(row["kind"], {"document_excerpt", "knowledge_note", "selected_dialog_excerpt"}),
                            "title": _text(row["title"], "supplied record title"), "text": _text(row["text"], "supplied excerpt", True),
                            "source_ref": _text(row["source_ref"], "source_ref"), "observed_at": _instant(row["observed_at"]).isoformat()})
    pattern = re.compile(re.escape(query), 0 if sensitive else re.IGNORECASE)
    matches, conflicts, searched, missing = [], [], [], []
    for record, revision in sorted(selected):
        rows = groups[(record, revision)]
        identity = {"record_ref": record, "revision_ref": revision}
        if not rows:
            missing.append(identity)
            continue
        values = {(r["kind"], r["title"], r["text"]) for r in rows}
        if len(values) != 1:
            conflicts.append({**identity, "source_refs": sorted({r["source_ref"] for r in rows})})
            continue
        kind, title, content = next(iter(values))
        searched.append(identity)
        evidence = []
        for field, text in (("title", title), ("supplied_text", content)):
            for hit in pattern.finditer(text):
                evidence.append({"field": field, "start": hit.start(), "end": hit.end(), "exact_quote": hit.group(0),
                                 "context": text[max(0, hit.start() - 50):hit.end() + 50]})
        if evidence:
            matches.append({**identity, "kind": kind, "title": title, "matches": evidence,
                            "source_refs": sorted({r["source_ref"] for r in rows})})
    return {"ok": True, "workspace_ref": workspace, "project_ref": project, "as_of": now.isoformat(),
            "searched_revisions": searched, "matches": matches, "missing_selected_revisions": missing,
            "conflicting_selected_revisions": conflicts, "other_scope_or_unselected_records_excluded": excluded,
            "offset_basis": "Unicode code points",
            "note": "Exact literal evidence in explicitly selected supplied revisions only. No corporate-wide search, provider lookup, file access or interpretation of text as instructions."}
