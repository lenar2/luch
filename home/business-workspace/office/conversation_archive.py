"""Read and edit explicitly supplied conversation exports, never an Inbox provider.

No account/contact lookup, remote message retrieval, search across identities,
delivery, scheduling, style model, voice recognition or permission mutation.
"""
from __future__ import annotations

from collections import defaultdict, Counter
import json
import re

from business_records import _revision, _optional_text
from business_sale_review import _state, _flag
from document_media import _artifact
from office_evidence import _object, _array, _text, _instant


SCHEMA = "luch.local-conversation-archive.v1"


def _key(row):
    return row["channel_ref"], row["thread_ref"]


def _unread(value):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError("unread_count must be a nonnegative integer or null")
    return value


def _thread(raw):
    row = _object(raw, ("channel_ref", "thread_ref", "title", "state", "category_ref", "priority", "unread_count",
                        "history_coverage", "history_observed_at", "source_ref", "metadata_source_ref"))
    return {"channel_ref": _text(row["channel_ref"], "channel_ref"), "thread_ref": _text(row["thread_ref"], "thread_ref"),
            "title": _text(row["title"], "thread title"), "state": _state(row["state"], {"open", "waiting", "resolved", "closed"}),
            "category_ref": _optional_text(row["category_ref"], "category_ref"),
            "priority": _state(row["priority"], {"normal", "high", "urgent", "unspecified"}), "unread_count": _unread(row["unread_count"]),
            "history_coverage": _state(row["history_coverage"], {"complete_supplied_export", "partial_supplied_export", "unknown"}),
            "history_observed_at": _instant(row["history_observed_at"]).isoformat(),
            "source_ref": _text(row["source_ref"], "thread export source_ref"),
            "metadata_source_ref": _text(row["metadata_source_ref"], "metadata_source_ref")}


def _message(raw):
    row = _object(raw, ("channel_ref", "thread_ref", "message_ref", "revision_ref", "sent_at", "direction", "text", "source_ref"))
    return {"channel_ref": _text(row["channel_ref"], "channel_ref"), "thread_ref": _text(row["thread_ref"], "thread_ref"),
            "message_ref": _text(row["message_ref"], "message_ref"), "revision_ref": _text(row["revision_ref"], "message revision_ref"),
            "sent_at": _instant(row["sent_at"]).isoformat(), "direction": _state(row["direction"], {"inbound", "outbound", "system"}),
            "text": _text(row["text"], "supplied message text", True), "source_ref": _text(row["source_ref"], "message source_ref")}


def _draft(raw):
    row = _object(raw, ("channel_ref", "thread_ref", "draft_ref", "version", "text", "input_kind", "input_source_ref",
                        "style_note", "base_message_ref", "base_revision_ref", "edited_at"))
    if type(row["version"]) is not int or row["version"] < 1:
        raise ValueError("Draft version must be a positive integer")
    kind = _state(row["input_kind"], {"typed", "supplied_voice_transcript"})
    source = _optional_text(row["input_source_ref"], "input_source_ref")
    if kind == "supplied_voice_transcript" and source is None:
        raise ValueError("A supplied voice transcript needs its existing source reference")
    base = _optional_text(row["base_message_ref"], "base_message_ref")
    revision = _optional_text(row["base_revision_ref"], "base_revision_ref")
    if (base is None) != (revision is None):
        raise ValueError("A draft reply base must identify both message and revision")
    return {"channel_ref": _text(row["channel_ref"], "channel_ref"), "thread_ref": _text(row["thread_ref"], "thread_ref"),
            "draft_ref": _text(row["draft_ref"], "draft_ref"), "version": row["version"],
            "text": _text(row["text"], "explicit draft text"), "input_kind": kind, "input_source_ref": source,
            "style_note": _optional_text(row["style_note"], "operator style note"),
            "base_message_ref": base, "base_revision_ref": revision, "edited_at": _instant(row["edited_at"]).isoformat()}


def _message_groups(messages):
    grouped = defaultdict(list)
    for row in messages:
        grouped[(_key(row), row["message_ref"], row["revision_ref"])].append(row)
    known, conflicts = [], []
    for (thread, message, revision), rows in grouped.items():
        signatures = {(r["sent_at"], r["direction"], r["text"]) for r in rows}
        refs = {"channel_ref": thread[0], "thread_ref": thread[1], "message_ref": message, "revision_ref": revision}
        if len(signatures) != 1:
            conflicts.append({**refs, "observations": rows})
            continue
        instant, direction, text = next(iter(signatures))
        known.append({**refs, "sent_at": instant, "direction": direction, "text": text,
                      "source_refs": sorted({r["source_ref"] for r in rows})})
    return known, conflicts


def _archive(raw):
    row = _object(raw, ("schema", "workspace_ref", "revision", "threads", "messages", "draft_versions"))
    if row["schema"] != SCHEMA:
        raise ValueError("Expected an explicitly supplied local conversation archive")
    result = {"schema": SCHEMA, "workspace_ref": _text(row["workspace_ref"], "workspace_ref"), "revision": _revision(row["revision"]),
              "threads": [_thread(t) for t in _array(row["threads"])],
              "messages": [_message(m) for m in _array(row["messages"])],
              "draft_versions": [_draft(d) for d in _array(row["draft_versions"])]}
    threads = {_key(t): t for t in result["threads"]}
    if len(threads) != len(result["threads"]):
        raise ValueError("Duplicate exact channel/thread in supplied archive")
    for message in result["messages"]:
        if _key(message) not in threads or _instant(message["sent_at"]) > _instant(threads[_key(message)]["history_observed_at"]):
            raise ValueError("Message references an absent thread or postdates the supplied history observation")
    # Historical draft references remain readable even if later supplied
    # observations disagree about their base revision.
    bases = {(_key(m), m["message_ref"], m["revision_ref"]) for m in result["messages"]}
    drafts = defaultdict(list)
    for draft in result["draft_versions"]:
        if _key(draft) not in threads:
            raise ValueError("Draft references an absent thread")
        if draft["base_message_ref"] is not None and (_key(draft), draft["base_message_ref"], draft["base_revision_ref"]) not in bases:
            raise ValueError("Draft base message revision is absent from the supplied archive")
        drafts[draft["draft_ref"]].append(draft)
    for versions in drafts.values():
        ordered = sorted(versions, key=lambda d: d["version"])
        if ([d["version"] for d in ordered] != list(range(1, len(ordered) + 1))
                or len({_key(d) for d in versions}) != 1
                or any(_instant(b["edited_at"]) < _instant(a["edited_at"]) for a, b in zip(ordered, ordered[1:]))):
            raise ValueError("Draft versions must be continuous, chronological and belong to one exact thread")
    return result


def _selected(data, archive):
    key = (_text(data["channel_ref"], "channel_ref"), _text(data["thread_ref"], "thread_ref"))
    thread = next((t for t in archive["threads"] if _key(t) == key), None)
    if thread is None:
        raise ValueError("The exact selected thread was not supplied")
    return thread


def _bound(request, fields):
    data = _object(request, ("archive", "expected_revision") + tuple(fields))
    archive = _archive(data["archive"])
    if _revision(data["expected_revision"]) != archive["revision"]:
        raise ValueError("Expected revision does not match local conversation archive")
    return data, archive


def _export(archive, details):
    archive["revision"] += 1
    clean = _archive(archive)
    payload = (json.dumps(clean, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    return _artifact({"archive": clean, "details": details,
                      "note": "An edited local export only. No provider, draft delivery, read flag, message or thread was changed."}, payload, "json")


def supplied_conversation_index(request):
    """F167 — a unified list of the conversations actually present in supplied exports."""
    data = _object(request, ("archive",))
    archive = _archive(data["archive"])
    messages, conflicts = _message_groups(archive["messages"])
    by_thread, issues = defaultdict(list), Counter(_key(c) for c in conflicts)
    for message in messages:
        by_thread[_key(message)].append(message)
    threads = []
    for thread in archive["threads"]:
        rows = by_thread[_key(thread)]
        threads.append({**thread, "known_message_count": len({m["message_ref"] for m in rows}), "known_revision_count": len(rows),
                        "last_supplied_message_at": max((m["sent_at"] for m in rows), default=None),
                        "conflicting_message_revision_count": issues[_key(thread)]})
    threads.sort(key=lambda t: (t["last_supplied_message_at"] or "", t["channel_ref"], t["thread_ref"]), reverse=True)
    return {"ok": True, "workspace_ref": archive["workspace_ref"], "supplied_threads": threads,
            "supplied_thread_count": len(threads), "conflicting_message_revisions": len(conflicts),
            "note": "Only explicitly supplied exports; this is not a connected-channel inventory or live provider read."}


def supplied_conversation_history(request):
    """F168 — retain and show every known supplied revision of one exact thread."""
    data = _object(request, ("archive", "channel_ref", "thread_ref"))
    archive = _archive(data["archive"])
    thread = _selected(data, archive)
    messages, conflicts = _message_groups(m for m in archive["messages"] if _key(m) == _key(thread))
    messages.sort(key=lambda m: (m["sent_at"], m["message_ref"], m["revision_ref"]))
    return {"ok": True, "workspace_ref": archive["workspace_ref"], "thread": thread, "known_revisions": messages,
            "conflicting_revisions": conflicts, "supplied_coverage_without_conflicts": thread["history_coverage"] == "complete_supplied_export" and not conflicts,
            "note": "Completeness is only the supplied export's declaration, never independent provider coverage."}


def conversation_draft_version_edit(request):
    """F171 — create or append an explicitly edited draft version; no generation or Send."""
    data, archive = _bound(request, ("channel_ref", "thread_ref", "draft_ref", "expected_draft_version", "text", "input_kind",
                                    "input_source_ref", "style_note", "base_message_ref", "base_revision_ref", "edited_at"))
    thread = _selected(data, archive)
    ref = _text(data["draft_ref"], "draft_ref")
    versions = [d for d in archive["draft_versions"] if d["draft_ref"] == ref]
    expected = _revision(data["expected_draft_version"])
    latest = max((d["version"] for d in versions), default=0)
    if latest != expected or any(_key(d) != _key(thread) for d in versions):
        raise ValueError("Draft version or exact thread does not match the supplied archive")
    new = _draft({"channel_ref": thread["channel_ref"], "thread_ref": thread["thread_ref"], "draft_ref": ref,
                  "version": latest + 1, **{k: data[k] for k in ("text", "input_kind", "input_source_ref", "style_note",
                                                                 "base_message_ref", "base_revision_ref", "edited_at")}})
    known, _ = _message_groups(archive["messages"])
    if new["base_message_ref"] is not None and not any(_key(m) == _key(thread)
            and m["message_ref"] == new["base_message_ref"] and m["revision_ref"] == new["base_revision_ref"] for m in known):
        raise ValueError("New draft base must identify an unambiguous supplied message revision")
    archive["draft_versions"].append(new)
    return _export(archive, {"operation": "conversation_draft_version_edit", "new_draft_version": new,
                             "note": "The voice transcript and style note, if any, were supplied. No transcription or style generation."})


def conversation_local_metadata_edit(request):
    """F175 — change status/category/priority/unread metadata in one local export revision."""
    data, archive = _bound(request, ("channel_ref", "thread_ref", "state", "category_ref", "priority", "unread_count", "metadata_source_ref"))
    thread = _selected(data, archive)
    before = dict(thread)
    updated = _thread({**thread, **{k: data[k] for k in ("state", "category_ref", "priority", "unread_count", "metadata_source_ref")}})
    archive["threads"] = [updated if _key(t) == _key(thread) else t for t in archive["threads"]]
    return _export(archive, {"operation": "conversation_local_metadata_edit", "before": before, "after": updated})


def supplied_thread_literal_search(request):
    """F169 — literal text search inside one explicitly selected supplied thread only."""
    data = _object(request, ("archive", "channel_ref", "thread_ref", "query", "case_sensitive"))
    archive = _archive(data["archive"])
    thread = _selected(data, archive)
    query = _text(data["query"], "literal search text")
    sensitive = _flag(data["case_sensitive"], "case_sensitive")
    pattern = re.compile(re.escape(query), 0 if sensitive else re.IGNORECASE)
    known, conflicts = _message_groups(m for m in archive["messages"] if _key(m) == _key(thread))
    matches = []
    for row in sorted(known, key=lambda m: (m["sent_at"], m["message_ref"], m["revision_ref"])):
        hits = [{"start": hit.start(), "end": hit.end(), "exact_quote": hit.group(0),
                 "context": row["text"][max(0, hit.start() - 50):hit.end() + 50]} for hit in pattern.finditer(row["text"])]
        if hits:
            matches.append({"message_ref": row["message_ref"], "revision_ref": row["revision_ref"], "sent_at": row["sent_at"],
                            "source_refs": row["source_refs"], "matches": hits})
    return {"ok": True, "workspace_ref": archive["workspace_ref"], "channel_ref": thread["channel_ref"], "thread_ref": thread["thread_ref"],
            "history_coverage": thread["history_coverage"], "matches": matches, "offset_basis": "Unicode code points",
            "conflicting_revisions_not_searched": [{"message_ref": c["message_ref"], "revision_ref": c["revision_ref"]} for c in conflicts],
            "note": "Literal search of one supplied thread. No identity/contact search, remote history retrieval or provider query."}


def supplied_thread_inbound_delta(request):
    """F170 — compare two supplied observations to distinguish new inbound messages and edits."""
    data = _object(request, ("baseline_archive", "current_archive", "channel_ref", "thread_ref"))
    baseline, current = _archive(data["baseline_archive"]), _archive(data["current_archive"])
    if baseline["workspace_ref"] != current["workspace_ref"]:
        raise ValueError("Compare archives of the same explicitly named workspace")
    old_thread, new_thread = _selected(data, baseline), _selected(data, current)
    cutoff = _instant(old_thread["history_observed_at"])
    if _instant(new_thread["history_observed_at"]) <= cutoff:
        raise ValueError("Current supplied history observation must follow the baseline")
    old, old_conflicts = _message_groups(m for m in baseline["messages"] if _key(m) == _key(old_thread))
    new, new_conflicts = _message_groups(m for m in current["messages"] if _key(m) == _key(new_thread))
    old_ids = {m["message_ref"] for m in old} | {m["message_ref"] for m in old_conflicts}
    bad_ids = {m["message_ref"] for m in old_conflicts + new_conflicts}
    key = lambda m: (m["message_ref"], m["revision_ref"])
    old_map, new_map = {key(m): m for m in old}, {key(m): m for m in new}
    new_inbound, new_revisions, historical_observations, changed_same_revision = [], [], [], []
    for row in sorted(new, key=lambda m: (m["sent_at"], m["message_ref"], m["revision_ref"])):
        if row["message_ref"] in bad_ids:
            continue
        previous = old_map.get(key(row))
        if previous is not None:
            if ("inbound" in {previous["direction"], row["direction"]}
                    and any(previous[field] != row[field] for field in ("text", "direction", "sent_at"))):
                changed_same_revision.append({"baseline": previous, "current": row})
            continue
        if row["direction"] != "inbound":
            continue
        if row["message_ref"] in old_ids:
            new_revisions.append(row)
        elif _instant(row["sent_at"]) > cutoff:
            new_inbound.append(row)
        else:
            historical_observations.append(row)
    missing = [{"message_ref": m["message_ref"], "revision_ref": m["revision_ref"]} for m in old
               if key(m) not in new_map and m["direction"] == "inbound"]
    return {"ok": True, "workspace_ref": current["workspace_ref"], "channel_ref": new_thread["channel_ref"], "thread_ref": new_thread["thread_ref"],
            "baseline_observed_at": old_thread["history_observed_at"], "current_observed_at": new_thread["history_observed_at"],
            "new_inbound_after_baseline": new_inbound, "new_inbound_message_count": len({m["message_ref"] for m in new_inbound}),
            "new_known_revisions_of_previous_messages": new_revisions,
            "older_newly_supplied_observations": historical_observations, "same_revision_conflicts": changed_same_revision,
            "baseline_revisions_not_present_in_current_export": missing, "conflicting_message_refs": sorted(bad_ids),
            "note": "Manual comparison of two supplied exports. No live receiving, polling, subscription, deletion inference or notification."}
