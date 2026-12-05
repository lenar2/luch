"""Read an owned spreadsheet through the existing Google Drive connection."""

from http.client import HTTPException
import json
import math
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from . import google_drive_metadata as drive
from .core_mcp import NoRedirect


GET_METADATA = "google_sheets_get_spreadsheet_metadata"
GET_VALUES = "google_sheets_get_range_values"
OPERATIONS = frozenset((GET_METADATA, GET_VALUES))
SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
SPREADSHEET_MIME = "application/vnd.google-apps.spreadsheet"
ORIGIN = "https://sheets.googleapis.com"
METADATA_FIELDS = ("spreadsheetId,properties(title,locale,timeZone),"
                   "sheets(properties(sheetId,title,sheetType,gridProperties(rowCount,columnCount)))")
MAX_CELLS = 400
MAX_BODY = 512 * 1024
_FILE_ID = re.compile(r"[A-Za-z0-9._~-]{1,512}", re.ASCII)
_CELL = r"\$?([A-Za-z]{1,3})\$?([1-9][0-9]{0,7})"
_RANGE = re.compile(_CELL + "(?::" + _CELL + ")?", re.ASCII)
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
            raise ProviderError("sheets_response_too_large")
        return json.loads(raw)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ProviderError(f"sheets_http_{status}") from None
    except ProviderError:
        raise
    except ValueError:
        raise ProviderError("sheets_invalid_response") from None
    except (OSError, HTTPException):
        raise ProviderError("sheets_transport_error") from None


def _sheet_title(value):
    return isinstance(value, str) and 1 <= len(value) <= 128 and value.isprintable()


def _column_number(letters):
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - ord("A") + 1
    return number


def _rectangle(expression):
    match = _RANGE.fullmatch(expression) if isinstance(expression, str) else None
    if not match:
        raise ProviderError("sheets_invalid_range")
    first_col, first_row, last_col, last_row = match.groups()
    first_col, last_col = first_col.upper(), (last_col or first_col).upper()
    first_row, last_row = int(first_row), int(last_row or first_row)
    height = last_row - first_row + 1
    width = _column_number(last_col) - _column_number(first_col) + 1
    if height < 1 or width < 1 or last_row > 10_000_000 or height * width > MAX_CELLS:
        raise ProviderError("sheets_invalid_range")
    first = f"{first_col}{first_row}"
    last = f"{last_col}{last_row}"
    return (first if first == last else f"{first}:{last}"), height, width


def _text(value):
    return value[:1024] if isinstance(value, str) else None


def _metadata(response, spreadsheet_id):
    properties = response.get("properties")
    sheets = response.get("sheets", [])
    if response.get("spreadsheetId") != spreadsheet_id or not isinstance(properties, dict) or not isinstance(sheets, list):
        raise ProviderError("sheets_invalid_metadata")
    tabs = []
    for sheet in sheets:
        row = sheet.get("properties") if isinstance(sheet, dict) else None
        if (not isinstance(row, dict) or not _sheet_title(row.get("title"))
                or type(row.get("sheetId")) is not int or row["sheetId"] < 0):
            raise ProviderError("sheets_invalid_metadata")
        grid = row.get("gridProperties")
        if grid is None:
            grid = {}
        if not isinstance(grid, dict):
            raise ProviderError("sheets_invalid_metadata")
        sizes = {key: grid[key] for key in ("rowCount", "columnCount") if type(grid.get(key)) is int and grid[key] >= 0}
        tabs.append({"sheet_id": row["sheetId"], "title": row["title"], "sheet_type": _text(row.get("sheetType")),
                     "row_count": sizes.get("rowCount"), "column_count": sizes.get("columnCount")})
    return {"spreadsheet_id": spreadsheet_id, "title": _text(properties.get("title")),
            "locale": _text(properties.get("locale")), "time_zone": _text(properties.get("timeZone")), "sheets": tabs}


def _scalar(value):
    return value is None or type(value) in (str, bool, int) or (type(value) is float and math.isfinite(value))


def _values(response, spreadsheet_id, title, rectangle):
    cells, height, width = rectangle
    reported = response.get("range")
    if not isinstance(reported, str) or "!" not in reported or response.get("majorDimension") != "ROWS":
        raise ProviderError("sheets_range_mismatch")
    returned_title, returned_cells = reported.rsplit("!", 1)
    if len(returned_title) >= 2 and returned_title[0] == returned_title[-1] == "'":
        returned_title = returned_title[1:-1].replace("''", "'")
    if returned_title != title or _rectangle(returned_cells) != rectangle:
        raise ProviderError("sheets_range_mismatch")
    rows = response.get("values", [])
    if (not isinstance(rows, list) or len(rows) > height
            or any(not isinstance(row, list) or len(row) > width or not all(_scalar(cell) for cell in row) for row in rows)):
        raise ProviderError("sheets_invalid_values")
    return {"spreadsheet_id": spreadsheet_id, "sheet": title, "range": cells, "values": rows}


def execute(subject, client, operation, args, *, resolve, get=_get, drive_get=None):
    """Use the dispatcher's current subject/client and the same Google access token."""
    if not all(isinstance(value, str) and value for value in (subject, client)):
        raise ProviderError("sheets_not_authorized")
    if not isinstance(operation, str) or operation not in OPERATIONS or not isinstance(args, dict):
        raise ProviderError("sheets_unsupported_operation")
    metadata_only = operation == GET_METADATA
    if set(args) != ({"spreadsheet_id"} if metadata_only else {"spreadsheet_id", "sheet", "range"}):
        raise ProviderError("sheets_invalid_arguments")
    spreadsheet_id = args["spreadsheet_id"]
    if not isinstance(spreadsheet_id, str) or spreadsheet_id in (".", "..", "root") or not _FILE_ID.fullmatch(spreadsheet_id):
        raise ProviderError("sheets_invalid_spreadsheet_id")
    path = f"/v4/spreadsheets/{quote(spreadsheet_id, safe='')}"
    if metadata_only:
        query = {"includeGridData": "false", "fields": METADATA_FIELDS}
    else:
        title = args["sheet"]
        if not _sheet_title(title):
            raise ProviderError("sheets_invalid_sheet")
        rectangle = _rectangle(args["range"])
        escaped_title = title.replace("'", "''")
        path += "/values/" + quote(f"'{escaped_title}'!{rectangle[0]}", safe="")
        query = {"majorDimension": "ROWS", "valueRenderOption": "FORMATTED_VALUE", "fields": "range,majorDimension,values"}

    def current():
        try:
            binding = resolve(subject, client, operation)
        except Exception:
            raise ProviderError("sheets_authority_unavailable") from None
        if (not isinstance(binding, drive.Binding) or binding.subject != subject or binding.client != client
                or not isinstance(binding.scopes, frozenset) or not {SHEETS_SCOPE, drive.METADATA_SCOPE} <= binding.scopes):
            raise ProviderError("sheets_not_authorized")
        return binding

    original = current()

    def unchanged():
        if current() != original:
            raise ProviderError("sheets_authority_changed")
        return original

    # Drive is internal proof under this Sheets grant, with the subject/client
    # and access token pinned throughout the operation.
    ownership_options = {"resolve": lambda _subject, _client, _operation: unchanged()}
    if drive_get is not None:
        ownership_options["get"] = drive_get

    def verify_ownership():
        try:
            reply = drive.execute(subject, client, drive.GET_FILE, {"file_id": spreadsheet_id}, **ownership_options)
        except drive.ProviderError:
            raise ProviderError("sheets_ownership_unavailable") from None
        if reply["file"]["mime_type"] != SPREADSHEET_MIME:
            raise ProviderError("sheets_not_native_spreadsheet")

    verify_ownership()
    unchanged()
    response = get(path, query, original.token)
    unchanged()
    if not isinstance(response, dict) or "error" in response:
        raise ProviderError("sheets_invalid_response")
    result = _metadata(response, spreadsheet_id) if metadata_only else _values(response, spreadsheet_id, title, rectangle)
    verify_ownership()
    return result
