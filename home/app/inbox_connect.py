"""Provider authorization presented by Home and executed by the linked account's Core."""

import hashlib
import re
import time
from urllib.parse import parse_qs, urlencode, urlsplit


PROVIDERS = {"instagram": ("www.instagram.com", "/oauth/authorize"), "avito": ("avito.ru", "/oauth")}
SCOPES = {"instagram": {"instagram_business_basic", "instagram_business_manage_messages"},
          "avito": {"user:read", "messenger:read"}}
START = {f"/api/inbox/{p}/start": p for p in PROVIDERS}
CALLBACK = {f"/api/inbox/{p}/callback": p for p in PROVIDERS}
RESULT = {f"/api/inbox/{p}/result": p for p in PROVIDERS}


class ConnectError(Exception):
    def __init__(self, status, reason):
        self.status, self.reason = status, reason


def _binding(core, db, session):
    binding = core._current_binding(db, session["uid"], session["digest"])
    if not binding:
        raise ConnectError(403, "home_core_unlinked")
    return binding


def _rpc(core, db, session, binding, params):
    try:
        client = core.mcp.MCP(core.mcp.ENDPOINTS["public"], binding["token"])
        client.init()
        if _binding(core, db, session) is not binding:
            raise ConnectError(409, "home_core_changed")
        result = client.rpc("luch/inbox/enrollment", params)
    except core.mcp.LinkError:
        raise ConnectError(502, "inbox_connection_unavailable") from None
    if isinstance(result, dict) and result.get("ok") is False and result.get("error") == "provider_enrollment_unconfigured":
        raise ConnectError(503, "provider_enrollment_unconfigured")
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise ConnectError(502, "inbox_connection_unavailable")
    return result


def _start_url(provider, url, origin):
    try:
        if not isinstance(url, str) or len(url) > 8192:
            raise ValueError
        parsed = urlsplit(url)
        host, path = PROVIDERS[provider]
        params = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True, max_num_fields=16)
        allowed = {"state", "client_id", "response_type", "scope"}
        allowed |= {"redirect_uri"} if provider == "instagram" else {"pro_users_flow"}
        if (parsed.scheme != "https" or parsed.netloc != host or parsed.path != path or parsed.fragment
                or set(params) != allowed or any(len(v) != 1 or not v[0] for v in params.values())
                or params["response_type"] != ["code"]
                or not re.fullmatch(r"[A-Za-z0-9_-]{43}", params["state"][0])):
            raise ValueError
        if set(params["scope"][0].split(",")) != SCOPES[provider] or not re.fullmatch(r"[A-Za-z0-9_-]+", params["client_id"][0]):
            raise ValueError
        if provider == "avito" and params["pro_users_flow"] != ["true"]:
            raise ValueError
        if provider == "instagram" and (not re.fullmatch(r"[1-9][0-9]*", params["client_id"][0])
                                        or params["redirect_uri"] != [origin + "/home/api/inbox/instagram/callback"]):
            raise ValueError
    except ValueError:
        raise ConnectError(502, "invalid_provider_authorization_url") from None
    return params["state"][0]


def _state_hash(state):
    return hashlib.sha256(state.encode("ascii")).hexdigest()


def start(core, db, session, provider, data, origin):
    if data not in ({"lang": "ru"}, {"lang": "en"}, {}):
        raise ConnectError(400, "invalid_inbox_request")
    binding = _binding(core, db, session)
    result = _rpc(core, db, session, binding, {"action": "start", "provider": provider})
    url = result.get("authorize_url")
    state = _start_url(provider, url, origin)
    now = time.time()
    with core.lock:
        if _binding(core, db, session) is not binding:
            raise ConnectError(409, "home_core_changed")
        pending = binding.setdefault("inbox_pending", {})
        for key, (_, expires, _) in list(pending.items()):
            if expires <= now:
                del pending[key]
        pending[_state_hash(state)] = (provider, now + 600, data.get("lang", "en"))
    return {"ok": True, "authorize_url": url}


def callback(core, db, session, provider, query):
    try:
        params = parse_qs(query, keep_blank_values=True, max_num_fields=10)
    except ValueError:
        raise ConnectError(400, "invalid_inbox_callback") from None
    states = params.get("state", [])
    if len(states) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{43}", states[0]):
        raise ConnectError(400, "invalid_inbox_callback")
    state = states[0]
    with core.lock:
        binding = _binding(core, db, session)
        pending = binding.get("inbox_pending", {})
        key = _state_hash(state)
        flow = pending.get(key)
        if not flow or flow[0] != provider or flow[1] <= time.time():
            raise ConnectError(403, "invalid_inbox_callback")
        del pending[key]
    codes = params.get("code", [])
    if params.get("error") == ["access_denied"] and not codes:
        status = "cancelled"
    elif ("error" in params or len(codes) != 1 or not 0 < len(codes[0]) <= 8192
            or not codes[0].isascii() or not all(33 <= ord(c) <= 126 for c in codes[0])):
        status = "failed"
    else:
        try:
            _rpc(core, db, session, binding,
                 {"action": "finish", "provider": provider, "state": state, "code": codes[0]})
            status = "authorized"
        except ConnectError as e:
            status = "unconfigured" if e.reason == "provider_enrollment_unconfigured" else "failed"
    with core.lock:
        if _binding(core, db, session) is not binding:
            raise ConnectError(409, "home_core_changed")
        binding.setdefault("inbox_results", {})[provider] = status
    return "/home/?" + urlencode({"lang": flow[2], "inbox": provider}) + "#permissions"


def result(core, db, session, provider):
    with core.lock:
        binding = _binding(core, db, session)
        return {"ok": True, "status": binding.get("inbox_results", {}).get(provider, "unknown")}

HOME_SERVICES = (
    {"id": "getcourse", "name": "GetCourse", "category": "business", "surface": "core_tools",
     "description": {"ru": "Настройки функций GetCourse для вашего аккаунта LUCH.",
                     "en": "GetCourse function settings for your LUCH account."}},
    {"id": "google", "name": "Google", "category": "productivity", "surface": "home_signin",
     "description": {"ru": "Вход в LUCH Home через Google.",
                     "en": "Sign in to LUCH Home with Google."}},
    {"id": "telegram", "name": "Telegram", "category": "communication", "surface": "telegram_bot",
     "description": {"ru": "LUCH Agent, список ваших интеграций и входящие события в Telegram.",
                     "en": "LUCH Agent, your integrations and incoming events in Telegram."}},
)


def catalog(core, db, session):
    """Combine account-scoped Inbox state with existing Home integration entry points."""
    services = []
    inbox_state = "available"
    binding = core._current_binding(db, session["uid"], session["digest"])
    if binding is None:
        inbox_state = "unlinked"
    else:
        try:
            response = _rpc(core, db, session, binding, {"action": "catalog"})
            if not isinstance(response.get("services"), list) or any(
                not isinstance(row, dict) or not isinstance(row.get("id"), str)
                for row in response["services"]
            ):
                raise ConnectError(502, "inbox_connection_unavailable")
            services = response["services"]
        except ConnectError as e:
            if e.reason not in ("inbox_connection_unavailable", "provider_enrollment_unconfigured"):
                raise
            inbox_state = "unavailable"
        if core._current_binding(db, session["uid"], session["digest"]) is not binding:
            raise ConnectError(409, "home_core_changed")
    known = {row["id"] for row in services}
    return {"ok": True, "inbox_state": inbox_state, "services": [
        *services, *(dict(row, status="managed", can_connect=False)
                     for row in HOME_SERVICES if row["id"] not in known)]}


def disconnect(core,db,session,data):
    if (not isinstance(data,dict) or set(data)!={"connection_id"}
            or not isinstance(data["connection_id"],str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",data["connection_id"])):
        raise ConnectError(400,"invalid_connection_selection")
    binding=_binding(core,db,session)
    response=_rpc(core,db,session,binding,{"action":"disconnect","connection_id":data["connection_id"]})
    if _binding(core,db,session) is not binding:
        raise ConnectError(409,"home_core_changed")
    status,pending=response.get("status"),response.get("pending")
    if (status not in ("disconnected","disconnecting") or type(pending) is not int or pending<0
            or (status=="disconnected")!=(pending==0)):
        raise ConnectError(502,"inbox_connection_unavailable")
    return {"ok":True,"status":status,"pending":pending}
