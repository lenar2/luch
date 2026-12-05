"""Read the authenticated user's Outlook Inbox through Microsoft Graph."""

from dataclasses import dataclass, field
from http.client import HTTPException
import json
import re
from time import time
from urllib.error import HTTPError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit
from urllib.request import Request, build_opener

from . import unified_inbox as inbox
from .core_mcp import NoRedirect


LIST_MESSAGES = "outlook_list_inbox_messages"
READ_MESSAGE = "outlook_read_inbox_message"
OPERATIONS = frozenset((LIST_MESSAGES, READ_MESSAGE))
PROVIDER = "outlook"
ORIGIN = "https://graph.microsoft.com"
FOLDER_PATH = "/v1.0/me/mailFolders/inbox"
MESSAGES_PATH = FOLDER_PATH + "/messages"
MAIL_READ = "Mail.Read"
MAIL_SCOPES = frozenset((MAIL_READ, ORIGIN + "/" + MAIL_READ))
LIST_FIELDS = "id,parentFolderId,conversationId,subject,from,receivedDateTime,bodyPreview,isRead,hasAttachments"
_LIST_FIELD_SET = frozenset(LIST_FIELDS.split(","))
ORDER = "receivedDateTime desc"
IMMUTABLE_ID = 'IdType="ImmutableId"'
TEXT_BODY = IMMUTABLE_ID + ', outlook.body-content-type="text"'
MAX_BODY = 1024 * 1024
MAX_TEXT = 12_000
MAX_PAGE = 50
_OPAQUE_ID = re.compile(r"[A-Za-z0-9._~+=-]{1,512}", re.ASCII)
_OPENER = build_opener(NoRedirect())


class ProviderError(RuntimeError):
    def __init__(self, code, *, retry_after_seconds=None):
        super().__init__(code)
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    inbox_folder_id: str
    scopes: frozenset[str]
    delegated: bool
    expires_at: int
    token: str = field(repr=False)


def _url(path, query):
    return ORIGIN + path + "?" + urlencode(query)


def _get(url, token, prefer):
    headers = {"Accept": "application/json", "Authorization": "Bearer " + token}
    if prefer:
        headers["Prefer"] = prefer
    request = Request(url, method="GET", headers=headers)
    try:
        with _OPENER.open(request, timeout=10) as response:
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("outlook_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        retry = error.headers.get("Retry-After", "").strip() if error.headers else ""
        error.close()
        if status == 429:
            delay = int(retry) if re.fullmatch(r"[0-9]{1,9}", retry) else None
            raise ProviderError("outlook_throttled", retry_after_seconds=delay) from None
        code = {401: "outlook_provider_auth_required", 403: "outlook_provider_access_denied"}.get(status)
        raise ProviderError(code or f"outlook_http_{status}") from None
    except ProviderError:
        raise
    except (ValueError, RecursionError):
        raise ProviderError("outlook_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("outlook_transport_error") from None


def _id(value):
    return isinstance(value, str) and value not in (".", "..") and bool(_OPAQUE_ID.fullmatch(value))


def _binding(subject, client, operation, resolve, now):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("outlook_authority_unavailable") from None
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not inbox._text(binding.connection_id) or type(binding.generation) is not int or binding.generation < 1
            or not _id(binding.inbox_folder_id) or binding.delegated is not True
            or not isinstance(binding.scopes, frozenset) or MAIL_SCOPES.isdisjoint(binding.scopes)
            or type(binding.expires_at) is not int or not isinstance(binding.token, str) or not binding.token
            or any(not 33 <= ord(char) <= 126 for char in binding.token)):
        raise ProviderError("outlook_not_authorized")
    if binding.expires_at <= now():
        raise ProviderError("outlook_binding_expired")
    return binding


def _page_size(link):
    """Use Graph's entire continuation URL once it matches the original request."""
    if (not isinstance(link, str) or not 1 <= len(link) <= 4096
            or any(not 33 <= ord(char) <= 126 for char in link) or "#" in link):
        raise ProviderError("outlook_invalid_cursor")
    try:
        parts = urlsplit(link)
        pairs = parse_qsl(parts.query, strict_parsing=True, errors="strict", max_num_fields=4)
    except (ValueError, UnicodeError):
        raise ProviderError("outlook_invalid_cursor") from None
    params = dict(pairs)
    keys = set(params)
    base = {"$top", "$select", "$orderby"}
    fields = params.get("$select", "").split(",")
    if (not link.startswith(ORIGIN + MESSAGES_PATH + "?") or parts.scheme != "https"
            or parts.netloc != "graph.microsoft.com" or parts.path != MESSAGES_PATH
            or len(pairs) != len(params) or keys not in (base | {"$skip"}, base | {"$skiptoken"})
            or len(fields) != len(_LIST_FIELD_SET) or set(fields) != _LIST_FIELD_SET or params["$orderby"] != ORDER
            or not re.fullmatch(r"[1-9][0-9]?", params["$top"]) or int(params["$top"]) > MAX_PAGE):
        raise ProviderError("outlook_invalid_cursor")
    if "$skip" in params:
        if not re.fullmatch(r"[0-9]{1,12}", params["$skip"]):
            raise ProviderError("outlook_invalid_cursor")
    elif not params["$skiptoken"].isprintable():
        raise ProviderError("outlook_invalid_cursor")
    return int(params["$top"])


def _caption(value, limit):
    return value[:limit] if isinstance(value, str) else None


def _message(row, folder_id, connection):
    if not isinstance(row, dict) or row.get("parentFolderId") != folder_id or not _id(row.get("id")):
        raise ProviderError("outlook_message_outside_inbox")
    sender = row.get("from")
    sender = sender.get("emailAddress") if isinstance(sender, dict) else None
    sender = sender if isinstance(sender, dict) else {}
    message_id = row["id"]
    conversation_id = row.get("conversationId")
    return {"id": message_id, "message_ref": {"provider": PROVIDER, "id": message_id, "connection": connection},
            "sender_id": _caption(sender.get("address"), 320), "sender_name": _caption(sender.get("name"), 256),
            "created_at": inbox._epoch(row.get("receivedDateTime")), "type": "email", "direction": None,
            "conversation_id": conversation_id if _id(conversation_id) else None,
            "subject": _caption(row.get("subject"), 512), "preview": _caption(row.get("bodyPreview"), 255),
            "is_read": row["isRead"] if type(row.get("isRead")) is bool else None,
            "has_attachments": row["hasAttachments"] if type(row.get("hasAttachments")) is bool else None}


def execute(subject, client, operation, args, *, resolve, get=_get, now=time):
    """Call Graph with the current Core grant for this exact principal and operation."""
    if not inbox._text(subject) or not inbox._text(client):
        raise ProviderError("outlook_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("outlook_unsupported_operation")
    listing = operation == LIST_MESSAGES
    allowed = {"limit", "cursor"} if listing else {"message", "max_chars"}
    if set(args) - allowed:
        raise ProviderError("outlook_invalid_arguments")
    if listing:
        limit = args.get("limit", 20)
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ProviderError("outlook_invalid_limit")
        cursor = args.get("cursor")
        if cursor is not None:
            if not isinstance(cursor, dict) or set(cursor) != {"connection", "position"}:
                raise ProviderError("outlook_invalid_cursor")
            url = cursor["position"]
            paired_limit = _page_size(url)
            if "limit" in args and limit != paired_limit:
                raise ProviderError("outlook_cursor_limit_changed")
            limit = paired_limit
        else:
            url = _url(MESSAGES_PATH, {"$top": limit, "$select": LIST_FIELDS, "$orderby": ORDER})
    else:
        reference = args.get("message")
        if (not isinstance(reference, dict) or set(reference) != {"provider", "id", "connection"}
                or reference["provider"] != PROVIDER or not _id(reference["id"])):
            raise ProviderError("outlook_invalid_message_ref")
        max_chars = args.get("max_chars", 8_000)
        if type(max_chars) is not int or not 1 <= max_chars <= MAX_TEXT:
            raise ProviderError("outlook_invalid_limit")
        message_id = reference["id"]
        url = _url(f"{MESSAGES_PATH}/{quote(message_id, safe='')}", {"$select": LIST_FIELDS + ",body"})

    original = _binding(subject, client, operation, resolve, now)
    connection = inbox._connection_ref(original, PROVIDER, original.inbox_folder_id)
    if listing and cursor is not None and cursor["connection"] != connection:
        raise ProviderError("outlook_stale_cursor")
    if not listing and reference["connection"] != connection:
        raise ProviderError("outlook_stale_message_ref")

    def unchanged():
        if _binding(subject, client, operation, resolve, now) != original:
            raise ProviderError("outlook_authority_changed")

    def request(url, prefer=None):
        unchanged()
        try:
            result = get(url, original.token, prefer)
        finally:
            unchanged()
        if not isinstance(result, dict) or "error" in result:
            raise ProviderError("outlook_invalid_response")
        return result

    folder = request(_url(FOLDER_PATH, {"$select": "id"}))
    if folder.get("id") != original.inbox_folder_id:
        raise ProviderError("outlook_account_mismatch")

    if listing:
        page = request(url, IMMUTABLE_ID)
        rows = page.get("value")
        if not isinstance(rows, list) or len(rows) > limit:
            raise ProviderError("outlook_invalid_page")
        messages = [_message(row, original.inbox_folder_id, connection) for row in rows]
        if len({message["id"] for message in messages}) != len(messages):
            raise ProviderError("outlook_duplicate_message")
        next_link = page.get("@odata.nextLink")
        if next_link is not None and _page_size(next_link) != limit:
            raise ProviderError("outlook_cursor_limit_changed")
        return {"provider": PROVIDER, "status": "ok", "messages": messages,
                "next_cursor": inbox._next_cursor(next_link, connection)}

    row = request(url, TEXT_BODY)
    message = _message(row, original.inbox_folder_id, connection)
    if message["id"] != message_id:
        raise ProviderError("outlook_message_mismatch")
    body = row.get("body")
    if not isinstance(body, dict) or body.get("contentType") != "text" or not isinstance(body.get("content"), str):
        raise ProviderError("outlook_text_body_unavailable")
    text = body["content"]
    return {"provider": PROVIDER, "message": {**message, "text": text[:max_chars], "truncated": len(text) > max_chars}}
