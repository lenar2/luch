"""Read selected Gmail Inbox data through the existing account-scoped Core."""

from base64 import b64decode
from codecs import lookup
from dataclasses import dataclass, field
from email.message import Message
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from .core_mcp import NoRedirect


LIST_THREADS = "gmail_list_inbox_threads"
READ_THREAD = "gmail_read_inbox_thread"
READ_THREAD_TEXT = "gmail_read_inbox_thread_text"
OPERATIONS = frozenset((LIST_THREADS, READ_THREAD, READ_THREAD_TEXT))
METADATA = "https://www.googleapis.com/auth/gmail.metadata"
BODY_READ_SCOPES = frozenset(("https://www.googleapis.com/auth/gmail.readonly",
                              "https://www.googleapis.com/auth/gmail.modify", "https://mail.google.com/"))
READ_SCOPES = BODY_READ_SCOPES | {METADATA}
ORIGIN = "https://gmail.googleapis.com"
MAX_BODY = 1024 * 1024
MAX_THREAD_MESSAGES = 100
MAX_TEXT_MESSAGES = 3
MAX_MIME_DEPTH = 6
MAX_MIME_PARTS = 64
MAX_PART_BYTES = 64 * 1024
MAX_MESSAGE_TEXT = 4096
MESSAGE_HEADERS = ("From", "Subject", "Date")
_MIME_HEADERS = {"content-type", "content-disposition", "content-id", "content-location"}
_TEXT_CODECS = {"utf-8", "ascii", "iso8859-1", "cp1251", "cp1252", "koi8-r"}
_MAILBOX = re.compile(r"[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,253}", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9._~-]{1,512}", re.ASCII)
_BASE64URL = re.compile(r"[A-Za-z0-9_-]*={0,2}", re.ASCII)
_OPENER = build_opener(NoRedirect())


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    mailbox: str
    scopes: frozenset[str]
    token: str = field(repr=False)


def _get(path, query, token):
    request = Request(ORIGIN + path + "?" + urlencode(query), method="GET", headers={
        "Accept": "application/json", "Authorization": "Bearer " + token,
    })
    try:
        with _OPENER.open(request, timeout=15) as response:
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("gmail_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"gmail_http_{status}") from None
    except ProviderError:
        raise
    except (ValueError, RecursionError):
        raise ProviderError("gmail_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("gmail_transport_error") from None


def _binding(subject, client, operation, resolve):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("gmail_authority_unavailable") from None
    allowed_scopes = BODY_READ_SCOPES if operation == READ_THREAD_TEXT else READ_SCOPES
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not isinstance(binding.connection_id, str) or not binding.connection_id
            or type(binding.generation) is not int or binding.generation < 1
            or not isinstance(binding.mailbox, str) or not _MAILBOX.fullmatch(binding.mailbox)
            or not isinstance(binding.scopes, frozenset) or allowed_scopes.isdisjoint(binding.scopes)
            or not isinstance(binding.token, str) or not binding.token
            or any(not 33 <= ord(char) <= 126 for char in binding.token)):
        raise ProviderError("gmail_not_authorized")
    return binding


def _id(value):
    if not isinstance(value, str) or value in (".", "..") or not _ID.fullmatch(value):
        raise ProviderError("gmail_invalid_id")
    return value


def _page_token(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 4096 or not value.isprintable():
        raise ProviderError("gmail_invalid_page_token")
    return value


def _list_threads(response, limit):
    rows = response.get("threads", [])
    if not isinstance(rows, list) or len(rows) > limit or any(not isinstance(row, dict) for row in rows):
        raise ProviderError("gmail_invalid_page")
    token = response.get("nextPageToken")
    return {
        "threads": [{"thread_id": _id(row.get("id")),
                     "snippet": row["snippet"][:512] if isinstance(row.get("snippet"), str) else None}
                    for row in rows],
        "next_page_token": _page_token(token) if token not in (None, "") else None,
    }


def _thread_metadata(response, thread_id):
    rows = response.get("messages")
    if response.get("id") != thread_id or not isinstance(rows, list) or not rows:
        raise ProviderError("gmail_invalid_thread")
    messages = []
    visible_inbox = False
    for row in rows:
        if not isinstance(row, dict) or row.get("threadId") != thread_id:
            raise ProviderError("gmail_invalid_thread")
        labels = row.get("labelIds", [])
        if not isinstance(labels, list) or any(not isinstance(label, str) for label in labels):
            raise ProviderError("gmail_invalid_thread")
        if "TRASH" in labels or "SPAM" in labels:
            continue
        visible_inbox |= "INBOX" in labels
        payload = row.get("payload")
        headers = payload.get("headers", []) if isinstance(payload, dict) else []
        if not isinstance(headers, list):
            raise ProviderError("gmail_invalid_thread")
        values = {name.lower(): None for name in MESSAGE_HEADERS}
        for header in headers:
            if isinstance(header, dict) and isinstance(header.get("name"), str):
                name, value = header["name"].lower(), header.get("value")
                if name in values and values[name] is None and isinstance(value, str):
                    values[name] = value[:1024]
        messages.append({"message_id": _id(row.get("id")), **values})
    if not visible_inbox:
        raise ProviderError("gmail_thread_not_in_inbox")
    return {"thread_id": thread_id, "messages": messages}


def _mime_headers(part):
    headers = part.get("headers", [])
    if not isinstance(headers, list) or len(headers) > 128:
        raise ProviderError("gmail_invalid_mime")
    parsed = Message()
    for header in headers:
        if not isinstance(header, dict) or not isinstance(header.get("name"), str):
            raise ProviderError("gmail_invalid_mime")
        name = header["name"].lower()
        if name in _MIME_HEADERS:
            value = header.get("value")
            if name in parsed or not isinstance(value, str) or len(value) > 2048:
                raise ProviderError("gmail_invalid_mime")
            parsed[name] = value
    return parsed


def _decode_text(body, charset):
    size, encoded = body.get("size", 0), body.get("data", "")
    if type(size) is not int or size < 0 or not isinstance(encoded, str):
        raise ProviderError("gmail_invalid_mime")
    if size > MAX_PART_BYTES or len(encoded) > 4 * ((MAX_PART_BYTES + 2) // 3):
        raise ProviderError("gmail_mime_limit")
    if not _BASE64URL.fullmatch(encoded) or ("=" in encoded and len(encoded) % 4):
        raise ProviderError("gmail_invalid_mime")
    try:
        raw = b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
    except ValueError:
        raise ProviderError("gmail_invalid_mime") from None
    if len(raw) != size:
        raise ProviderError("gmail_invalid_mime")
    try:
        codec = lookup(charset or "utf-8").name
    except (LookupError, ValueError):
        raise ProviderError("gmail_unsupported_text_charset") from None
    if codec not in _TEXT_CODECS:
        raise ProviderError("gmail_unsupported_text_charset")
    try:
        return raw.decode(codec)
    except UnicodeError:
        raise ProviderError("gmail_invalid_mime") from None


def _plain_text(payload):
    pending = [(payload, 1)]
    visited = 0
    paragraphs = []
    while pending:
        part, depth = pending.pop()
        visited += 1
        if not isinstance(part, dict):
            raise ProviderError("gmail_invalid_mime")
        mime_type = part.get("mimeType")
        filename = part.get("filename", "")
        body = part.get("body", {})
        if not isinstance(mime_type, str) or not mime_type or not isinstance(filename, str) or not isinstance(body, dict):
            raise ProviderError("gmail_invalid_mime")
        attachment_id = body.get("attachmentId", "")
        if not isinstance(attachment_id, str):
            raise ProviderError("gmail_invalid_mime")
        if filename or attachment_id:
            continue
        mime_type = mime_type.lower()
        if mime_type != "text/plain" and not mime_type.startswith("multipart/"):
            continue
        headers = _mime_headers(part)
        if (headers.get_content_disposition() not in (None, "inline") or headers.get_filename() is not None
                or "content-id" in headers or "content-location" in headers):
            continue
        content_type = headers.get("content-type")
        if content_type is not None and content_type.partition(";")[0].strip().lower() != mime_type:
            raise ProviderError("gmail_invalid_mime")
        parts = part.get("parts", [])
        if not isinstance(parts, list):
            raise ProviderError("gmail_invalid_mime")
        if mime_type.startswith("multipart/"):
            if parts and (depth >= MAX_MIME_DEPTH or visited + len(pending) + len(parts) > MAX_MIME_PARTS):
                raise ProviderError("gmail_mime_limit")
            pending.extend((child, depth + 1) for child in reversed(parts))
        else:
            if parts:
                raise ProviderError("gmail_invalid_mime")
            text = _decode_text(body, headers.get_content_charset())
            if text:
                paragraphs.append(text)
    return "\n\n".join(paragraphs)


def _is_inbox_message(row, thread_id):
    if not isinstance(row, dict) or row.get("threadId") != thread_id:
        raise ProviderError("gmail_invalid_thread")
    labels = row.get("labelIds", [])
    if not isinstance(labels, list) or any(not isinstance(label, str) for label in labels):
        raise ProviderError("gmail_invalid_thread")
    return "INBOX" in labels and {"SPAM", "TRASH", "DRAFT"}.isdisjoint(labels)


def _thread_text(thread_id, request):
    thread = request(f"threads/{thread_id}", [
        ("format", "metadata"), ("fields", "id,messages(id,threadId,labelIds)"),
    ])
    rows = thread.get("messages")
    if thread.get("id") != thread_id or not isinstance(rows, list) or not rows:
        raise ProviderError("gmail_invalid_thread")
    if len(rows) > MAX_THREAD_MESSAGES:
        raise ProviderError("gmail_thread_too_large")
    eligible, seen = [], set()
    for row in rows:
        in_inbox = _is_inbox_message(row, thread_id)
        message_id = _id(row.get("id"))
        if message_id in seen:
            raise ProviderError("gmail_invalid_thread")
        seen.add(message_id)
        if in_inbox:
            eligible.append(message_id)
    if not eligible:
        raise ProviderError("gmail_thread_not_in_inbox")

    messages = []
    for message_id in eligible[-MAX_TEXT_MESSAGES:]:
        row = request(f"messages/{message_id}", [
            ("format", "full"),
            ("fields", "id,threadId,labelIds,payload(mimeType,filename,headers(name,value),"
                       "body(attachmentId,size,data),parts)"),
        ])
        in_inbox = _is_inbox_message(row, thread_id)
        if row.get("id") != message_id:
            raise ProviderError("gmail_invalid_thread")
        if not in_inbox:
            raise ProviderError("gmail_message_not_in_inbox")
        text = _plain_text(row.get("payload"))
        messages.append({"message_id": message_id, "untrusted_text": text[:MAX_MESSAGE_TEXT] if text else None,
                         "text_truncated": len(text) > MAX_MESSAGE_TEXT})
    return {"thread_id": thread_id, "messages": messages, "messages_truncated": len(eligible) > MAX_TEXT_MESSAGES}


def execute(subject, client, operation, args, *, resolve, get=_get):
    """Use the dispatcher's current subject/client and resolved Google mailbox."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("gmail_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("gmail_unsupported_operation")
    if operation == LIST_THREADS:
        if set(args) - {"limit", "page_token"}:
            raise ProviderError("gmail_invalid_arguments")
        limit = args.get("limit", 20)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ProviderError("gmail_invalid_limit")
        query = [("labelIds", "INBOX"), ("includeSpamTrash", "false"), ("maxResults", limit),
                 ("fields", "nextPageToken,threads(id,snippet)")]
        if "page_token" in args:
            query.append(("pageToken", _page_token(args["page_token"])))
    else:
        if set(args) != {"thread_id"}:
            raise ProviderError("gmail_invalid_arguments")
        thread_id = _id(args["thread_id"])

    binding = None

    def request(resource, query):
        nonlocal binding
        current = _binding(subject, client, operation, resolve)
        if binding is not None and current != binding:
            raise ProviderError("gmail_authority_changed")
        binding = current
        path = f"/gmail/v1/users/{quote(binding.mailbox, safe='')}/{resource}"
        try:
            response = get(path, query, binding.token)
        finally:
            if _binding(subject, client, operation, resolve) != binding:
                raise ProviderError("gmail_authority_changed")
        if not isinstance(response, dict) or "error" in response:
            raise ProviderError("gmail_invalid_response")
        return response

    if operation == LIST_THREADS:
        return _list_threads(request("threads", query), limit)
    if operation == READ_THREAD_TEXT:
        return _thread_text(thread_id, request)
    query = [("format", "metadata"), ("fields", "id,messages(id,threadId,labelIds,payload(headers))")]
    query.extend(("metadataHeaders", header) for header in MESSAGE_HEADERS)
    return _thread_metadata(request(f"threads/{thread_id}", query), thread_id)
