"""HTTP adapter for an existing trusted LUCH application server.

An authenticated host callback resolves the principal and checks the existing
request/session protections. This module never accepts a principal from JSON
or a client-supplied identity header.
"""
import json
from urllib.parse import urlsplit
from admin_api import APIError, ROUTE

def handle_admin(handler, api, authenticate):
    """Return False for other routes; otherwise send one JSON response.

    authenticate(handler, mutation) must validate the existing session/token
    and applicable origin/CSRF rules. Return a verified principal or raise
    APIError with the real authentication status.
    """
    parsed = urlsplit(handler.path)
    if not parsed.path.startswith("/v1/admin/"):
        return False
    try:
        if parsed.query or parsed.fragment or not ROUTE.fullmatch(parsed.path):
            raise APIError(404,"not_found")
        method=handler.command
        principal=authenticate(handler, method in ("POST","PATCH"))
        if not principal:
            raise APIError(401,"authentication_required")
        data=None
        if method in ("POST","PATCH"):
            if handler.headers.get("Transfer-Encoding"):
                raise APIError(400,"invalid_body")
            if handler.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
                raise APIError(415,"json_required")
            try:
                n=int(handler.headers.get("Content-Length",""))
                if not 0<n<=8192:
                    raise ValueError()
                data=json.loads(handler.rfile.read(n))
            except (ValueError,UnicodeError):
                raise APIError(400,"invalid_body")
        status,payload=api.dispatch(method,parsed.path,principal,data,handler.headers.get("Idempotency-Key"))
    except APIError as exc:
        status,payload=exc.status,{"ok":False,"error":exc.code}
    handler.json(status,payload)
    return True
