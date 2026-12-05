"""Read Avito Messenger using the existing Core provider connection and consent.

Core supplies resolve(subject, client, operation) from the current authenticated
dispatch and verified Avito connection. The operation arguments carry no account
identity, credentials, or permissions. This module does not register tools or
establish a provider session.
"""

from dataclasses import dataclass, field
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .core_mcp import NoRedirect


LIST_CHATS = "avito_list_chats"
READ_CHAT = "avito_read_chat"
READ_SCOPE = "messenger:read"
OPERATIONS = frozenset((LIST_CHATS, READ_CHAT))
ORIGIN = "https://api.avito.ru"
MAX_BODY = 2 * 1024 * 1024
MAX_LIMIT = 100
MAX_OFFSET = 1000
CHAT_ID = re.compile(r"[A-Za-z0-9._~-]{1,512}", re.ASCII)
AVITO_USER_ID = re.compile(r"[1-9][0-9]{0,18}", re.ASCII)
_OPENER = build_opener(NoRedirect())


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    avito_user_id: str
    scopes: frozenset[str]
    token: str = field(repr=False)


def _get(path, query, token):
    url = ORIGIN + path + ("?" + urlencode(query) if query else "")
    request = Request(url, method="GET", headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
    })
    try:
        with _OPENER.open(request, timeout=15) as response:
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("avito_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"avito_http_{status}") from None
    except ProviderError:
        raise
    except ValueError:
        raise ProviderError("avito_invalid_response") from None
    except Exception:
        raise ProviderError("avito_transport_error") from None


def _current_binding(subject, client, operation, resolve):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("avito_authority_unavailable") from None
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not binding.connection_id or type(binding.generation) is not int or binding.generation < 1
            or not isinstance(binding.avito_user_id, str) or not AVITO_USER_ID.fullmatch(binding.avito_user_id)
            or int(binding.avito_user_id) > (2**63 - 1)
            or not isinstance(binding.scopes, frozenset) or READ_SCOPE not in binding.scopes
            or not isinstance(binding.token, str) or not binding.token or not binding.token.isascii()
            or any(not 33 <= ord(char) <= 126 for char in binding.token)):
        raise ProviderError("avito_not_authorized")
    return binding


def _rows(value, limit):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(row, dict) for row in value):
        raise ProviderError("avito_invalid_page")
    return value


def _valid_chat_id(value):
    return isinstance(value, str) and value not in (".", "..") and CHAT_ID.fullmatch(value) is not None


def _chat(row):
    if not isinstance(row, dict):
        raise ProviderError("avito_invalid_chat")
    chat_id = row.get("id")
    if not _valid_chat_id(chat_id):
        raise ProviderError("avito_invalid_chat")
    context = row.get("context")
    value = context.get("value") if isinstance(context, dict) else None
    title = value.get("title") if isinstance(value, dict) else None
    users = row.get("users")
    participants = [user["name"] for user in users if isinstance(user, dict)
                    and isinstance(user.get("name"), str)] if isinstance(users, list) else []
    updated = row.get("updated")
    return {"id": chat_id, "title": title if isinstance(title, str) else None,
            "participants": participants, "updated": updated if type(updated) is int else None}


def _message(row):
    message_id = row.get("id")
    if not isinstance(message_id, str) or not message_id:
        raise ProviderError("avito_invalid_message")
    content = row.get("content")
    text = content.get("text") if isinstance(content, dict) else None
    kind, created, direction = row.get("type"), row.get("created"), row.get("direction")
    return {"id": message_id, "type": kind if isinstance(kind, str) else None,
            "text": text if isinstance(text, str) else None,
            "created": created if type(created) is int else None,
            "direction": direction if direction in ("in", "out") else None}


def execute(subject, client, operation, args, *, resolve, get=_get):
    """List chats or read one account-scoped chat without marking it read."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("avito_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("avito_unsupported_operation")
    allowed = {"limit", "offset", "chat_id"} if operation == READ_CHAT else {"limit", "offset"}
    if set(args) - allowed:
        raise ProviderError("avito_invalid_arguments")
    limit, offset = args.get("limit", 20), args.get("offset", 0)
    if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
        raise ProviderError("avito_invalid_limit")
    if type(offset) is not int or not 0 <= offset <= MAX_OFFSET:
        raise ProviderError("avito_invalid_offset")
    chat_id = args.get("chat_id")
    if operation == READ_CHAT and not _valid_chat_id(chat_id):
        raise ProviderError("avito_invalid_chat_id")

    binding = _current_binding(subject, client, operation, resolve)

    def unchanged():
        if _current_binding(subject, client, operation, resolve) != binding:
            raise ProviderError("avito_authority_changed")

    def request(path, query):
        unchanged()
        result = get(path, query, binding.token)
        unchanged()
        return result

    def next_offset(rows):
        following = offset + len(rows)
        return following if len(rows) == limit and following <= MAX_OFFSET else None

    query = {"limit": limit, "offset": offset}
    chats = f"/messenger/v2/accounts/{binding.avito_user_id}/chats"
    if operation == LIST_CHATS:
        page = request(chats, query)
        rows = _rows(page.get("chats") if isinstance(page, dict) else None, limit)
        return {"chats": [_chat(row) for row in rows], "next_offset": next_offset(rows)}

    selected = _chat(request(f"{chats}/{chat_id}", {}))
    if selected["id"] != chat_id:
        raise ProviderError("avito_chat_mismatch")
    path = f"/messenger/v3/accounts/{binding.avito_user_id}/chats/{chat_id}/messages/"
    rows = _rows(request(path, query), limit)
    return {"chat": selected, "messages": [_message(row) for row in rows], "next_offset": next_offset(rows)}
