"""Read a selected amoCRM/Kommo lead, its linked contacts, and its tasks."""

from dataclasses import dataclass, field
from http.client import HTTPException
from itertools import islice
import json
import re
from time import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from . import unified_inbox as inbox
from .core_mcp import NoRedirect


READ_LEAD = "kommo_read_lead"
READ_CONTACT = "kommo_read_linked_contact"
LIST_LEAD_TASKS = "kommo_list_lead_tasks"
OPERATIONS = frozenset((READ_LEAD, READ_CONTACT, LIST_LEAD_TASKS))
PROVIDER = "kommo"
ACCOUNT_PATH = "/api/v4/account"
TASKS_PATH = "/api/v4/tasks"
MAX_BODY = 1024 * 1024
MAX_CONTACT_REFS = 50
MAX_TEXT = 512
MAX_TASK_PAGE = 1000
MAX_TASK_LIMIT = 50
DEFAULT_TASK_LIMIT = 20
MAX_ID = 2**63 - 1
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:amocrm\.ru|kommo\.com)", re.ASCII)
_DECIMAL_ID = re.compile(r"[1-9][0-9]{0,18}", re.ASCII)
_OPENER = build_opener(NoRedirect())
_ID_SCHEMA = {"type": "string", "pattern": "^" + _DECIMAL_ID.pattern + "$"}
_REF_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"provider": {"enum": [PROVIDER]}, "id": _ID_SCHEMA,
                              "connection": {"type": "string", "pattern": "^[0-9a-f]{64}$"}},
               "required": ["provider", "id", "connection"]}
DESCRIPTORS = {
    READ_LEAD: {"title": "Read a CRM lead",
                "description": "Read metadata and linked contact references for one selected amoCRM or Kommo lead.",
                "inputSchema": {"type": "object", "additionalProperties": False,
                                "properties": {"lead_id": _ID_SCHEMA}, "required": ["lead_id"]},
                "annotations": {"readOnlyHint": True}},
    READ_CONTACT: {"title": "Read a linked CRM contact",
                   "description": "Read contact metadata for a contact linked to the selected CRM lead.",
                   "inputSchema": {"type": "object", "additionalProperties": False,
                                   "properties": {"lead": _REF_SCHEMA, "contact_id": _ID_SCHEMA},
                                   "required": ["lead", "contact_id"]},
                   "annotations": {"readOnlyHint": True}},
    LIST_LEAD_TASKS: {"title": "List tasks for a CRM lead",
                      "description": "Read one page of tasks attached to the selected amoCRM or Kommo lead.",
                      "inputSchema": {"type": "object", "additionalProperties": False,
                                      "properties": {
                                          "lead": _REF_SCHEMA,
                                          "page": {"type": "integer", "minimum": 1, "maximum": MAX_TASK_PAGE,
                                                   "default": 1},
                                          "limit": {"type": "integer", "minimum": 1, "maximum": MAX_TASK_LIMIT,
                                                    "default": DEFAULT_TASK_LIMIT},
                                      }, "required": ["lead"]},
                      "annotations": {"readOnlyHint": True}},
}


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    tenant_host: str
    account_id: int
    oauth_account_data: bool
    expires_at: int
    token: str = field(repr=False)


def _get(host, path, query, token):
    url = f"https://{host}{path}" + ("?" + urlencode(query) if query else "")
    request = Request(url, method="GET", headers={
        "Accept": "application/hal+json, application/json",
        "Authorization": "Bearer " + token,
    })
    try:
        with _OPENER.open(request, timeout=10) as response:
            if response.status == 204:
                if path == TASKS_PATH:
                    return {"_embedded": {"tasks": []}}
                raise ProviderError("kommo_not_found")
            if response.status != 200:
                raise ProviderError(f"kommo_http_{response.status}")
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("kommo_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        code = {401: "kommo_provider_auth_required", 403: "kommo_provider_access_denied",
                404: "kommo_not_found", 429: "kommo_throttled"}.get(status)
        raise ProviderError(code or f"kommo_http_{status}") from None
    except (ValueError, RecursionError):
        raise ProviderError("kommo_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("kommo_transport_error") from None


def _id(value):
    if isinstance(value, str) and _DECIMAL_ID.fullmatch(value):
        value = int(value)
    return str(value) if type(value) is int and 1 <= value <= MAX_ID else None


def _binding(subject, client, operation, resolve, now):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("kommo_authority_unavailable") from None
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not inbox._text(binding.connection_id) or type(binding.generation) is not int or binding.generation < 1
            or _id(binding.account_id) is None or binding.oauth_account_data is not True
            or type(binding.expires_at) is not int or not isinstance(binding.token, str) or not binding.token
            or any(not 33 <= ord(char) <= 126 for char in binding.token)):
        raise ProviderError("kommo_not_authorized")
    if not isinstance(binding.tenant_host, str) or not _HOST.fullmatch(binding.tenant_host):
        raise ProviderError("kommo_invalid_tenant")
    if binding.expires_at <= now():
        raise ProviderError("kommo_binding_expired")
    return binding


def _verify_record(record, entity_id, account_id):
    if _id(record.get("account_id")) != account_id:
        raise ProviderError("kommo_account_mismatch")
    if _id(record.get("id")) != entity_id or record.get("is_deleted") is True:
        raise ProviderError("kommo_record_unavailable")


def _relations(record, collection):
    embedded = record.get("_embedded", {})
    entries = embedded.get(collection, []) if isinstance(embedded, dict) else None
    if not isinstance(entries, list):
        raise ProviderError("kommo_invalid_relationships")
    links = {}
    for row in entries:
        entity_id = _id(row.get("id")) if isinstance(row, dict) else None
        if entity_id is None or entity_id in links:
            raise ProviderError("kommo_invalid_relationships")
        main = row.get("is_main")
        links[entity_id] = main if type(main) is bool else None
    return links


def _metadata(record, entity_id):
    name = record.get("name")
    return {
        "id": entity_id,
        "name": name[:MAX_TEXT] if isinstance(name, str) else None,
        "responsible_user_id": _id(record.get("responsible_user_id")),
        "updated_at": inbox._epoch(record.get("updated_at")),
    }


def _lead_tasks(request, lead_ref, account_id, page, limit):
    lead_id = lead_ref["id"]
    response = request(TASKS_PATH, {
        "filter[entity_type]": "leads", "filter[entity_id][]": lead_id,
        "order[id]": "asc", "page": page, "limit": limit,
    })
    reported_page = response.get("_page", page)
    embedded = response.get("_embedded")
    rows = embedded.get("tasks") if isinstance(embedded, dict) else None
    links = response.get("_links", {})
    if (type(reported_page) is not int or reported_page != page or not isinstance(links, dict)
            or not isinstance(rows, list) or len(rows) > limit):
        raise ProviderError("kommo_invalid_task_page")
    next_link = links.get("next")
    if next_link is not None and (not isinstance(next_link, dict) or not inbox._text(next_link.get("href"), 4096)):
        raise ProviderError("kommo_invalid_task_page")
    has_more = next_link is not None

    tasks, seen = [], set()
    for row in rows:
        task_id = _id(row.get("id")) if isinstance(row, dict) else None
        if task_id is None or task_id in seen or type(row.get("is_completed")) is not bool:
            raise ProviderError("kommo_invalid_task_page")
        if _id(row.get("account_id")) != account_id:
            raise ProviderError("kommo_account_mismatch")
        if row.get("entity_type") != "leads" or _id(row.get("entity_id")) != lead_id:
            raise ProviderError("kommo_task_outside_lead")
        seen.add(task_id)
        text = row.get("text")
        tasks.append({
            "id": task_id,
            "task_type_id": _id(row.get("task_type_id")),
            "responsible_user_id": _id(row.get("responsible_user_id")),
            "is_completed": row["is_completed"],
            "complete_till": inbox._epoch(row.get("complete_till")),
            "updated_at": inbox._epoch(row.get("updated_at")),
            "text": text[:MAX_TEXT] if isinstance(text, str) else None,
            "text_truncated": isinstance(text, str) and len(text) > MAX_TEXT,
        })

    # Use the HAL link as a signal. Every request is built from the verified lead and numeric page.
    next_page = page + 1 if has_more and page < MAX_TASK_PAGE else None
    return {"provider": PROVIDER, "lead_ref": lead_ref, "page": page, "limit": limit,
            "tasks": tasks, "has_more": has_more, "next_page": next_page}


def execute(subject, client, operation, args, *, resolve, get=_get, now=time):
    """Use the dispatcher's current grant and OAuth connection on the verified CRM tenant."""
    if not inbox._text(subject) or not inbox._text(client):
        raise ProviderError("kommo_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("kommo_unsupported_operation")
    reading_lead = operation == READ_LEAD
    listing_tasks = operation == LIST_LEAD_TASKS
    if listing_tasks:
        if "lead" not in args or args.keys() - {"lead", "page", "limit"}:
            raise ProviderError("kommo_invalid_arguments")
        page = args.get("page", 1)
        limit = args.get("limit", DEFAULT_TASK_LIMIT)
        if (type(page) is not int or not 1 <= page <= MAX_TASK_PAGE
                or type(limit) is not int or not 1 <= limit <= MAX_TASK_LIMIT):
            raise ProviderError("kommo_invalid_pagination")
    elif set(args) != ({"lead_id"} if reading_lead else {"lead", "contact_id"}):
        raise ProviderError("kommo_invalid_arguments")
    if reading_lead:
        lead_id = _id(args["lead_id"])
    else:
        reference = args["lead"]
        if (not isinstance(reference, dict) or set(reference) != {"provider", "id", "connection"}
                or reference["provider"] != PROVIDER):
            raise ProviderError("kommo_invalid_lead_ref")
        lead_id = _id(reference["id"])
        if operation == READ_CONTACT:
            contact_id = _id(args["contact_id"])
            if contact_id is None:
                raise ProviderError("kommo_invalid_id")
    if lead_id is None:
        raise ProviderError("kommo_invalid_id")

    original = _binding(subject, client, operation, resolve, now)
    account_id = _id(original.account_id)
    connection = inbox._connection_ref(original, PROVIDER, [original.tenant_host, account_id])
    if not reading_lead and reference["connection"] != connection:
        raise ProviderError("kommo_stale_lead_ref")

    def unchanged():
        if _binding(subject, client, operation, resolve, now) != original:
            raise ProviderError("kommo_authority_changed")

    def request(path, query):
        unchanged()
        try:
            result = get(original.tenant_host, path, query, original.token)
        finally:
            unchanged()
        if not isinstance(result, dict) or "error" in result:
            raise ProviderError("kommo_invalid_response")
        return result

    account = request(ACCOUNT_PATH, {})
    if _id(account.get("id")) != account_id:
        raise ProviderError("kommo_account_mismatch")
    if account.get("subdomain") != original.tenant_host.split(".", 1)[0]:
        raise ProviderError("kommo_tenant_mismatch")

    lead = request(f"/api/v4/leads/{lead_id}", {} if listing_tasks else {"with": "contacts"})
    _verify_record(lead, lead_id, account_id)
    lead_ref = {"provider": PROVIDER, "id": lead_id, "connection": connection}
    if listing_tasks:
        return _lead_tasks(request, lead_ref, account_id, page, limit)

    linked_contacts = _relations(lead, "contacts")
    if reading_lead:
        metadata = {
            **_metadata(lead, lead_id),
            "pipeline_id": _id(lead.get("pipeline_id")),
            "status_id": _id(lead.get("status_id")),
        }
        contacts = [{"id": related_id, "is_main": main}
                    for related_id, main in islice(linked_contacts.items(), MAX_CONTACT_REFS)]
        return {"provider": PROVIDER, "lead_ref": lead_ref, "lead": metadata,
                "linked_contacts": contacts, "contacts_truncated": len(linked_contacts) > MAX_CONTACT_REFS}

    if contact_id not in linked_contacts:
        raise ProviderError("kommo_contact_not_linked")
    contact = request(f"/api/v4/contacts/{contact_id}", {"with": "leads"})
    _verify_record(contact, contact_id, account_id)
    if lead_id not in _relations(contact, "leads"):
        raise ProviderError("kommo_contact_not_linked")
    return {"provider": PROVIDER, "lead_ref": lead_ref, "contact": _metadata(contact, contact_id)}
