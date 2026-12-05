"""Read an owned Google Doc through the existing Google Drive connection."""

from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from . import google_drive_metadata as drive
from .core_mcp import NoRedirect


READ_DOCUMENT = "google_docs_read_owned_document"
DOCS_SCOPE = "https://www.googleapis.com/auth/documents.readonly"
DOCUMENT_MIME = "application/vnd.google-apps.document"
ORIGIN = "https://docs.googleapis.com"
DOCUMENT_FIELDS = "documentId,title,tabs(tabProperties(tabId,title),documentTab(body(content)),childTabs)"
MAX_BODY = 1024 * 1024
MAX_TEXT = 12_000
MAX_TABS = 100
_FILE_ID = re.compile(r"[A-Za-z0-9._~-]{1,512}", re.ASCII)
_OPENER = build_opener(NoRedirect())


class ProviderError(RuntimeError):
    pass


def _get(path, query, token):
    request = Request(ORIGIN + path + "?" + urlencode(query), method="GET", headers={
        "Accept": "application/json", "Authorization": "Bearer " + token,
    })
    try:
        with _OPENER.open(request, timeout=8) as response:
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ProviderError("docs_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"docs_http_{status}") from None
    except ProviderError:
        raise
    except (ValueError, RecursionError):
        raise ProviderError("docs_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("docs_transport_error") from None


def _objects(container, key):
    entries = container.get(key, []) if isinstance(container, dict) else None
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise ProviderError("docs_invalid_document")
    return entries


def _text_runs(container):
    for element in _objects(container, "content"):
        if "paragraph" in element:
            for part in _objects(element["paragraph"], "elements"):
                if "textRun" in part:
                    run = part["textRun"]
                    content = run.get("content") if isinstance(run, dict) else None
                    if not isinstance(content, str):
                        raise ProviderError("docs_invalid_document")
                    yield content
        elif "table" in element:
            for row in _objects(element["table"], "tableRows"):
                for cell in _objects(row, "tableCells"):
                    yield from _text_runs(cell)
        elif "tableOfContents" in element:
            yield from _text_runs(element["tableOfContents"])


def _body_text(body, limit):
    chunks = []
    remaining = limit
    for content in _text_runs(body):
        if len(content) > remaining:
            chunks.append(content[:remaining])
            return "".join(chunks), True
        chunks.append(content)
        remaining -= len(content)
    return "".join(chunks), False


def _title(value):
    return value[:1024] if isinstance(value, str) else None


def _document(response, document_id, limit):
    if not isinstance(response, dict) or "error" in response or response.get("documentId") != document_id:
        raise ProviderError("docs_invalid_document")
    pending = [(None, tab) for tab in reversed(_objects(response, "tabs"))]
    if not pending:
        raise ProviderError("docs_invalid_document")
    tabs = []
    seen = set()
    truncated = False
    while pending and len(tabs) < MAX_TABS:
        parent_id, tab = pending.pop()
        properties = tab.get("tabProperties")
        tab_id = properties.get("tabId") if isinstance(properties, dict) else None
        if not isinstance(tab_id, str) or not 1 <= len(tab_id) <= 512 or not tab_id.isprintable() or tab_id in seen:
            raise ProviderError("docs_invalid_document")
        seen.add(tab_id)
        doc_tab = tab.get("documentTab")
        body = doc_tab.get("body") if isinstance(doc_tab, dict) else None
        text, clipped = _body_text(body, limit)
        limit -= len(text)
        truncated |= clipped
        tabs.append({"tab_id": tab_id, "parent_tab_id": parent_id, "title": _title(properties.get("title")),
                     "text": text, "truncated": clipped})
        pending.extend((tab_id, child) for child in reversed(_objects(tab, "childTabs")))
    return {"document_id": document_id, "title": _title(response.get("title")), "tabs": tabs,
            "truncated": truncated or bool(pending)}


def execute(subject, client, operation, args, *, resolve, get=_get, drive_get=None):
    """Use the dispatcher's current subject/client and the same Google access token."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("docs_not_authorized")
    if operation != READ_DOCUMENT or not isinstance(args, dict):
        raise ProviderError("docs_unsupported_operation")
    if set(args) - {"document_id", "max_chars"}:
        raise ProviderError("docs_invalid_arguments")
    document_id = args.get("document_id")
    if not isinstance(document_id, str) or document_id in (".", "..", "root") or not _FILE_ID.fullmatch(document_id):
        raise ProviderError("docs_invalid_document_id")
    limit = args.get("max_chars", 8_000)
    if type(limit) is not int or not 1 <= limit <= MAX_TEXT:
        raise ProviderError("docs_invalid_limit")

    def current():
        try:
            binding = resolve(subject, client, operation)
        except Exception:
            raise ProviderError("docs_authority_unavailable") from None
        if (not isinstance(binding, drive.Binding) or binding.subject != subject or binding.client != client
                or not isinstance(binding.scopes, frozenset) or not {DOCS_SCOPE, drive.METADATA_SCOPE} <= binding.scopes):
            raise ProviderError("docs_not_authorized")
        return binding

    original = current()

    def unchanged():
        if current() != original:
            raise ProviderError("docs_authority_changed")
        return original

    # Drive supplies ownership proof under the original Docs grant.
    ownership_options = {"resolve": lambda _subject, _client, _operation: unchanged()}
    if drive_get is not None:
        ownership_options["get"] = drive_get

    def verify_ownership():
        try:
            reply = drive.execute(subject, client, drive.GET_FILE, {"file_id": document_id}, **ownership_options)
        except drive.ProviderError:
            raise ProviderError("docs_ownership_unavailable") from None
        if reply["file"]["mime_type"] != DOCUMENT_MIME:
            raise ProviderError("docs_not_native_document")

    verify_ownership()
    unchanged()
    response = get(f"/v1/documents/{quote(document_id, safe='')}", {
        "includeTabsContent": "true", "suggestionsViewMode": "PREVIEW_WITHOUT_SUGGESTIONS", "fields": DOCUMENT_FIELDS,
    }, original.token)
    unchanged()
    result = _document(response, document_id, limit)
    verify_ownership()
    return result
