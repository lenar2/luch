"""Read calendars owned by the account's verified Google Calendar connection."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from .core_mcp import NoRedirect


LIST_CALENDARS = "google_calendar_list_owned_calendars"
LIST_EVENTS = "google_calendar_list_upcoming_events"
OPERATIONS = frozenset((LIST_CALENDARS, LIST_EVENTS))
ORIGIN = "https://www.googleapis.com"
CALENDAR_LIST = "/calendar/v3/users/me/calendarList"
SCOPE = "https://www.googleapis.com/auth/"
CALENDAR_SCOPES = frozenset(SCOPE + name for name in (
    "calendar", "calendar.readonly", "calendar.calendarlist", "calendar.calendarlist.readonly"))
EVENT_SCOPES = frozenset(SCOPE + name for name in (
    "calendar", "calendar.readonly", "calendar.events", "calendar.events.readonly",
    "calendar.events.owned", "calendar.events.owned.readonly", "calendar.app.created"))
CALENDAR_FIELDS = "id,primary,accessRole,dataOwner,deleted"
MAX_BODY = 1024 * 1024
_CALENDAR_ID = re.compile(r"[A-Za-z0-9._~+@-]{1,512}", re.ASCII)
_EMAIL = re.compile(r"[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,253}", re.ASCII)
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
            or (operation == LIST_EVENTS and EVENT_SCOPES.isdisjoint(binding.scopes))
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


def _event(row):
    event_id = row.get("id")
    if not isinstance(event_id, str) or not 1 <= len(event_id) <= 512 or not event_id.isprintable():
        raise ProviderError("calendar_invalid_event_id")
    return {"event_id": event_id, "summary": _text(row.get("summary")),
            "start": _event_time(row.get("start")), "end": _event_time(row.get("end")),
            "status": _text(row.get("status"))}


def _utc_now():
    return datetime.now(timezone.utc)


def execute(subject, client, operation, args, *, resolve, get=_get, now=_utc_now):
    """Use the dispatcher's current subject/client and verified Google identity."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("calendar_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("calendar_unsupported_operation")
    listing = operation == LIST_CALENDARS
    if set(args) - ({"limit", "page_token"} if listing else {"calendar_id", "limit"}):
        raise ProviderError("calendar_invalid_arguments")
    limit = args.get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= (250 if listing else 100):
        raise ProviderError("calendar_invalid_limit")
    calendar_id = args.get("calendar_id")
    if not listing and not _valid_calendar_id(calendar_id):
        raise ProviderError("calendar_invalid_id")
    page_token = _page_token(args["page_token"]) if "page_token" in args else None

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
    start = now().astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    response, _ = request(f"/calendar/v3/calendars/{selected}/events", {
        "timeMin": start, "singleEvents": "true", "orderBy": "startTime", "maxResults": limit,
        "showDeleted": "false", "fields": "accessRole,nextPageToken,items(id,summary,status,start,end)",
    }, binding)
    if response.get("accessRole") != "owner":
        raise ProviderError("calendar_not_owned")
    check_secondary_owner()
    return {"calendar_id": calendar_id, "time_min": start, "has_more": bool(response.get("nextPageToken")),
            "events": [_event(row) for row in _items(response, limit) if row.get("status") != "cancelled"]}
