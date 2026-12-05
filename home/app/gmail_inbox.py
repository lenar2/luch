"""Read Gmail Inbox metadata through the existing account-scoped Core."""

from dataclasses import dataclass, field
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from .core_mcp import NoRedirect


LIST_THREADS = "gmail_list_inbox_threads"
READ_THREAD = "gmail_read_inbox_thread"
OPERATIONS = frozenset((LIST_THREADS, READ_THREAD))
METADATA = "https://www.googleapis.com/auth/gmail.metadata"
READ_SCOPES = frozenset((METADATA, "https://www.googleapis.com/auth/gmail.readonly",
                         "https://www.googleapis.com/auth/gmail.modify", "https://mail.google.com/"))
ORIGIN = "https://gmail.googleapis.com"
MAX_BODY = 1024 * 1024
MESSAGE_HEADERS = ("From", "Subject", "Date")
_MAILBOX = re.compile(r"[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,253}", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9._~-]{1,512}", re.ASCII)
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
    except ValueError:
        raise ProviderError("gmail_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("gmail_transport_error") from None


def _binding(subject, client, operation, resolve):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("gmail_authority_unavailable") from None
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not isinstance(binding.connection_id, str) or not binding.connection_id
            or type(binding.generation) is not int or binding.generation < 1
            or not isinstance(binding.mailbox, str) or not _MAILBOX.fullmatch(binding.mailbox)
            or not isinstance(binding.scopes, frozenset) or READ_SCOPES.isdisjoint(binding.scopes)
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
        suffix = ""
        query = [("labelIds", "INBOX"), ("includeSpamTrash", "false"), ("maxResults", limit),
                 ("fields", "nextPageToken,threads(id,snippet)")]
        if "page_token" in args:
            query.append(("pageToken", _page_token(args["page_token"])))
    else:
        if set(args) != {"thread_id"}:
            raise ProviderError("gmail_invalid_arguments")
        thread_id = _id(args["thread_id"])
        suffix = "/" + thread_id
        query = [("format", "metadata"), ("fields", "id,messages(id,threadId,labelIds,payload(headers))")]
        query.extend(("metadataHeaders", header) for header in MESSAGE_HEADERS)

    binding = _binding(subject, client, operation, resolve)
    path = f"/gmail/v1/users/{quote(binding.mailbox, safe='')}/threads{suffix}"
    response = get(path, query, binding.token)
    if _binding(subject, client, operation, resolve) != binding:
        raise ProviderError("gmail_authority_changed")
    if not isinstance(response, dict) or "error" in response:
        raise ProviderError("gmail_invalid_response")
    if operation == LIST_THREADS:
        return _list_threads(response, limit)
    return _thread_metadata(response, thread_id)
