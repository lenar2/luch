"""LUCH Spatial R1: no-key map handoff and explicit shared-link import.

No remote API calls, scraping, location tracking, persistent storage, or map downloads.
Links are handoffs, not returned search results, calculated routes or ETAs.
"""
import json
import math
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

PROVIDERS = ("google", "yandex", "apple", "osm")
MODES = {"driving": ("driving", "auto", "d"),
         "walking": ("walking", "pd", "w"),
         "transit": ("transit", "mt", "r"),
         "bicycling": ("bicycling", "bc", None)}
BASE = {"google": "https://www.google.com/maps/",
        "yandex": "https://yandex.ru/maps/",
        "apple": "https://maps.apple.com/",
        "osm": "https://www.openstreetmap.org/"}

def text_value(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 400:
        raise ValueError("Provide a nonempty place or query (max 400 characters)")
    if any(ord(c) < 32 for c in value):
        raise ValueError("Control characters are not allowed")
    return value.strip()

def point(value):
    if not isinstance(value, dict) or set(value) != {"latitude", "longitude"}:
        raise ValueError("Expected latitude and longitude")
    lat, lon = value["latitude"], value["longitude"]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) for v in (lat, lon)):
        raise ValueError("Coordinates must be finite numbers")
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Coordinates out of range")
    return f"{lat},{lon}"

def location(value):
    return point(value) if isinstance(value, dict) else text_value(value)

def url(base, **params):
    result = base + "?" + urlencode(params)
    if len(result) > 2048:
        raise ValueError("Map URL exceeds 2048 characters")
    return result

def entry(provider, link, action):
    return {"provider": provider, "url": link, "action": action,
            "result_type": "user_opened_handoff", "api_called": False,
            "route_calculated": False}

def search_links(query):
    q = text_value(query)
    return [
        entry("google", url(BASE["google"] + "search/", api=1, query=q), "search"),
        entry("yandex", url(BASE["yandex"], text=q), "search"),
        entry("apple", url(BASE["apple"], q=q), "search"),
        entry("osm", url(BASE["osm"] + "search", query=q), "search"),
    ]

def route_links(destination, origin=None, mode="driving"):
    if mode not in MODES:
        raise ValueError("Unsupported travel mode")
    d = location(destination)
    o = location(origin) if origin is not None else None
    google_mode, yandex_mode, apple_mode = MODES[mode]
    g = {"api": 1, "destination": d, "travelmode": google_mode}
    if o is not None:
        g["origin"] = o
    results = [entry("google", url(BASE["google"] + "dir/", **g), "directions")]
    # The documented Yandex rtext format is a sequence of coordinates.
    # Do not silently interpret an address as a confirmed coordinate.
    if isinstance(destination, dict) and (origin is None or isinstance(origin, dict)):
        results.append(entry("yandex", url(BASE["yandex"],
                           rtext=(o or "") + "~" + d, rtt=yandex_mode), "directions"))
    if apple_mode is not None:
        a = {"daddr": d, "dirflg": apple_mode}
        if o is not None:
            a["saddr"] = o
        results.append(entry("apple", url(BASE["apple"], **a), "directions"))
    return {"links": results,
            "yandex_coordinates_required": not any(x["provider"] == "yandex" for x in results)}

def location_links(latitude, longitude):
    p = point({"latitude": latitude, "longitude": longitude})
    lat, lon = p.split(",")
    return [
        entry("google", url(BASE["google"] + "search/", api=1, query=p), "place"),
        entry("yandex", url(BASE["yandex"], ll=lon+","+lat, pt=lon+","+lat, z=16), "place"),
        entry("apple", url(BASE["apple"], ll=p, q="Location"), "place"),
        entry("osm", url(BASE["osm"], mlat=lat, mlon=lon)+"#map=16/"+lat+"/"+lon, "place"),
    ]

# Only an explicitly shared point. A map search such as geo:0,0?q=Cafe
# is not a pin at (0,0). Never resolve query text, nested URI or label.
GEO_PAIR = re.compile(r"(-?[0-9]{1,3}(?:\.[0-9]{1,12})?),(-?[0-9]{1,3}(?:\.[0-9]{1,12})?)")

def parse_geo(shared_url, uri):
    if uri.netloc or uri.fragment or "#" in shared_url:
        raise ValueError("Invalid geo URI")
    pair = GEO_PAIR.fullmatch(uri.path)
    if not pair:
        raise ValueError("Provide latitude and longitude")
    lat, lon = map(float, pair.groups())
    point({"latitude":lat, "longitude":lon})
    if uri.query:
        fields = parse_qs(uri.query, strict_parsing=True, keep_blank_values=True, max_num_fields=2)
        if set(fields) != {"q"} or len(fields["q"]) != 1:
            raise ValueError("Ambiguous geo query")
        target = GEO_PAIR.fullmatch(fields["q"][0])
        if not target:
            raise ValueError("A map search does not specify a pin")
        a, b = map(float, target.groups())
        point({"latitude":a, "longitude":b})
        if (lat,lon) not in ((0,0),(a,b)):
            raise ValueError("Conflicting geo coordinates")
        lat,lon = a,b
    return {"provider":"geo","source_url":shared_url,
            "explicit_fields":{"latitude":lat,"longitude":lon},
            "unresolved":False,"verified_place":False,"visit_confirmed":False,"fetched":False}

def parse_shared_link(shared_url):
    """Classify and parse explicit parameters only; never fetch or resolve a URL."""
    if not isinstance(shared_url, str) or len(shared_url) > 4096:
        raise ValueError("Invalid shared link")
    if any(ord(c) < 32 or c.isspace() for c in shared_url):
        raise ValueError("Provide one URL, not surrounding text")
    p = urlsplit(shared_url)
    if p.scheme == "geo":
        return parse_geo(shared_url,p)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise ValueError("Expected an HTTPS map link without credentials")
    host = p.hostname.lower()
    if host in ("maps.app.goo.gl",) or (host == "goo.gl" and p.path.startswith("/maps/")):
        provider, short = "google", True
    elif host in ("www.google.com", "google.com", "google.ru", "www.google.ru", "google.de", "www.google.de", "google.co.uk", "www.google.co.uk") and (p.path == "/maps" or p.path.startswith("/maps/")):
        provider, short = "google", False
    elif host in ("maps.google.com", "maps.google.ru", "maps.google.de", "maps.google.co.uk"):
        provider, short = "google", False
    elif host in ("yandex.ru", "www.yandex.ru", "yandex.com", "www.yandex.com", "yandex.kz", "yandex.by", "yandex.com.tr") and (p.path == "/maps" or p.path.startswith("/maps/")):
        provider, short = "yandex", "/-/" in p.path
    elif host == "maps.apple.com":
        provider, short = "apple", False
    elif host in ("2gis.ru", "www.2gis.ru", "2gis.com", "www.2gis.com", "go.2gis.com", "link.2gis.ru"):
        provider, short = "2gis", host in ("go.2gis.com", "link.2gis.ru")
    elif host in ("openstreetmap.org", "www.openstreetmap.org", "osm.org"):
        provider, short = "osm", p.path.startswith("/go/")
    elif host == "nspd.gov.ru":
        provider, short = "nspd", False
    else:
        raise ValueError("Unsupported map link")
    q = parse_qs(p.query, max_num_fields=100)
    keys = {"google": ("query", "q", "query_place_id", "destination_place_id", "origin", "destination", "travelmode", "waypoints"),
            "yandex": ("text", "rtext", "rtt", "pt", "ll", "oid", "whatshere[point]"),
            "apple": ("q", "ll", "coordinate", "saddr", "daddr", "dirflg"),
            "osm": ("mlat", "mlon", "query", "route"),
            "2gis": (), "nspd": ()}[provider]
    fields = {k: q[k][0] for k in keys if k in q and len(q[k]) == 1}
    return {"provider": provider, "source_url": shared_url,
            "explicit_fields": fields, "unresolved": short or not bool(fields),
            "verified_place": False, "visit_confirmed": False, "fetched": False}

def parse_shared_text(shared_text):
    """Handle user-shared mobile map cards with surrounding title/address text."""
    if not isinstance(shared_text, str) or not shared_text.strip() or len(shared_text) > 16384:
        raise ValueError("Invalid shared text")
    links, seen = [], set()
    for match in re.finditer(r'(?:https://|(?<!\S)(?i:geo:))[^\s<>"\']+', shared_text):
        candidate = match.group().rstrip(".,;:!?)]}")
        if candidate.lower().startswith("geo:") and candidate!=match.group():
            # Never turn a truncated or malformed query into a different point.
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            links.append(parse_shared_link(candidate))
        except (ValueError, TypeError):
            continue
    return {"links": links, "recognized": len(links), "fetched": False,
            "visit_confirmed": False, "persisted": False}

POINT = {"type":"object", "properties":{"latitude":{"type":"number","minimum":-90,"maximum":90},
         "longitude":{"type":"number","minimum":-180,"maximum":180}},
         "required":["latitude","longitude"],"additionalProperties":False}
LOCATION = {"anyOf":[{"type":"string","maxLength":400}, POINT]}
def schema(props, required):
    return {"type":"object","properties":props,"required":required,"additionalProperties":False}
TOOLS = [
    {"name":"maps_search_links","description":"Prepare user-clickable search links. Does not retrieve places or search results.",
     "inputSchema":schema({"query":{"type":"string","maxLength":400}},["query"])},
    {"name":"maps_route_links","description":"Prepare directions links; navigation app calculates the route. No route geometry, distance or ETA is returned.",
     "inputSchema":schema({"destination":LOCATION,"origin":LOCATION,"mode":{"type":"string","enum":list(MODES)}},["destination"])},
    {"name":"maps_location_links","description":"Open explicitly supplied coordinates; does not determine the user's location.",
     "inputSchema":schema(POINT["properties"],POINT["required"])},
    {"name":"maps_parse_shared_link","description":"Parse a user-supplied map link without fetching it or inferring a visit.",
     "inputSchema":schema({"shared_url":{"type":"string","maxLength":4096}},["shared_url"])},
    {"name":"maps_parse_shared_text","description":"Extract map links explicitly shared by the user from a mobile app or Telegram message. No lookup, tracking, storage or visit inference.",
     "inputSchema":schema({"shared_text":{"type":"string","maxLength":16384}},["shared_text"])},
]
FUNCTIONS = dict(zip([t["name"] for t in TOOLS], [search_links, route_links, location_links, parse_shared_link, parse_shared_text]))

def dispatch(message):
    mid = message.get("id")
    method = message.get("method")
    if "id" not in message:
        return None
    def error(code, message):
        return {"jsonrpc":"2.0","id":mid,"error":{"code":code,"message":message}}
    if message.get("jsonrpc") != "2.0":
        return error(-32600,"Invalid request")
    params = message.get("params", {})
    try:
        if method == "initialize":
            supported = ("2025-03-26","2025-06-18","2025-11-25")
            version = params.get("protocolVersion")
            result = {"protocolVersion": version if version in supported else supported[-1],
                      "capabilities":{"tools":{}},"serverInfo":{"name":"luch-spatial-free","version":"0.1.0"}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools":TOOLS}
        elif method == "tools/call":
            name = params.get("name")
            if name not in FUNCTIONS:
                return error(-32602,"Unknown tool")
            try:
                payload = FUNCTIONS[name](**params.get("arguments", {}))
                result = {"content":[{"type":"text","text":json.dumps(payload,ensure_ascii=False)}],"isError":False}
            except (TypeError, ValueError, OverflowError) as exc:
                result = {"content":[{"type":"text","text":str(exc)}],"isError":True}
        else:
            return error(-32601,"Method not found")
        return {"jsonrpc":"2.0","id":mid,"result":result}
    except (AttributeError, TypeError, ValueError):
        return error(-32602,"Invalid parameters")

def serve():
    for line in sys.stdin:
        try:
            message = json.loads(line)
            reply = dispatch(message) if isinstance(message, dict) else {"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"Invalid request"}}
        except json.JSONDecodeError:
            reply = {"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if reply is not None:
            print(json.dumps(reply, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    serve()
