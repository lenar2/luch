"""Native read dispatch through the existing private provider bridge.
No listener, ledger, OAuth exchange, token export or provider discovery call.
The current Authority supplies fresh exact-operation bindings.
"""
from time import time
from . import gmail_inbox as gmail, google_calendar_read as calendar
from . import google_drive_metadata as drive, google_sheets_read as sheets
from . import google_docs_read as docs, outlook_inbox as outlook, kommo_read as kommo

MODULES = {op: mod for mod, ops in (
    (gmail, gmail.OPERATIONS), (calendar, calendar.OPERATIONS),
    (drive, drive.OPERATIONS), (sheets, sheets.OPERATIONS),
    (docs, (docs.READ_DOCUMENT,)), (outlook, outlook.OPERATIONS),
    (kommo, kommo.OPERATIONS),
) for op in ops}
OPERATIONS = frozenset(MODULES)
ERRORS = tuple({m.ProviderError for m in MODULES.values()})

def _resolver(p, op, authority):
    def resolve(subject, client, operation):
        if (subject, client, operation) != (p["subject"], p["client"], op):
            return None
        if not authority.authorize(p, op):
            return None
        return authority.resolve(p, op)
    return resolve

def _binding(p, op, authority):
    mod = MODULES[op]
    resolve = _resolver(p, op, authority)
    args = (p["subject"], p["client"], op, resolve)
    if mod in (outlook, kommo):
        return mod._binding(*args, time)
    if mod in (sheets, docs):
        binding = drive._binding(*args)
        required = sheets.SHEETS_SCOPE if mod is sheets else docs.DOCS_SCOPE
        if required not in binding.scopes:
            raise mod.ProviderError("provider_not_authorized")
        return binding
    return mod._binding(*args)

def granted_names(p, authority, *, candidates=None):
    if authority is None:
        return []
    result = []
    for op in sorted(OPERATIONS if candidates is None else OPERATIONS & set(candidates)):
        try:
            if authority.authorize(p, op):
                _binding(p, op, authority)
                if authority.authorize(p, op):
                    result.append(op)
        except Exception:
            pass
    return result

def execute(p, op, args, authority):
    if not authority.authorize(p, op):
        raise ValueError("provider_not_authorized")
    initial = _binding(p, op, authority)
    resolve = _resolver(p, op, authority)
    def pinned(subject, client, operation):
        current = resolve(subject, client, operation)
        return current if current == initial else None
    result = MODULES[op].execute(p["subject"], p["client"], op, args, resolve=pinned)
    if _binding(p, op, authority) != initial or not authority.authorize(p, op):
        raise ValueError("provider_authority_changed")
    return result
