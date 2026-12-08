"""List amoCRM/Kommo leads and contacts and read their selected relationships."""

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
READ_LEAD_STATUS = "kommo_read_lead_status"
READ_CONTACT = "kommo_read_linked_contact"
LIST_CONTACT_LEADS = "kommo_list_contact_leads"
LIST_LEAD_TASKS = "kommo_list_lead_tasks"
LIST_LEAD_NOTES = "kommo_list_lead_notes"
LIST_OPEN_SALES_TASKS = "kommo_list_open_sales_tasks"
LIST_LEADS = "kommo_list_leads"
LIST_CONTACTS = "kommo_list_contacts"
OPERATIONS = frozenset((READ_LEAD, READ_LEAD_STATUS, READ_CONTACT, LIST_LEAD_TASKS, LIST_LEAD_NOTES, LIST_OPEN_SALES_TASKS,
                        LIST_LEADS, LIST_CONTACTS, LIST_CONTACT_LEADS))
PROVIDER = "kommo"
ACCOUNT_PATH = "/api/v4/account"
LEADS_PATH = "/api/v4/leads"
PIPELINES_PATH = "/api/v4/leads/pipelines"
CONTACTS_PATH = "/api/v4/contacts"
TASKS_PATH = "/api/v4/tasks"
MAX_BODY = 1024 * 1024
MAX_CONTACT_REFS = 50
MAX_CONTACT_LEADS = 5
MAX_PIPELINE_STATUSES = 100
MAX_TEXT = 512
MAX_PAGE = MAX_TASK_PAGE = 1000
MAX_LIMIT = MAX_TASK_LIMIT = 50
DEFAULT_LIMIT = DEFAULT_TASK_LIMIT = 20
MAX_OPEN_TASKS = 5
MAX_NOTE_PAGE = 10
MAX_LEAD_NOTES = 10
MAX_TASK_WINDOW_SECONDS = 31 * 86400
MAX_DUE_TIMESTAMP = 253402300800 - 1
MAX_QUERY = MAX_LEAD_QUERY = 128
MAX_ID = 2**63 - 1
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:amocrm\.ru|kommo\.com)", re.ASCII)
_DECIMAL_ID = re.compile(r"[1-9][0-9]{0,18}", re.ASCII)
_LEAD_NOTES_PATH = re.compile(rf"{LEADS_PATH}/{_DECIMAL_ID.pattern}/notes", re.ASCII)
_OPENER = build_opener(NoRedirect())
_LIST_COLLECTIONS = {LEADS_PATH: "leads", CONTACTS_PATH: "contacts", TASKS_PATH: "tasks"}
_ID_SCHEMA = {"type": "string", "pattern": "^" + _DECIMAL_ID.pattern + "$"}
_REF_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"provider": {"enum": [PROVIDER]}, "id": _ID_SCHEMA,
                              "connection": {"type": "string", "pattern": "^[0-9a-f]{64}$"}},
               "required": ["provider", "id", "connection"]}
_CONTACT_REF_SCHEMA = {**_REF_SCHEMA,
                       "properties": {**_REF_SCHEMA["properties"], "entity": {"enum": ["contact"]}},
                       "required": [*_REF_SCHEMA["required"], "entity"]}
_PAGE_FIELDS = {
    "page": {"type": "integer", "minimum": 1, "maximum": MAX_PAGE, "default": 1},
    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT, "default": DEFAULT_LIMIT},
}
_DUE_SCHEMA = {"type": "integer", "minimum": 0, "maximum": MAX_DUE_TIMESTAMP}
_DISCOVERY_FIELDS = {**_PAGE_FIELDS, "query": {"type": "string", "minLength": 1, "maxLength": MAX_QUERY}}
DESCRIPTORS = {
    LIST_LEADS: {"title": "List CRM leads",
                 "description": "Read one page of amoCRM or Kommo leads, optionally with a search query.",
                 "inputSchema": {"type": "object", "additionalProperties": False,
                                 "properties": _DISCOVERY_FIELDS},
                 "annotations": {"readOnlyHint": True}},
    LIST_CONTACTS: {"title": "List CRM contacts",
                    "description": "Read contact IDs, display names and update times from one page of amoCRM or Kommo contacts.",
                    "inputSchema": {"type": "object", "additionalProperties": False,
                                    "properties": _DISCOVERY_FIELDS},
                    "annotations": {"readOnlyHint": True}},
    LIST_CONTACT_LEADS: {"title": "List deals linked to a CRM contact",
                         "description": "Read metadata for up to five amoCRM or Kommo leads that confirm a link "
                                        "to the selected contact.",
                         "inputSchema": {"type": "object", "additionalProperties": False,
                                         "properties": {"contact": _CONTACT_REF_SCHEMA,
                                                        "limit": {"type": "integer", "minimum": 1,
                                                                  "maximum": MAX_CONTACT_LEADS,
                                                                  "default": MAX_CONTACT_LEADS}},
                                         "required": ["contact"]},
                         "annotations": {"readOnlyHint": True}},
    READ_LEAD: {"title": "Read a CRM lead",
                "description": "Read metadata and linked contact references for one selected amoCRM or Kommo lead.",
                "inputSchema": {"type": "object", "additionalProperties": False,
                                "properties": {"lead_id": _ID_SCHEMA}, "required": ["lead_id"]},
                "annotations": {"readOnlyHint": True}},
    READ_LEAD_STATUS: {"title": "Read the current CRM lead status",
                       "description": "Read the pipeline and status names for one selected amoCRM or Kommo lead.",
                       "inputSchema": {"type": "object", "additionalProperties": False,
                                       "properties": {"lead": _REF_SCHEMA}, "required": ["lead"]},
                       "annotations": {"readOnlyHint": True}},
    READ_CONTACT: {"title": "Read a linked CRM contact",
                   "description": "Read contact metadata for a contact linked to the selected CRM lead.",
                   "inputSchema": {"type": "object", "additionalProperties": False,
                                   "properties": {"lead": _REF_SCHEMA, "contact_id": _ID_SCHEMA,
                                                  "contact": _CONTACT_REF_SCHEMA},
                                   "required": ["lead"],
                                   "oneOf": [{"required": ["contact_id"]}, {"required": ["contact"]}]},
                   "annotations": {"readOnlyHint": True}},
    LIST_LEAD_TASKS: {"title": "List tasks for a CRM lead",
                      "description": "Read one page of tasks attached to the selected amoCRM or Kommo lead.",
                      "inputSchema": {"type": "object", "additionalProperties": False,
                                      "properties": {"lead": _REF_SCHEMA, **_PAGE_FIELDS}, "required": ["lead"]},
                      "annotations": {"readOnlyHint": True}},
    LIST_LEAD_NOTES: {"title": "Read recent CRM lead notes",
                      "description": "Read one bounded page of ordinary text notes with a CRM user author "
                                     "for the selected amoCRM or Kommo lead, newest updates first.",
                      "inputSchema": {"type": "object", "additionalProperties": False,
                                      "properties": {"lead": _REF_SCHEMA,
                                                     "page": {"type": "integer", "minimum": 1,
                                                              "maximum": MAX_NOTE_PAGE, "default": 1},
                                                     "limit": {"type": "integer", "minimum": 1,
                                                               "maximum": MAX_LEAD_NOTES, "default": MAX_LEAD_NOTES}},
                                      "required": ["lead"]},
                      "annotations": {"readOnlyHint": True}},
    LIST_OPEN_SALES_TASKS: {"title": "Find open CRM sales tasks by deadline",
                           "description": "Read one bounded page of open tasks attached to amoCRM or Kommo leads, "
                                          "limited to a deadline window. Follow next_page for more provider pages.",
                           "inputSchema": {"type": "object", "additionalProperties": False,
                                           "properties": {**_PAGE_FIELDS, "due_from": _DUE_SCHEMA, "due_to": _DUE_SCHEMA,
                                                          "limit": {"type": "integer", "minimum": 1,
                                                                    "maximum": MAX_OPEN_TASKS, "default": MAX_OPEN_TASKS}},
                                           "required": ["due_from", "due_to"]},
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
                collection = _LIST_COLLECTIONS.get(path)
                if _LEAD_NOTES_PATH.fullmatch(path):
                    collection = "notes"
                if collection is not None:
                    return {"_embedded": {collection: []}}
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


def _lead_metadata(lead, lead_id):
    return {
        **_metadata(lead, lead_id),
        "pipeline_id": _id(lead.get("pipeline_id")),
        "status_id": _id(lead.get("status_id")),
    }


def _record_ref(entity_id, connection):
    return {"provider": PROVIDER, "id": entity_id, "connection": connection}


def _pagination(args, *, max_page=MAX_PAGE, max_limit=MAX_LIMIT):
    page = args.get("page", 1)
    limit = args.get("limit", min(DEFAULT_LIMIT, max_limit))
    if (type(page) is not int or not 1 <= page <= max_page
            or type(limit) is not int or not 1 <= limit <= max_limit):
        raise ProviderError("kommo_invalid_pagination")
    return page, limit


def _deadline_window(args):
    start, end = args.get("due_from"), args.get("due_to")
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= MAX_DUE_TIMESTAMP
            or end - start > MAX_TASK_WINDOW_SECONDS):
        raise ProviderError("kommo_invalid_task_window")
    return start, end


def _collection_page(response, collection, page, limit, error, *, max_page=MAX_PAGE):
    reported_page = response.get("_page", page)
    embedded = response.get("_embedded")
    rows = embedded.get(collection) if isinstance(embedded, dict) else None
    links = response.get("_links", {})
    if (type(reported_page) is not int or reported_page != page or not isinstance(links, dict)
            or not isinstance(rows, list) or len(rows) > limit):
        raise ProviderError(error)
    next_link = links.get("next")
    if next_link is not None and (not isinstance(next_link, dict) or not inbox._text(next_link.get("href"), 4096)):
        raise ProviderError(error)
    has_more = next_link is not None
    # Use the HAL link as a signal. All destinations are built from the current verified binding.
    next_page = page + 1 if has_more and page < max_page else None
    return rows, {"page": page, "limit": limit, "has_more": has_more, "next_page": next_page}


def _record_list(request, path, account_id, connection, page, limit, query):
    listing_contacts = path == CONTACTS_PATH
    collection = _LIST_COLLECTIONS[path]
    error = "kommo_invalid_contact_page" if listing_contacts else "kommo_invalid_lead_page"
    params = {"order[id]": "asc", "page": page, "limit": limit}
    if query is not None:
        params["query"] = query
    rows, pagination = _collection_page(request(path, params), collection, page, limit, error)
    records, seen = [], set()
    for row in rows:
        entity_id = _id(row.get("id")) if isinstance(row, dict) else None
        if entity_id is None or entity_id in seen:
            raise ProviderError(error)
        _verify_record(row, entity_id, account_id)
        seen.add(entity_id)
        ref = _record_ref(entity_id, connection)
        if listing_contacts:
            name = row.get("name")
            records.append({
                "id": entity_id,
                "name": name[:MAX_TEXT] if isinstance(name, str) else None,
                "updated_at": inbox._epoch(row.get("updated_at")),
                "contact_ref": {**ref, "entity": "contact"},
            })
        else:
            records.append({**_lead_metadata(row, entity_id), "lead_ref": ref})
    return {"provider": PROVIDER, collection: records, **pagination}


def _contact_leads(request, contact_id, account_id, connection, limit):
    contact = request(f"{CONTACTS_PATH}/{contact_id}", {"with": "leads"})
    _verify_record(contact, contact_id, account_id)
    linked_leads = _relations(contact, "leads")

    leads = []
    for lead_id in islice(linked_leads, limit):
        lead = request(f"{LEADS_PATH}/{lead_id}", {"with": "contacts"})
        _verify_record(lead, lead_id, account_id)
        if contact_id not in _relations(lead, "contacts"):
            raise ProviderError("kommo_contact_not_linked")
        leads.append({**_lead_metadata(lead, lead_id), "lead_ref": _record_ref(lead_id, connection)})

    contact_ref = {**_record_ref(contact_id, connection), "entity": "contact"}
    return {"provider": PROVIDER, "contact_ref": contact_ref, "leads": leads,
            "leads_truncated": len(linked_leads) > limit}


def _lead_tasks(request, lead_ref, account_id, page, limit):
    lead_id = lead_ref["id"]
    response = request(TASKS_PATH, {
        "filter[entity_type]": "leads", "filter[entity_id][]": lead_id,
        "order[id]": "asc", "page": page, "limit": limit,
    })
    rows, pagination = _collection_page(response, "tasks", page, limit, "kommo_invalid_task_page")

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

    return {"provider": PROVIDER, "lead_ref": lead_ref, "tasks": tasks, **pagination}


def _lead_notes(request, lead_ref, account_id, page, limit):
    lead_id = lead_ref["id"]
    response = request(f"{LEADS_PATH}/{lead_id}/notes", {
        "filter[note_type][]": "common", "order[updated_at]": "desc", "page": page, "limit": limit,
    })
    error = "kommo_invalid_lead_note_page"
    rows, pagination = _collection_page(response, "notes", page, limit, error, max_page=MAX_NOTE_PAGE)
    notes, seen = [], set()
    for row in rows:
        note_id = _id(row.get("id")) if isinstance(row, dict) else None
        if note_id is None or note_id in seen:
            raise ProviderError(error)
        _verify_record(row, note_id, account_id)
        if _id(row.get("entity_id")) != lead_id or row.get("entity_type", "lead") not in ("lead", "leads"):
            raise ProviderError("kommo_note_outside_lead")
        if row.get("note_type") != "common":
            raise ProviderError("kommo_note_filter_mismatch")
        seen.add(note_id)
        if _id(row.get("created_by")) is None:
            continue

        params = row.get("params")
        text = params.get("text") if isinstance(params, dict) else None
        created_at = inbox._epoch(row.get("created_at"))
        updated_at = inbox._epoch(row.get("updated_at"))
        if not isinstance(text, str) or created_at is None or updated_at is None:
            raise ProviderError(error)
        text = text.strip()
        if text:
            notes.append({"id": note_id, "created_at": created_at, "updated_at": updated_at,
                          "text": text[:MAX_TEXT], "text_truncated": len(text) > MAX_TEXT})

    return {"provider": PROVIDER, "lead_ref": lead_ref, "notes": notes, "scanned": len(rows), **pagination}


def _open_sales_tasks(request, account_id, connection, page, limit, window, as_of):
    start, end = window
    response = request(TASKS_PATH, {"filter[is_completed]": 0, "filter[entity_type]": "leads",
                                    "order[complete_till]": "asc", "page": page, "limit": limit})
    error = "kommo_invalid_open_task_page"
    rows, pagination = _collection_page(response, "tasks", page, limit, error)
    selected, seen = [], set()
    for row in rows:
        task_id = _id(row.get("id")) if isinstance(row, dict) else None
        if task_id is None or task_id in seen:
            raise ProviderError(error)
        _verify_record(row, task_id, account_id)
        if row.get("entity_type") != "leads" or row.get("is_completed") is not False:
            raise ProviderError("kommo_open_sales_filter_mismatch")
        lead_id, due = _id(row.get("entity_id")), row.get("complete_till")
        if lead_id is None or type(due) is not int or not 0 <= due <= MAX_DUE_TIMESTAMP:
            raise ProviderError(error)
        seen.add(task_id)
        if start <= due < end:
            selected.append((task_id, lead_id, due, row.get("text")))

    tasks, lead_refs = [], {}
    for task_id, lead_id, due, text in selected:
        if lead_id not in lead_refs:
            lead = request(f"{LEADS_PATH}/{lead_id}", {})
            _verify_record(lead, lead_id, account_id)
            lead_refs[lead_id] = _record_ref(lead_id, connection)
        tasks.append({
            "task_ref": {**_record_ref(task_id, connection), "entity": "task"},
            "lead_ref": lead_refs[lead_id],
            "complete_till": due,
            "due_state": "overdue" if due < as_of else "upcoming",
            "text": text[:MAX_TEXT] if isinstance(text, str) else None,
            "text_truncated": isinstance(text, str) and len(text) > MAX_TEXT,
        })
    return {"provider": PROVIDER, "tasks": tasks, "scanned": len(rows),
            "due_from": start, "due_to": end, "as_of": as_of, **pagination}


def _read_lead_status(request, lead, lead_ref, account_id):
    pipeline_id = _id(lead.get("pipeline_id"))
    status_id = _id(lead.get("status_id"))
    if pipeline_id is None or status_id is None:
        raise ProviderError("kommo_lead_status_unavailable")

    pipeline = request(f"{PIPELINES_PATH}/{pipeline_id}", {})
    _verify_record(pipeline, pipeline_id, account_id)
    embedded = pipeline.get("_embedded")
    rows = embedded.get("statuses") if isinstance(embedded, dict) else None
    if not isinstance(rows, list) or len(rows) > MAX_PIPELINE_STATUSES:
        raise ProviderError("kommo_invalid_pipeline_statuses")

    selected, seen = None, set()
    for row in rows:
        row_id = _id(row.get("id")) if isinstance(row, dict) else None
        if row_id is None or row_id in seen:
            raise ProviderError("kommo_invalid_pipeline_statuses")
        _verify_record(row, row_id, account_id)
        if _id(row.get("pipeline_id")) != pipeline_id:
            raise ProviderError("kommo_status_pipeline_mismatch")
        seen.add(row_id)
        if row_id == status_id:
            selected = row
    if selected is None:
        raise ProviderError("kommo_lead_status_unavailable")

    pipeline_name = pipeline.get("name")
    status_name = selected.get("name")
    if (not isinstance(pipeline_name, str) or not pipeline_name.strip()
            or not isinstance(status_name, str) or not status_name.strip()):
        raise ProviderError("kommo_invalid_status_label")
    return {"provider": PROVIDER, "lead_ref": lead_ref,
            "pipeline": {"id": pipeline_id, "name": pipeline_name[:MAX_TEXT]},
            "status": {"id": status_id, "name": status_name[:MAX_TEXT]}}


def execute(subject, client, operation, args, *, resolve, get=_get, now=time):
    """Use the dispatcher's current grant and OAuth connection on the verified CRM tenant."""
    if not inbox._text(subject) or not inbox._text(client):
        raise ProviderError("kommo_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("kommo_unsupported_operation")
    reading_lead = operation == READ_LEAD
    reading_status = operation == READ_LEAD_STATUS
    listing_records = operation in (LIST_LEADS, LIST_CONTACTS)
    listing_contact_leads = operation == LIST_CONTACT_LEADS
    listing_tasks = operation == LIST_LEAD_TASKS
    listing_notes = operation == LIST_LEAD_NOTES
    listing_open_tasks = operation == LIST_OPEN_SALES_TASKS
    if listing_records:
        if args.keys() - {"page", "limit", "query"}:
            raise ProviderError("kommo_invalid_arguments")
        page, limit = _pagination(args)
        query = None
        if "query" in args:
            value = args["query"]
            if (not isinstance(value, str) or len(value) > MAX_QUERY
                    or not value.isprintable() or not value.strip()):
                error = "kommo_invalid_contact_query" if operation == LIST_CONTACTS else "kommo_invalid_lead_query"
                raise ProviderError(error)
            query = value.strip()
    elif listing_contact_leads:
        if "contact" not in args or args.keys() - {"contact", "limit"}:
            raise ProviderError("kommo_invalid_arguments")
        limit = args.get("limit", MAX_CONTACT_LEADS)
        if type(limit) is not int or not 1 <= limit <= MAX_CONTACT_LEADS:
            raise ProviderError("kommo_invalid_contact_lead_limit")
    elif listing_tasks or listing_notes:
        if "lead" not in args or args.keys() - {"lead", "page", "limit"}:
            raise ProviderError("kommo_invalid_arguments")
        if listing_notes:
            page, limit = _pagination(args, max_page=MAX_NOTE_PAGE, max_limit=MAX_LEAD_NOTES)
        else:
            page, limit = _pagination(args)
    elif listing_open_tasks:
        if args.keys() - {"due_from", "due_to", "page", "limit"}:
            raise ProviderError("kommo_invalid_arguments")
        window = _deadline_window(args)
        page, limit = _pagination(args, max_limit=MAX_OPEN_TASKS)
    elif reading_lead and args.keys() != {"lead_id"}:
        raise ProviderError("kommo_invalid_arguments")
    elif reading_status and args.keys() != {"lead"}:
        raise ProviderError("kommo_invalid_arguments")
    elif operation == READ_CONTACT and args.keys() not in ({"lead", "contact_id"}, {"lead", "contact"}):
        raise ProviderError("kommo_invalid_arguments")
    requires_lead = not (listing_records or listing_open_tasks or listing_contact_leads)
    lead_id = reference = contact_ref = None
    if reading_lead:
        lead_id = _id(args["lead_id"])
    elif requires_lead:
        reference = args["lead"]
        if (not isinstance(reference, dict) or set(reference) != {"provider", "id", "connection"}
                or reference["provider"] != PROVIDER):
            raise ProviderError("kommo_invalid_lead_ref")
        lead_id = _id(reference["id"])
    if operation == READ_CONTACT or listing_contact_leads:
        if "contact" in args:
            contact_ref = args["contact"]
            if (not isinstance(contact_ref, dict)
                    or contact_ref.keys() != {"provider", "id", "connection", "entity"}
                    or contact_ref["provider"] != PROVIDER or contact_ref["entity"] != "contact"):
                raise ProviderError("kommo_invalid_contact_ref")
            contact_id = _id(contact_ref["id"])
        else:
            contact_id = _id(args["contact_id"])
        if contact_id is None:
            raise ProviderError("kommo_invalid_id")
    if requires_lead and lead_id is None:
        raise ProviderError("kommo_invalid_id")

    original = _binding(subject, client, operation, resolve, now)
    account_id = _id(original.account_id)
    connection = inbox._connection_ref(original, PROVIDER, [original.tenant_host, account_id])
    if reference is not None and reference["connection"] != connection:
        raise ProviderError("kommo_stale_lead_ref")
    if contact_ref is not None and contact_ref["connection"] != connection:
        raise ProviderError("kommo_stale_contact_ref")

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

    if listing_records:
        path = CONTACTS_PATH if operation == LIST_CONTACTS else LEADS_PATH
        return _record_list(request, path, account_id, connection, page, limit, query)
    if listing_open_tasks:
        return _open_sales_tasks(request, account_id, connection, page, limit, window, int(now()))
    if listing_contact_leads:
        return _contact_leads(request, contact_id, account_id, connection, limit)

    lead_query = {"with": "contacts"} if reading_lead or operation == READ_CONTACT else {}
    lead = request(f"{LEADS_PATH}/{lead_id}", lead_query)
    _verify_record(lead, lead_id, account_id)
    lead_ref = _record_ref(lead_id, connection)
    if listing_tasks:
        return _lead_tasks(request, lead_ref, account_id, page, limit)
    if listing_notes:
        return _lead_notes(request, lead_ref, account_id, page, limit)
    if reading_status:
        return _read_lead_status(request, lead, lead_ref, account_id)

    linked_contacts = _relations(lead, "contacts")
    if reading_lead:
        contacts = [{"id": related_id, "is_main": main}
                    for related_id, main in islice(linked_contacts.items(), MAX_CONTACT_REFS)]
        return {"provider": PROVIDER, "lead_ref": lead_ref, "lead": _lead_metadata(lead, lead_id),
                "linked_contacts": contacts, "contacts_truncated": len(linked_contacts) > MAX_CONTACT_REFS}

    if contact_id not in linked_contacts:
        raise ProviderError("kommo_contact_not_linked")
    contact = request(f"{CONTACTS_PATH}/{contact_id}", {"with": "leads"})
    _verify_record(contact, contact_id, account_id)
    if lead_id not in _relations(contact, "leads"):
        raise ProviderError("kommo_contact_not_linked")
    return {"provider": PROVIDER, "lead_ref": lead_ref, "contact": _metadata(contact, contact_id)}
