"""Read calendars owned by the account's verified Google Calendar connection."""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .core_mcp import NoRedirect


LIST_CALENDARS = "google_calendar_list_owned_calendars"
LIST_EVENTS = "google_calendar_list_upcoming_events"
LIST_EVENTS_IN_RANGE = "google_calendar_list_events_in_range"
OPERATIONS = frozenset((LIST_CALENDARS, LIST_EVENTS, LIST_EVENTS_IN_RANGE))
ORIGIN = "https://www.googleapis.com"
CALENDAR_LIST = "/calendar/v3/users/me/calendarList"
SCOPE = "https://www.googleapis.com/auth/"
CALENDAR_SCOPES = frozenset(SCOPE + name for name in (
    "calendar", "calendar.readonly", "calendar.calendarlist", "calendar.calendarlist.readonly"))
EVENT_SCOPES = frozenset(SCOPE + name for name in (
    "calendar", "calendar.readonly", "calendar.events", "calendar.events.readonly",
    "calendar.events.owned", "calendar.events.owned.readonly", "calendar.app.created"))
CALENDAR_FIELDS = "id,primary,accessRole,dataOwner,deleted"
EVENT_FIELDS = ("id,summary,status,start,end,htmlLink,hangoutLink,"
                "conferenceData(conferenceSolution(key(type)),entryPoints(entryPointType,uri)),"
                "attachments(fileId,fileUrl)")
_MEET_URL = re.compile(r"https://meet[.]google[.]com/[a-z]{3}-[a-z]{4}-[a-z]{3}/?")
MAX_BODY = 1024 * 1024
MAX_EVENT_RANGE = timedelta(days=31)
_MAX_EVENT_ATTACHMENTS = 25
_DRIVE_ATTACHMENT_ID = re.compile(r"[A-Za-z0-9_-]{1,512}", re.ASCII)
_DRIVE_EDITORS = frozenset(("document", "spreadsheets", "presentation"))
_CALENDAR_ID = re.compile(r"[A-Za-z0-9._~+@-]{1,512}", re.ASCII)
_EMAIL = re.compile(r"[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,253}", re.ASCII)
_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?"
    r"(?P<offset>[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?",
)
_ZONE_NAME = re.compile(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*")
_OPENER = build_opener(NoRedirect())


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    google_email: str
    primary_calendar_id: str
    scopes: frozenset[str]
    token: str = field(repr=False)


def _get(path, query, token):
    request = Request(ORIGIN + path + "?" + urlencode(query), method="GET", headers={
        "Accept": "application/json", "Authorization": "Bearer " + token,
    })
    try:
        with _OPENER.open(request, timeout=10) as response:
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("calendar_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"calendar_http_{status}") from None
    except ProviderError:
        raise
    except ValueError:
        raise ProviderError("calendar_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("calendar_transport_error") from None


def _valid_calendar_id(value):
    return isinstance(value, str) and value not in (".", "..", "primary") and bool(_CALENDAR_ID.fullmatch(value))


def _binding(subject, client, operation, resolve):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("calendar_authority_unavailable") from None
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not isinstance(binding.connection_id, str) or not binding.connection_id
            or type(binding.generation) is not int or binding.generation < 1
            or not isinstance(binding.google_email, str) or not _EMAIL.fullmatch(binding.google_email)
            or not _valid_calendar_id(binding.primary_calendar_id)
            or not isinstance(binding.scopes, frozenset) or CALENDAR_SCOPES.isdisjoint(binding.scopes)
            or (operation in (LIST_EVENTS, LIST_EVENTS_IN_RANGE) and EVENT_SCOPES.isdisjoint(binding.scopes))
            or not isinstance(binding.token, str) or not binding.token
            or any(not 33 <= ord(char) <= 126 for char in binding.token)):
        raise ProviderError("calendar_not_authorized")
    return binding


def _owned(calendar, binding):
    if calendar.get("deleted") is True or calendar.get("accessRole") != "owner":
        return False
    if calendar.get("primary") is True:
        return calendar.get("id") == binding.primary_calendar_id
    owner = calendar.get("dataOwner")
    return isinstance(owner, str) and owner.casefold() == binding.google_email.casefold()


def _items(response, limit):
    items = response.get("items", [])
    if not isinstance(items, list) or len(items) > limit or any(not isinstance(item, dict) for item in items):
        raise ProviderError("calendar_invalid_page")
    return items


def _page_token(token):
    if not isinstance(token, str) or not 1 <= len(token) <= 4096 or not token.isprintable():
        raise ProviderError("calendar_invalid_page_token")
    return token


def _text(value):
    return value[:1024] if isinstance(value, str) else None


def _calendar(row):
    calendar_id = row.get("id")
    if not _valid_calendar_id(calendar_id):
        raise ProviderError("calendar_invalid_id")
    return {"calendar_id": calendar_id, "summary": _text(row.get("summaryOverride")) or _text(row.get("summary")),
            "time_zone": _text(row.get("timeZone")), "primary": row.get("primary") is True}


def _event_time(value):
    if not isinstance(value, dict):
        raise ProviderError("calendar_invalid_event_time")
    fields = {key: value[key] for key in ("date", "dateTime", "timeZone") if isinstance(value.get(key), str) and value[key]}
    if ("date" in fields) == ("dateTime" in fields):
        raise ProviderError("calendar_invalid_event_time")
    return fields


def _event_url(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 4096
            or any(not 33 <= ord(char) <= 126 for char in value)):
        return None
    try:
        parsed = urlsplit(value)
        params = parse_qs(parsed.query, strict_parsing=True, max_num_fields=1)
    except ValueError:
        return None
    if (parsed.scheme != "https" or parsed.netloc not in ("www.google.com", "calendar.google.com")
            or parsed.path != "/calendar/event" or parsed.fragment or set(params) != {"eid"}
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,2048}={0,2}", params["eid"][0])):
        return None
    return value


def _canonical_meet_url(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 1300 or not value.isprintable():
        return None
    # The room URL is sufficient. Provider query and fragment data stay private.
    room = value.partition("?")[0].partition("#")[0]
    return room.rstrip("/") if _MEET_URL.fullmatch(room) else None


def _meeting_url(row):
    candidates = [row.get("hangoutLink")]
    conference = row.get("conferenceData")
    if isinstance(conference, dict):
        solution = conference.get("conferenceSolution")
        key = solution.get("key") if isinstance(solution, dict) else None
        entries = conference.get("entryPoints")
        if isinstance(key, dict) and key.get("type") == "hangoutsMeet" and isinstance(entries, list):
            candidates.extend(entry.get("uri") for entry in entries
                              if isinstance(entry, dict) and entry.get("entryPointType") == "video")
    rooms = {url for candidate in candidates if (url := _canonical_meet_url(candidate))}
    return next(iter(rooms)) if len(rooms) == 1 else None


def _drive_attachment_file_id(attachment):
    if not isinstance(attachment, dict):
        return None
    file_id, link = attachment.get("fileId"), attachment.get("fileUrl")
    if (not isinstance(file_id, str) or file_id == "root" or not _DRIVE_ATTACHMENT_ID.fullmatch(file_id)
            or not isinstance(link, str) or not 1 <= len(link) <= 2048
            or any(not 33 <= ord(char) <= 126 for char in link)):
        return None
    try:
        url = urlsplit(link)
    except ValueError:
        return None
    if url.scheme != "https":
        return None
    path = url.path.removesuffix("/")
    if url.netloc == "drive.google.com":
        if path == "/open":
            return file_id if parse_qs(url.query, keep_blank_values=True).get("id") == [file_id] else None
        paths = (f"/file/d/{file_id}/view", f"/file/d/{file_id}/preview", f"/drive/folders/{file_id}")
        return file_id if path in paths else None
    if url.netloc == "docs.google.com":
        editor, _, target = path.removeprefix("/").partition("/d/")
        if editor in _DRIVE_EDITORS and target in (f"{file_id}/edit", f"{file_id}/view", f"{file_id}/preview"):
            return file_id
    return None


def _event(row):
    event_id = row.get("id")
    if not isinstance(event_id, str) or not 1 <= len(event_id) <= 512 or not event_id.isprintable():
        raise ProviderError("calendar_invalid_event_id")
    event = {"event_id": event_id, "summary": _text(row.get("summary")),
             "start": _event_time(row.get("start")), "end": _event_time(row.get("end")),
             "status": _text(row.get("status"))}
    if event_url := _event_url(row.get("htmlLink")):
        event["event_url"] = event_url
    if meeting_url := _meeting_url(row):
        event["meeting_url"] = meeting_url
    attachments = row.get("attachments")
    if isinstance(attachments, list):
        file_ids = dict.fromkeys(_drive_attachment_file_id(item) for item in attachments[:_MAX_EVENT_ATTACHMENTS])
        if None in file_ids or len(attachments) > _MAX_EVENT_ATTACHMENTS:
            event["drive_attachments_incomplete"] = True
        file_ids.pop(None, None)
        if file_ids:
            # Both consumer versions get the same verified references, never bare fileId values.
            event["drive_attachment_file_ids"] = event["drive_attachment_ids"] = list(file_ids)
    elif attachments is not None:
        event["drive_attachments_incomplete"] = True
    return event


def _instant(value, error, local_zone=None):
    match = _TIMESTAMP.fullmatch(value) if isinstance(value, str) else None
    if match is None or (match.group("offset") is None and local_zone is None):
        raise ProviderError(error)
    if value[-1] in "Zz":
        value = value[:-1] + "+00:00"
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=local_zone)
            if instant.utcoffset() != instant.replace(fold=1).utcoffset():
                # An explicit offset is needed to resolve a daylight-saving fold or gap.
                raise ProviderError(error)
        return instant.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ProviderError(error) from None


def _utc_timestamp(value):
    return value.isoformat().replace("+00:00", "Z")


def _event_range(args):
    error = "calendar_invalid_interval"
    start = _instant(args.get("time_min"), error)
    end = _instant(args.get("time_max"), error)
    if not start < end or end - start > MAX_EVENT_RANGE:
        raise ProviderError(error)
    # Google ignores fractional seconds in these filters. Widen only the provider query,
    # then compare each returned event to the exact caller interval.
    upper = end.replace(microsecond=0)
    if end.microsecond:
        try:
            upper += timedelta(seconds=1)
        except OverflowError:
            raise ProviderError(error) from None
    query = {"timeMin": _utc_timestamp(start.replace(microsecond=0)), "timeMax": _utc_timestamp(upper)}
    return start, end, query


def _time_zone(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 128 or not _ZONE_NAME.fullmatch(value):
        raise ProviderError("calendar_invalid_time_zone")
    try:
        return ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        raise ProviderError("calendar_invalid_time_zone") from None


def _event_instant(value, calendar_zone):
    zone = _time_zone(value["timeZone"]) if "timeZone" in value else None
    error = "calendar_invalid_event_time"
    if "dateTime" in value:
        return _instant(value["dateTime"], error, local_zone=zone)
    if calendar_zone is None:
        raise ProviderError("calendar_invalid_time_zone")
    try:
        day = date.fromisoformat(value["date"])
        if day.isoformat() != value["date"]:
            raise ProviderError(error)
        return datetime.combine(day, time.min, tzinfo=calendar_zone).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ProviderError(error) from None


def _events_in_range(response, calendar_id, start, end, limit):
    zone_name = response.get("timeZone")
    calendar_zone = _time_zone(zone_name) if zone_name is not None else None
    events = []
    for row in _items(response, limit):
        if row.get("status") == "cancelled":
            continue
        event = _event(row)
        all_day = "date" in event["start"]
        if all_day != ("date" in event["end"]):
            raise ProviderError("calendar_invalid_event_time")
        event_start = _event_instant(event["start"], calendar_zone)
        event_end = _event_instant(event["end"], calendar_zone)
        if event_end < event_start or (all_day and event_end == event_start):
            raise ProviderError("calendar_invalid_event_time")
        if event_start < end and start < event_end:
            events.append(event)
    token = response.get("nextPageToken")
    return {"calendar_id": calendar_id, "time_min": _utc_timestamp(start), "time_max": _utc_timestamp(end),
            "time_zone": zone_name, "events": events,
            "next_page_token": _page_token(token) if token not in (None, "") else None}


def _utc_now():
    return datetime.now(timezone.utc)


def execute(subject, client, operation, args, *, resolve, get=_get, now=_utc_now):
    """Use the dispatcher's current subject/client and verified Google identity."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("calendar_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("calendar_unsupported_operation")
    listing = operation == LIST_CALENDARS
    ranged = operation == LIST_EVENTS_IN_RANGE
    allowed_args = {"limit", "page_token"} if listing else {"calendar_id", "limit"}
    if ranged:
        allowed_args.update(("time_min", "time_max", "page_token"))
    if args.keys() - allowed_args:
        raise ProviderError("calendar_invalid_arguments")
    limit = args.get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= (250 if listing else 100):
        raise ProviderError("calendar_invalid_limit")
    calendar_id = args.get("calendar_id")
    if not listing and not _valid_calendar_id(calendar_id):
        raise ProviderError("calendar_invalid_id")
    page_token = _page_token(args["page_token"]) if "page_token" in args else None
    if ranged:
        range_start, range_end, event_query = _event_range(args)

    def request(path, query, expected=None):
        binding = _binding(subject, client, operation, resolve)
        if expected is not None and binding != expected:
            raise ProviderError("calendar_authority_changed")
        response = get(path, query, binding.token)
        if _binding(subject, client, operation, resolve) != binding:
            raise ProviderError("calendar_authority_changed")
        if not isinstance(response, dict) or "error" in response:
            raise ProviderError("calendar_invalid_response")
        return response, binding

    primary, binding = request(CALENDAR_LIST + "/primary", {"fields": CALENDAR_FIELDS})
    if primary.get("primary") is not True or not _owned(primary, binding):
        raise ProviderError("calendar_account_mismatch")

    if listing:
        query = {"minAccessRole": "owner", "showDeleted": "false", "showHidden": "true", "maxResults": limit,
                 "fields": f"nextPageToken,items({CALENDAR_FIELDS},summary,summaryOverride,timeZone)"}
        if page_token is not None:
            query["pageToken"] = page_token
        response, _ = request(CALENDAR_LIST, query, binding)
        token = response.get("nextPageToken")
        return {"calendars": [_calendar(row) for row in _items(response, limit) if _owned(row, binding)],
                "next_page_token": _page_token(token) if token not in (None, "") else None}

    selected = quote(calendar_id, safe="")

    def check_secondary_owner():
        if calendar_id == binding.primary_calendar_id:
            return  # The primary calendar cannot be transferred.
        calendar, _ = request(f"{CALENDAR_LIST}/{selected}", {"fields": CALENDAR_FIELDS}, binding)
        if calendar.get("id") != calendar_id or not _owned(calendar, binding):
            raise ProviderError("calendar_not_owned")

    check_secondary_owner()
    if not ranged:
        start = now().astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        event_query = {"timeMin": start}
    event_query.update({
        "singleEvents": "true", "orderBy": "startTime", "maxResults": limit, "showDeleted": "false",
        "fields": f"accessRole,nextPageToken,items({EVENT_FIELDS})",
    })
    if ranged:
        event_query["fields"] += ",timeZone"
        if page_token is not None:
            event_query["pageToken"] = page_token
    response, _ = request(f"/calendar/v3/calendars/{selected}/events", event_query, binding)
    if response.get("accessRole") != "owner":
        raise ProviderError("calendar_not_owned")
    check_secondary_owner()
    if ranged:
        return _events_in_range(response, calendar_id, range_start, range_end, limit)
    return {"calendar_id": calendar_id, "time_min": start, "has_more": bool(response.get("nextPageToken")),
            "events": [_event(row) for row in _items(response, limit) if row.get("status") != "cancelled"]}
