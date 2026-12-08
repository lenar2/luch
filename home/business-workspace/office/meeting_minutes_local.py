"""F237 manual minutes from an explicitly supplied transcript.

Derived from A78 source fefc6c634db33d56043ef158bc487696538d660c,
upstream blob d444a38654723994a9e6fab487b86c3d88efd56e.
Only the supplied transcript computation is retained; no result lookup or file route.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal, NotRequired, TypedDict


F_ID = "F237"
VERSION = "luch.meeting.minutes.v1"
MAX_TRANSCRIPT = 96_000
MAX_SEGMENTS = 512
TOKEN = re.compile(r"[A-Za-z0-9._:-]{1,128}")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
LABEL = re.compile(r"[ \t]*(decision|proposal|action|решение|предложение|задача)[ \t]*:[ \t]*(\S[^\r\n]*)",
                   flags=re.IGNORECASE)
LABEL_KIND = {"decision": "decision", "proposal": "proposal", "action": "action",
              "решение": "decision", "предложение": "proposal", "задача": "action"}
Kind = Literal["decision", "proposal", "action", "note"]


class Segment(TypedDict):
    id: str
    text: str
    kind: NotRequired[Kind]
    item_key: NotRequired[str]
    speaker: NotRequired[str | None]
    start_ms: NotRequired[int | None]
    end_ms: NotRequired[int | None]
    assignee: NotRequired[str | None]
    due_on: NotRequired[str | None]


class Transcript(TypedDict):
    source_id: str
    text: NotRequired[str]
    segments: NotRequired[list[Segment]]


class Request(TypedDict):
    mode: Literal["supplied"]
    locale: Literal["ru", "en"]
    transcript: Transcript
    title: NotRequired[str]
    meeting_date: NotRequired[str | None]


class Evidence(TypedDict):
    source_id: str
    segment_id: str
    quote: str
    speaker: str | None
    start_ms: int | None
    end_ms: int | None
    stated_assignee: NotRequired[str | None]
    stated_due_on: NotRequired[str | None]


class Item(TypedDict):
    item_key: str | None
    text: str
    evidence: list[Evidence]


class Action(Item):
    assignee: str | None
    due_on: str | None


class Conflict(TypedDict):
    kind: Literal["decision", "action"]
    item_key: str
    fields: list[str]
    alternatives: list[Item | Action]


class Minutes(TypedDict):
    schema_version: str
    status: Literal["draft_ready", "needs_review"]
    source_mode: Literal["supplied"]
    source_id: str | None
    title: str
    meeting_date: str | None
    decisions: list[Item]
    proposals: list[Item]
    action_items: list[Action]
    notes: list[Item]
    conflicts: list[Conflict]
    draft: str | None


@dataclass(frozen=True)
class _Statement:
    kind: Kind
    item_key: str | None
    text: str
    proof: Evidence
    assignee: str | None
    due_on: str | None


def _shape(value: object, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    keys = set(required)
    if not isinstance(value, dict) or not keys <= value.keys() <= keys.union(optional):
        raise ValueError("invalid meeting record shape")
    return value


def _text(value: object, maximum: int, *, single_line: bool = False) -> str:
    allowed = "" if single_line else "\t\r\n"
    if (not isinstance(value, str) or not 1 <= len(value) <= maximum or not value.strip()
            or any((ord(char) < 32 and char not in allowed) or 0xD800 <= ord(char) <= 0xDFFF for char in value)):
        raise ValueError("invalid meeting text")
    return value


def _id(value: object) -> str:
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("invalid meeting evidence identifier")
    return value


def _day(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not DAY.fullmatch(value):
        raise ValueError("invalid meeting date")
    return date.fromisoformat(value).isoformat()


def _ms(value: object) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 <= value <= 2_147_483_647:
        raise ValueError("invalid transcript time")
    return value


def _statement(source_id: str, segment: Segment) -> _Statement:
    _shape(segment, ("id", "text"),
           ("kind", "item_key", "speaker", "start_ms", "end_ms", "assignee", "due_on"))
    quote = _text(segment["text"], MAX_TRANSCRIPT)
    start, end = _ms(segment.get("start_ms")), _ms(segment.get("end_ms"))
    if end is not None and (start is None or end < start):
        raise ValueError("invalid transcript time interval")
    speaker = segment.get("speaker")
    if speaker is not None:
        speaker = _text(speaker, 128, single_line=True)
    item_key = _id(segment["item_key"]) if "item_key" in segment else None
    kind, text = segment.get("kind", "note"), quote
    if kind not in ("decision", "proposal", "action", "note"):
        raise ValueError("invalid meeting statement kind")
    if "kind" not in segment and (match := LABEL.fullmatch(quote)):
        kind, text = LABEL_KIND[match[1].casefold()], match[2]
    if ("assignee" in segment or "due_on" in segment) and segment.get("kind") != "action":
        raise ValueError("action metadata requires an explicitly marked action")
    assignee, due_on = segment.get("assignee"), _day(segment.get("due_on"))
    if assignee is not None:
        assignee = _text(assignee, 128, single_line=True)
    proof = Evidence(source_id=source_id, segment_id=_id(segment["id"]), quote=quote,
                     speaker=speaker, start_ms=start, end_ms=end)
    if "assignee" in segment:
        proof["stated_assignee"] = assignee
    if "due_on" in segment:
        proof["stated_due_on"] = due_on
    return _Statement(kind, item_key, text, proof, assignee, due_on)


def _transcript(value: Transcript) -> tuple[str, list[_Statement]]:
    _shape(value, ("source_id",), ("text", "segments"))
    source_id = _id(value["source_id"])
    if ("text" in value) == ("segments" in value):
        raise ValueError("choose plain text or transcript segments")
    if "text" in value:
        text = _text(value["text"], MAX_TRANSCRIPT)
        segments = [Segment(id=f"line:{i}", text=line) for i, line in enumerate(text.splitlines(), 1)
                    if line.strip()]
    else:
        segments = value["segments"]
    if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ValueError("invalid transcript segment count")
    rows = [_statement(source_id, row) for row in segments]
    if sum(len(row.proof["quote"]) for row in rows) > MAX_TRANSCRIPT:
        raise ValueError("transcript exceeds the text limit")
    if len({row.proof["segment_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate transcript segment ID")
    return source_id, rows


def _item(row: _Statement) -> Item | Action:
    common = Item(item_key=row.item_key, text=row.text, evidence=[row.proof])
    if row.kind == "action":
        return Action(**common, assignee=row.assignee, due_on=row.due_on)
    return common


def _merge(rows: list[_Statement], report: Minutes) -> None:
    first = rows[0]
    statements = {row.text for row in rows}
    assignees = {row.assignee for row in rows if row.assignee is not None}
    dates = {row.due_on for row in rows if row.due_on is not None}
    fields = [name for name, values in (("text", statements), ("assignee", assignees), ("due_on", dates))
              if len(values) > 1]
    if fields:
        assert first.item_key is not None
        report["conflicts"].append(Conflict(kind=first.kind, item_key=first.item_key, fields=fields,
                                            alternatives=[_item(row) for row in rows]))
        return
    common = Item(item_key=first.item_key, text=first.text, evidence=[row.proof for row in rows])
    if first.kind == "decision":
        report["decisions"].append(common)
    else:
        report["action_items"].append(Action(**common, assignee=next(iter(assignees), None),
                                            due_on=next(iter(dates), None)))


def _reference(proof: Evidence) -> str:
    parts = [proof["source_id"], proof["segment_id"]]
    if proof["speaker"] is not None:
        parts.append(proof["speaker"])
    if proof["start_ms"] is not None:
        time = f'{proof["start_ms"]} ms'
        if proof["end_ms"] is not None:
            time += f'–{proof["end_ms"]} ms'
        parts.append(time)
    return " / ".join(parts)


def _draft(report: Minutes, russian: bool) -> str:
    lines = [report["title"]]
    if report["meeting_date"] is not None:
        lines.append(report["meeting_date"])
    labels = (("decisions", "Решения", "Decisions"), ("proposals", "Предложения", "Proposals"),
              ("action_items", "Действия", "Action items"), ("notes", "Без разметки", "Unclassified notes"))
    missing = "не указано" if russian else "unspecified"
    owner_label, due_label = ("Ответственный", "Срок") if russian else ("Assignee", "Due")
    for key, ru, en in labels:
        if not report[key]:
            continue
        lines.extend(["", ru if russian else en])
        for item in report[key]:
            lines.append("- " + item["text"])
            if key == "action_items":
                lines.append(f'  {owner_label} — {item["assignee"] or missing}, {due_label} — {item["due_on"] or missing}')
            lines.extend("  [" + _reference(proof) + "]" for proof in item["evidence"])
    if report["conflicts"]:
        lines.extend(["", "Требуют сверки" if russian else "Conflicts to review"])
        for conflict in report["conflicts"]:
            lines.append("- " + conflict["item_key"])
            for item in conflict["alternatives"]:
                lines.append("  • " + item["text"] + " [" + _reference(item["evidence"][0]) + "]")
                if conflict["kind"] == "action":
                    lines.append(f'    {owner_label} — {item["assignee"] or missing}, {due_label} — {item["due_on"] or missing}')
    return "\n".join(lines) + "\n"


def prepare_minutes(request: Request) -> Minutes:
    """Process only explicit operator-supplied transcript text or segments."""
    _shape(request, ("mode", "locale", "transcript"), ("title", "meeting_date"))
    mode, locale = request["mode"], request["locale"]
    if mode != "supplied" or locale not in ("ru", "en"):
        raise ValueError("use supplied transcript mode and ru/en locale")
    russian = locale == "ru"
    title = _text(request.get("title", "Протокол встречи" if russian else "Meeting minutes"), 200, single_line=True)
    report = Minutes(schema_version=VERSION, status="needs_review", source_mode=mode, source_id=None,
                     title=title, meeting_date=_day(request.get("meeting_date")),
                     decisions=[], proposals=[], action_items=[], notes=[], conflicts=[], draft=None)
    transcript = request["transcript"]
    report["source_id"], rows = _transcript(transcript)
    grouped: dict[tuple[str, bool, str], list[_Statement]] = {}
    for row in rows:
        if row.kind in ("decision", "action"):
            key = (row.kind, row.item_key is not None, row.item_key or row.proof["segment_id"])
            grouped.setdefault(key, []).append(row)
        else:
            report["proposals" if row.kind == "proposal" else "notes"].append(_item(row))
    for group in grouped.values():
        _merge(group, report)
    if (grouped or report["proposals"]) and not report["conflicts"] and all(
            action["assignee"] is not None and action["due_on"] is not None for action in report["action_items"]):
        report["status"] = "draft_ready"
    report["draft"] = _draft(report, russian)
    return report



def meeting_minutes_docx(request):
    """Produce a local editable DOCX alongside the source-backed minutes draft."""
    from document_docx import create_docx

    report = prepare_minutes(request)
    draft = report["draft"] or ""
    body = draft.split("\n", 1)[1] if "\n" in draft else ""
    document = {"title": report["title"], "blocks": [{"kind": "paragraph", "text": body.rstrip("\n")}]}
    artifact = create_docx(document)
    return report, artifact, "docx"
