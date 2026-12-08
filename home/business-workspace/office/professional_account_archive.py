"""Views of an operator-supplied professional account export, not Meta access.

No account discovery, login, profile lookup, contact data enrichment, campaign
targeting, comment reply, moderation action, publication or network request.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json

from business_records import _optional_text
from business_sale_review import _state, _flag
from document_docx import create_docx
from document_media import _artifact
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


def _comment_anchor(row):
    return {"comment_ref": row["comment_ref"], "parent_comment_ref": row["parent_comment_ref"], "observed_state": row["state"],
            "latest_observation_at": row["latest_observation_at"], "supplied_text_sha256": sha256(row["text"].encode("utf-8")).hexdigest(),
            "source_refs": row["source_refs"]}


def professional_comment_reply_draft(request):
    """F179 — prepare an explicit local reply draft tied to one supplied owned-publication comment."""
    data = _object(request, ("publication_snapshot", "target_comment_ref", "draft_ref", "reply_text"))
    review = professional_publication_comment_review(data["publication_snapshot"])
    ref = _text(data["target_comment_ref"], "exact target comment_ref")
    target = next((row for row in review["known_comments"] if row["comment_ref"] == ref), None)
    if target is None or target["state"] != "visible":
        raise ValueError("Select a visible unambiguous comment from the supplied publication")
    document = {"schema": "luch.local-comment-reply.v1", "workspace_ref": review["workspace_ref"],
                "account_ref": review["account_ref"], "media_ref": review["media_ref"], "draft_ref": _text(data["draft_ref"], "draft_ref"),
                "as_of": review["as_of"], "target": _comment_anchor(target), "reply_text": _text(data["reply_text"], "explicit reply draft text"),
                "note": "Editable local reply text. No external route, delivery or provider permission is established."}
    return _artifact(document, (json.dumps(document, ensure_ascii=True, indent=2) + "\n").encode("utf-8"), "json")


def professional_comment_moderation_record(request):
    """F181 — record explicit human moderation decisions for a supplied owned publication, without applying them."""
    data = _object(request, ("publication_snapshot", "record_ref", "decisions"))
    review = professional_publication_comment_review(data["publication_snapshot"])
    comments = {row["comment_ref"]: row for row in review["known_comments"]}
    seen, recorded, unresolved = set(), [], []
    for raw in _array(data["decisions"]):
        row = _object(raw, ("comment_ref", "expected_state", "decision", "reason"))
        ref = _text(row["comment_ref"], "comment_ref")
        if ref in seen:
            raise ValueError("Duplicate explicit moderation decision for a comment")
        seen.add(ref)
        expected = _state(row["expected_state"], {"visible", "hidden", "deleted", "unknown"})
        choice = _state(row["decision"], {"keep", "hide", "show", "remove"})
        reason = _text(row["reason"], "explicit review reason")
        existing = comments.get(ref)
        allowed = {"keep": {"visible", "hidden"}, "hide": {"visible"}, "show": {"hidden"}, "remove": {"visible", "hidden"}}
        if existing is None or existing["state"] != expected or expected not in allowed[choice]:
            unresolved.append({"comment_ref": ref, "decision": choice, "reason": "supplied_comment_or_expected_state_unresolved"})
            continue
        recorded.append({"target": _comment_anchor(existing), "human_decision": choice, "stated_reason": reason,
                         "proposed_state": {"keep": expected, "hide": "hidden", "show": "visible", "remove": "deleted"}[choice]})
    document = {"schema": "luch.local-comment-moderation.v1", "workspace_ref": review["workspace_ref"], "account_ref": review["account_ref"],
                "media_ref": review["media_ref"], "record_ref": _text(data["record_ref"], "record_ref"), "as_of": review["as_of"],
                "recorded_human_decisions": recorded, "unresolved_decisions": unresolved,
                "note": "A local review record only; no comment is hidden, shown, deleted, published or otherwise changed."}
    return _artifact(document, (json.dumps(document, ensure_ascii=True, indent=2) + "\n").encode("utf-8"), "json")


def professional_account_period_document(request):
    """F183 — editable aggregate period report for supplied professional account and content metrics."""
    data = _object(request, ("workspace_ref", "account_ref", "locale", "title", "periods"))
    workspace, account = _scope(data)
    ru = _state(data["locale"], {"ru", "en"}) == "ru"
    title = _text(data["title"], "report title")
    metrics = ("views", "impressions", "engagements", "link_clicks")
    periods, seen_periods = [], set()
    for raw in _array(data["periods"]):
        row = _object(raw, ("period_ref", "start", "end", "followers_start", "followers_end", "unique_reached_accounts",
                            "aggregate_source_ref", "content_coverage_complete", "content"))
        ref = _text(row["period_ref"], "period_ref")
        if ref in seen_periods:
            raise ValueError("Duplicate period_ref")
        seen_periods.add(ref)
        start, end = _window(row["start"], row["end"])
        followers_start = _count(row["followers_start"], "followers_start")
        followers_end = _count(row["followers_end"], "followers_end")
        audience = _count(row["unique_reached_accounts"], "unique_reached_accounts")
        complete = _flag(row["content_coverage_complete"], "content_coverage_complete")
        grouped, identities = defaultdict(list), set()
        for raw_item in _array(row["content"]):
            item = _object(raw_item, ("media_ref", "media_kind", "source_ref") + metrics)
            media = _text(item["media_ref"], "media_ref")
            if media in identities:
                raise ValueError("Duplicate media metric row in a supplied period")
            identities.add(media)
            kind = _state(item["media_kind"], {"post", "carousel", "reel", "story"})
            grouped[kind].append({"media_ref": media, "source_ref": _text(item["source_ref"], "source_ref"),
                                  **{field: _count(item[field], field) for field in metrics}})
        kind_rows = []
        for kind, items in sorted(grouped.items()):
            kind_rows.append({"media_kind": kind, "supplied_media_count": len(items),
                              "metric_totals": {field: sum(item[field] for item in items) if all(item[field] is not None for item in items) else None for field in metrics},
                              "supplied_records": items})
        period = {"period_ref": ref, "start": start.isoformat(), "end": end.isoformat(), "duration_seconds": int((end-start).total_seconds()),
                  "followers_start": followers_start, "followers_end": followers_end,
                  "followers_net_change": None if followers_start is None or followers_end is None else followers_end - followers_start,
                  "supplied_unique_reached_accounts": audience, "aggregate_source_ref": _text(row["aggregate_source_ref"], "aggregate_source_ref"),
                  "content_coverage_complete": complete, "content_by_kind": kind_rows, "supplied_media_count": len(identities)}
        periods.append(period)
    if not periods:
        raise ValueError("Supply at least one measured period")
    periods.sort(key=lambda p: (p["start"], p["period_ref"]))
    deltas = []
    for old, new in zip(periods, periods[1:]):
        comparable = old["duration_seconds"] == new["duration_seconds"] and old["end"] <= new["start"]
        fields = ("followers_net_change", "supplied_unique_reached_accounts")
        changes = {field: None if old[field] is None or new[field] is None else new[field] - old[field] for field in fields} if comparable else None
        deltas.append({"baseline_ref": old["period_ref"], "current_ref": new["period_ref"], "equal_duration_nonoverlapping": comparable, "changes": changes})
    def show(value):
        return ("Не установлено" if ru else "Not supplied") if value is None else str(value)
    blocks = [{"kind": "paragraph", "text": "Сводка предоставленных данных аккаунта. Уникальный охват не суммируется из отдельных публикаций." if ru else "Supplied account metrics. Unique audience is not derived by summing publication figures."}]
    for period in periods:
        blocks.append({"kind": "heading", "level": 1, "text": f"{period['period_ref']} · {period['start']} — {period['end']}"})
        blocks.append({"kind": "table", "rows": [["Показатель", "Значение"] if ru else ["Metric", "Value"],
            ["Подписчики в начале" if ru else "Followers at start", show(period["followers_start"])],
            ["Подписчики в конце" if ru else "Followers at end", show(period["followers_end"])],
            ["Изменение подписчиков" if ru else "Follower change", show(period["followers_net_change"])],
            ["Предоставленный уникальный охват" if ru else "Supplied unique reached accounts", show(period["supplied_unique_reached_accounts"])],
            ["Полнота контента" if ru else "Content coverage complete", str(period["content_coverage_complete"])]]})
        if period["content_by_kind"]:
            rows = [["Формат", "Публикации", "Просмотры", "Показы", "Взаимодействия", "Клики"] if ru else ["Kind", "Items", "Views", "Impressions", "Engagements", "Clicks"]]
            rows += [[item["media_kind"], str(item["supplied_media_count"]), *[show(item["metric_totals"][field]) for field in metrics]] for item in period["content_by_kind"]]
            blocks.append({"kind": "table", "rows": rows})
        blocks.append({"kind": "paragraph", "text": ("Источник: " if ru else "Source: ") + period["aggregate_source_ref"]})
    report = {"workspace_ref": workspace, "account_ref": account, "periods": periods, "period_comparisons": deltas,
              "note": "Supplied aggregate period report, not a provider analytics API, audience identification or campaign action. Item totals describe supplied rows only."}
    artifact = create_docx({"title": title, "blocks": blocks})
    return report, artifact, "docx"
