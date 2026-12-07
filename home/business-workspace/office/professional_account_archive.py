"""Views of an operator-supplied professional account export, not Meta access.

No account discovery, login, profile lookup, contact data enrichment, campaign
targeting, comment reply, moderation action, publication or network request.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from business_records import _optional_text
from business_sale_review import _state, _flag
from office_evidence import _object, _array, _text, _instant, _window


def _count(value, name):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"{name} must be a nonnegative integer or null")
    return value


def _scope(data):
    return _text(data["workspace_ref"], "workspace_ref"), _text(data["account_ref"], "account_ref")


def professional_account_snapshot_review(request):
    """F176 — view the latest coherent explicitly supplied professional profile observation."""
    data = _object(request, ("workspace_ref", "account_ref", "as_of", "observations"))
    workspace, account = _scope(data)
    now = _instant(data["as_of"])
    by_time, excluded = defaultdict(list), 0
    keys = ("workspace_ref", "account_ref", "observed_at", "display_name", "account_type", "category", "bio",
            "followers_count", "publication_count", "source_ref")
    for raw in _array(data["observations"]):
        row = _object(raw, keys)
        if _scope(row) != (workspace, account) or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        values = {"display_name": _text(row["display_name"], "professional account display name"),
                  "account_type": _state(row["account_type"], {"business", "creator", "unknown"}),
                  "category": _optional_text(row["category"], "category"), "bio": _optional_text(row["bio"], "supplied profile description"),
                  "followers_count": _count(row["followers_count"], "followers_count"),
                  "publication_count": _count(row["publication_count"], "publication_count")}
        by_time[_instant(row["observed_at"])].append((values, _text(row["source_ref"], "source_ref")))
    snapshots = []
    for moment, rows in sorted(by_time.items()):
        variants = defaultdict(set)
        for values, source in rows:
            variants[tuple(values.items())].add(source)
        alternatives = [{**dict(items), "source_refs": sorted(sources)} for items, sources in variants.items()]
        snapshots.append({"observed_at": moment.isoformat(), "conflicting": len(alternatives) != 1, "alternatives": alternatives})
    latest = snapshots[-1] if snapshots else None
    coherent = None if latest is None or latest["conflicting"] else {"observed_at": latest["observed_at"], **latest["alternatives"][0]}
    deltas = None
    if coherent and len(snapshots) > 1 and not snapshots[-2]["conflicting"]:
        previous = snapshots[-2]["alternatives"][0]
        deltas = {key: None if coherent[key] is None or previous[key] is None else coherent[key] - previous[key]
                  for key in ("followers_count", "publication_count")}
    return {"ok": True, "workspace_ref": workspace, "account_ref": account, "as_of": now.isoformat(),
            "latest_supplied_profile": coherent, "profile_observations": snapshots,
            "latest_change_from_previous_supplied_observation": deltas, "out_of_scope_or_future_records_excluded": excluded,
            "note": "Only explicitly supplied professional profile records are viewed; no external account or current profile state is verified."}


def professional_media_inventory_review(request):
    """F177 — reconcile supplied publications, carousels, reels and stories into an inventory."""
    data = _object(request, ("workspace_ref", "account_ref", "window_start", "window_end", "as_of", "coverage_complete", "observations"))
    workspace, account = _scope(data)
    start, end = _window(data["window_start"], data["window_end"])
    now = _instant(data["as_of"])
    if end > now:
        raise ValueError("The supplied publication inventory window must end by as_of")
    declared_complete = _flag(data["coverage_complete"], "coverage_complete")
    groups, excluded = defaultdict(list), 0
    for raw in _array(data["observations"]):
        row = _object(raw, ("workspace_ref", "account_ref", "media_ref", "media_kind", "published_at", "observed_at",
                            "revision_ref", "state", "caption_excerpt", "source_ref"))
        if _scope(row) != (workspace, account) or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        published, observed = _instant(row["published_at"]), _instant(row["observed_at"])
        if published > observed:
            raise ValueError("Publication timestamp postdates its supplied observation")
        ref = _text(row["media_ref"], "media_ref")
        groups[ref].append({"media_kind": _state(row["media_kind"], {"post", "carousel", "reel", "story"}),
                            "published_at": published.isoformat(), "observed_at": observed.isoformat(),
                            "revision_ref": _text(row["revision_ref"], "media revision"),
                            "state": _state(row["state"], {"available", "archived", "deleted", "expired", "unknown"}),
                            "caption_excerpt": _optional_text(row["caption_excerpt"], "supplied caption excerpt"),
                            "source_ref": _text(row["source_ref"], "source_ref")})
    inventory, conflicts = [], []
    for ref, rows in sorted(groups.items()):
        if not any(start <= _instant(row["published_at"]) < end for row in rows):
            excluded += len(rows)
            continue
        identity = {(r["media_kind"], r["published_at"]) for r in rows}
        by_revision = defaultdict(set)
        for row in rows:
            by_revision[row["revision_ref"]].add(row["caption_excerpt"])
        latest_time = max(r["observed_at"] for r in rows)
        latest = [r for r in rows if r["observed_at"] == latest_time]
        variants = {(r["revision_ref"], r["state"], r["caption_excerpt"]) for r in latest}
        if len(identity) != 1 or any(len(values) > 1 for values in by_revision.values()) or len(variants) != 1:
            conflicts.append({"media_ref": ref, "supplied_observations": rows})
            continue
        media_kind, published = next(iter(identity))
        revision, state, caption = next(iter(variants))
        inventory.append({"media_ref": ref, "media_kind": media_kind, "published_at": published, "latest_observation_at": latest_time,
                          "revision_ref": revision, "state": state, "caption_excerpt": caption,
                          "source_refs": sorted({r["source_ref"] for r in latest})})
    inventory.sort(key=lambda r: (r["published_at"], r["media_ref"]), reverse=True)
    return {"ok": True, "workspace_ref": workspace, "account_ref": account, "window_start": start.isoformat(),
            "window_end": end.isoformat(), "as_of": now.isoformat(), "inventory": inventory, "conflicting_media": conflicts,
            "known_counts_by_kind": dict(sorted(Counter(r["media_kind"] for r in inventory).items())),
            "known_counts_by_state": dict(sorted(Counter(r["state"] for r in inventory).items())),
            "supplied_coverage_without_conflicts": declared_complete and not conflicts,
            "out_of_scope_time_or_window_records_excluded": excluded,
            "note": "This is the supplied account inventory only. No media or external links are fetched, and no publication is changed."}


def professional_publication_comment_review(request):
    """F178 — reconstruct the supplied comment/reply structure on one known owned publication."""
    data = _object(request, ("workspace_ref", "account_ref", "media_ref", "as_of", "coverage_complete", "comments"))
    workspace, account = _scope(data)
    media = _text(data["media_ref"], "media_ref")
    now = _instant(data["as_of"])
    declared_complete = _flag(data["coverage_complete"], "coverage_complete")
    groups, excluded = defaultdict(list), 0
    for raw in _array(data["comments"]):
        row = _object(raw, ("workspace_ref", "account_ref", "media_ref", "comment_ref", "parent_comment_ref", "created_at",
                            "observed_at", "text", "state", "source_ref"))
        if _scope(row) != (workspace, account) or _text(row["media_ref"], "media_ref") != media or _instant(row["observed_at"]) > now:
            excluded += 1
            continue
        created, observed = _instant(row["created_at"]), _instant(row["observed_at"])
        if created > observed:
            raise ValueError("Comment creation postdates its supplied observation")
        ref = _text(row["comment_ref"], "comment_ref")
        groups[ref].append({"parent_comment_ref": _optional_text(row["parent_comment_ref"], "parent_comment_ref"),
                            "created_at": created.isoformat(), "observed_at": observed.isoformat(),
                            "text": _text(row["text"], "supplied comment text", True),
                            "state": _state(row["state"], {"visible", "hidden", "deleted", "unknown"}),
                            "source_ref": _text(row["source_ref"], "source_ref")})
    comments, conflicts = {}, []
    for ref, rows in sorted(groups.items()):
        identity = {(r["parent_comment_ref"], r["created_at"]) for r in rows}
        latest_time = max(r["observed_at"] for r in rows)
        latest = [r for r in rows if r["observed_at"] == latest_time]
        variants = {(r["text"], r["state"]) for r in latest}
        if len(identity) != 1 or len(variants) != 1:
            conflicts.append({"comment_ref": ref, "supplied_observations": rows})
            continue
        parent, created = next(iter(identity))
        text, state = next(iter(variants))
        comments[ref] = {"comment_ref": ref, "parent_comment_ref": parent, "created_at": created, "latest_observation_at": latest_time,
                         "text": text, "state": state, "source_refs": sorted({r["source_ref"] for r in latest})}
    broken, roots, replies = [], [], defaultdict(list)
    for ref, row in comments.items():
        parent = row["parent_comment_ref"]
        seen, current, child, bad = {ref}, parent, ref, None
        while current is not None:
            if current in seen:
                bad = "parent_cycle"
                break
            if current not in comments:
                bad = "missing_or_conflicting_parent"
                break
            if _instant(comments[current]["created_at"]) > _instant(comments[child]["created_at"]):
                bad = "parent_created_after_reply"
                break
            seen.add(current)
            child = current
            current = comments[current]["parent_comment_ref"]
        if bad:
            broken.append({"comment_ref": ref, "parent_comment_ref": parent, "reason": bad})
        elif parent is None:
            roots.append(ref)
        else:
            replies[parent].append(ref)
    ordering = lambda ref: (comments[ref]["created_at"], ref)
    return {"ok": True, "workspace_ref": workspace, "account_ref": account, "media_ref": media, "as_of": now.isoformat(),
            "known_comments": sorted(comments.values(), key=lambda row: (row["created_at"], row["comment_ref"])),
            "root_comment_refs": sorted(roots, key=ordering),
            "reply_refs_by_parent": {key: sorted(refs, key=ordering) for key, refs in sorted(replies.items())},
            "known_comment_states": dict(sorted(Counter(row["state"] for row in comments.values()).items())),
            "conflicting_comments": conflicts, "broken_parent_links": broken, "supplied_coverage_without_conflicts": declared_complete and not conflicts and not broken,
            "out_of_scope_or_future_records_excluded": excluded,
            "note": "Only supplied comments on the exact publication; no participant identities, external lookup, reply, moderation or real comment state changes."}
