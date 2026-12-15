"""Read private, owned Google Drive file metadata through the existing Core."""

from dataclasses import dataclass, field
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, build_opener

from .core_mcp import NoRedirect


LIST_FILES = "google_drive_list_owned_file_metadata"
GET_FILE = "google_drive_get_owned_file_metadata"
SEARCH_FILES = "google_drive_search_owned_file_metadata"
OPERATIONS = frozenset((LIST_FILES, GET_FILE, SEARCH_FILES))
METADATA_SCOPE = "https://www.googleapis.com/auth/drive.metadata.readonly"
ORIGIN = "https://www.googleapis.com"
ABOUT_PATH = "/drive/v3/about"
FILES_PATH = "/drive/v3/files"
FILE_FIELDS = "id,name,mimeType,modifiedTime,size,ownedByMe,owners(permissionId),shared,trashed,driveId"
_GOOGLE_APPS = "application/vnd.google-apps."
_WORKSPACE_EDITORS = {
    _GOOGLE_APPS + "document": "document",
    _GOOGLE_APPS + "spreadsheet": "spreadsheets",
    _GOOGLE_APPS + "presentation": "presentation",
}
MAX_BODY = 1024 * 1024
MAX_NAME_PREFIX = 128
_FILE_ID = re.compile(r"[A-Za-z0-9._~-]{1,512}", re.ASCII)
_OPENER = build_opener(NoRedirect())


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Binding:
    subject: str
    client: str
    connection_id: str
    generation: int
    drive_permission_id: str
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
            raise ProviderError("drive_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"drive_http_{status}") from None
    except ProviderError:
        raise
    except ValueError:
        raise ProviderError("drive_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("drive_transport_error") from None


def _binding(subject, client, operation, resolve):
    try:
        binding = resolve(subject, client, operation)
    except Exception:
        raise ProviderError("drive_authority_unavailable") from None
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or not isinstance(binding.connection_id, str) or not binding.connection_id
            or type(binding.generation) is not int or binding.generation < 1
            or not isinstance(binding.drive_permission_id, str) or not 1 <= len(binding.drive_permission_id) <= 512
            or not binding.drive_permission_id.isprintable()
            or not isinstance(binding.scopes, frozenset) or METADATA_SCOPE not in binding.scopes
            or not isinstance(binding.token, str) or not binding.token
            or any(not 33 <= ord(char) <= 126 for char in binding.token)):
        raise ProviderError("drive_not_authorized")
    return binding


def _valid_file_id(value):
    return isinstance(value, str) and value not in (".", "..", "root") and bool(_FILE_ID.fullmatch(value))


def _page_token(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 4096 or not value.isprintable():
        raise ProviderError("drive_invalid_page_token")
    return value


def _name_prefix(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= MAX_NAME_PREFIX
            or not value.isprintable() or not value.strip()):
        raise ProviderError("drive_invalid_name_prefix")
    return value


def _private_owned(file, permission_id):
    owners = file.get("owners")
    return (file.get("ownedByMe") is True and file.get("shared") is False and file.get("trashed") is False
            and file.get("driveId") in (None, "") and isinstance(owners, list) and len(owners) == 1
            and isinstance(owners[0], dict) and owners[0].get("permissionId") == permission_id)


def _text(value):
    return value[:1024] if isinstance(value, str) else None


def _file_metadata(file):
    file_id = file.get("id")
    if not _valid_file_id(file_id):
        raise ProviderError("drive_invalid_file_id")
    size = file.get("size")
    size_bytes = size if isinstance(size, str) and 1 <= len(size) <= 19 and size.isascii() and size.isdecimal() else None
    return {"file_id": file_id, "name": _text(file.get("name")), "mime_type": _text(file.get("mimeType")),
            "modified_time": _text(file.get("modifiedTime")), "size_bytes": size_bytes}


def _view_url(file, file_id):
    value = file.get("webViewLink")
    mime_type = file.get("mimeType")
    if (not isinstance(value, str) or not 1 <= len(value) <= 2048
            or any(not 33 <= ord(char) <= 126 for char in value)
            or not isinstance(mime_type, str) or mime_type == _GOOGLE_APPS + "shortcut"):
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if url.scheme != "https":
        return None
    path = url.path.removesuffix("/")
    if url.netloc == "drive.google.com":
        if mime_type == _GOOGLE_APPS + "folder":
            allowed = (f"/drive/folders/{file_id}",)
        else:
            allowed = (f"/file/d/{file_id}/view", f"/file/d/{file_id}/preview")
    elif url.netloc == "docs.google.com" and mime_type in _WORKSPACE_EDITORS:
        prefix = f"/{_WORKSPACE_EDITORS[mime_type]}/d/{file_id}"
        allowed = (prefix + "/edit", prefix + "/view")
    else:
        return None
    # The provider URL points to the selected owned file. Only return its open path.
    return f"https://{url.netloc}{path}" if path in allowed else None


def execute(subject, client, operation, args, *, resolve, get=_get):
    """Use the dispatcher's current subject/client and resolved Drive identity."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("drive_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("drive_unsupported_operation")
    searching = operation == SEARCH_FILES
    listing = operation == LIST_FILES or searching
    allowed_args = {"limit", "page_token"} if listing else {"file_id"}
    if searching:
        allowed_args.add("name_prefix")
    if args.keys() - allowed_args:
        raise ProviderError("drive_invalid_arguments")
    name_prefix = _name_prefix(args.get("name_prefix")) if searching else None
    limit = args.get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ProviderError("drive_invalid_limit")
    file_id = args.get("file_id")
    if not listing and not _valid_file_id(file_id):
        raise ProviderError("drive_invalid_file_id")
    page_token = _page_token(args["page_token"]) if "page_token" in args else None

    def request(path, query, expected=None):
        binding = _binding(subject, client, operation, resolve)
        if expected is not None and binding != expected:
            raise ProviderError("drive_authority_changed")
        response = get(path, query, binding.token)
        if _binding(subject, client, operation, resolve) != binding:
            raise ProviderError("drive_authority_changed")
        if not isinstance(response, dict) or "error" in response:
            raise ProviderError("drive_invalid_response")
        return response, binding

    about, binding = request(ABOUT_PATH, {"fields": "user(permissionId)"})
    user = about.get("user")
    if not isinstance(user, dict) or user.get("permissionId") != binding.drive_permission_id:
        raise ProviderError("drive_account_mismatch")

    if not listing:
        path = f"{FILES_PATH}/{quote(file_id, safe='')}"
        file, _ = request(path, {"fields": f"{FILE_FIELDS},webViewLink", "supportsAllDrives": "false"}, binding)
        if file.get("id") != file_id or not _private_owned(file, binding.drive_permission_id):
            raise ProviderError("drive_file_unavailable")
        metadata = _file_metadata(file)
        if view_url := _view_url(file, file_id):
            metadata["web_view_url"] = metadata["file_url"] = view_url
        return {"file": metadata}

    query = {"q": "'me' in owners and trashed = false", "corpora": "user", "spaces": "drive",
             "includeItemsFromAllDrives": "false", "pageSize": limit,
             "fields": f"nextPageToken,incompleteSearch,files({FILE_FIELDS})"}
    if name_prefix is not None:
        escaped = name_prefix.replace("\\", "\\\\").replace("'", "\\'")
        query["q"] += f" and name contains '{escaped}'"
    if page_token is not None:
        query["pageToken"] = page_token
    response, _ = request(FILES_PATH, query, binding)
    rows = response.get("files", [])
    if not isinstance(rows, list) or len(rows) > limit or any(not isinstance(row, dict) for row in rows):
        raise ProviderError("drive_invalid_page")
    files = [row for row in rows if _private_owned(row, binding.drive_permission_id)]
    if name_prefix is not None:
        prefix = name_prefix.casefold()
        files = [row for row in files
                 if isinstance(row.get("name"), str) and row["name"].casefold().startswith(prefix)]
    token = response.get("nextPageToken")
    return {"files": [_file_metadata(row) for row in files],
            "next_page_token": _page_token(token) if token not in (None, "") else None,
            "incomplete_search": response.get("incompleteSearch") is True}
