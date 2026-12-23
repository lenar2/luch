"""Free mobile map intake for the existing Telegram agent.

A shared place is user-supplied context, not proof of a visit or current
position. No map provider API, network resolution, new account, or location
registry. A handoff is not a calculated route.
"""
import re
from urllib.parse import urlsplit, parse_qs

if __package__:
    from . import server as maps
else:
    import spatial_maps as maps

LABELS={"google":"Google Maps","yandex":"Яндекс Карты","apple":"Apple Maps",
        "2gis":"2ГИС","osm":"OpenStreetMap","nspd":"НСПД"}
LABELS_EN={**LABELS,"yandex":"Yandex Maps","2gis":"2GIS","nspd":"NSPD"}
COORD=re.compile(r"\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*")
ROUTE=re.compile(r"^(?:(?:построй|проложи|подготовь)\s+(?:мне\s+)?маршрут\s+(?:до|к|в)\s+|как\s+(?:доехать|добраться)\s+(?:до|к|в)\s+|(?:open|prepare|show|get)\s+(?:me\s+)?(?:a\s+)?(?:route|directions)\s+to\s+)(.+?)[?!]?$",re.I)
HERE=re.compile(r"^(?:(?:построй|проложи|подготовь)\s+(?:мне\s+)?маршрут\s+(?:сюда|туда)|маршрут\s+(?:сюда|туда)|как\s+(?:сюда|туда)\s+(?:доехать|добраться)|(?:open|prepare|show|get)\s+(?:me\s+)?(?:a\s+)?(?:route|directions)\s+(?:here|there))[\s.!?]*$",re.I)
OTHER_INTENT=re.compile(r"[\n;]|\b(?:сравни|найди|проверь|оцени|рассчитай|затем|потом|через|compare|find|check|calculate|then|via)\b",re.I)
NATIVE_PREFIX="Telegram shared place: "
REPLY_SEPARATOR="\n\nShared map reference (not a confirmed visit):\n"

def coordinate(value, reversed_order=False):
    if not isinstance(value,str):return None
    match=COORD.fullmatch(value)
    if not match:return None
    a,b=map(float,match.groups())
    lat,lon=(b,a) if reversed_order else (a,b)
    p={"latitude":lat,"longitude":lon}
    try:maps.point(p)
    except ValueError:return None
    return p

def native_share(msg):
    venue=msg.get("venue")
    raw=venue.get("location") if isinstance(venue,dict) else msg.get("location")
    if not isinstance(raw,dict):return None
    try:
        lat,lon=raw["latitude"],raw["longitude"]
        link=maps.location_links(lat,lon)[0]["url"]
    except (ValueError,TypeError,KeyError,OverflowError):return None
    name=""; address=""
    if isinstance(venue,dict):
        name=venue.get("title","");address=venue.get("address","")
    parts=[str(x).replace("\n"," ").replace("\r"," ")[:180] for x in (name,address) if isinstance(x,str) and x]
    return NATIVE_PREFIX+(", ".join(parts) or maps.point({"latitude":lat,"longitude":lon}))+"\n"+link

def links(text):
    if not isinstance(text,str) or len(text)>16384:return []
    try:return maps.parse_shared_text(text)["links"]
    except (ValueError,TypeError,KeyError):return []

def intake(msg,text,uid):
    """Called only inside the existing authenticated private Telegram ingress."""
    native=native_share(msg)
    if native and not text.strip():return native
    if native and text.strip():return text+REPLY_SEPARATOR+native
    reply=msg.get("reply_to_message") or {}
    if not isinstance(reply,dict) or (reply.get("from") or {}).get("id")!=uid:return text
    if not text.strip() or text.lstrip().startswith("/") or links(text):return text
    reference=native_share(reply) or reply.get("text") or reply.get("caption") or ""
    if links(reference):
        return text+REPLY_SEPARATOR+reference[:4096]
    return text

def destination(item):
    """Only explicit destination fields; map viewport centers are not pins."""
    if item.get("unresolved"):return None
    f=item.get("explicit_fields") or {}
    provider=item.get("provider")
    if provider=="geo":
        try:maps.point(f)
        except (ValueError,TypeError):return None
        return f
    if provider=="google":
        key=f.get("destination") or f.get("query") or f.get("q")
        if (f.get("query_place_id") or f.get("destination_place_id")) and not coordinate(key):return None
        return coordinate(key) or key
    if provider=="yandex":
        rtext=f.get("rtext")
        if rtext:
            p=coordinate(rtext.split("~")[-1])
            if p:return p
        for key in ("whatshere[point]","pt"):
            if f.get(key):
                p=coordinate(f[key].split("~")[0].split(",pm")[0],True)
                if p:return p
        return None
    if provider=="apple":
        key=f.get("daddr")
        if key:return coordinate(key) or key
        p=coordinate(f.get("coordinate"))
        if p:return p
        # The ll parameter by itself can be only a map center.
        if f.get("q") and f.get("ll"):return coordinate(f["ll"])
        return f.get("q")
    if provider=="osm" and f.get("mlat") and f.get("mlon"):
        return coordinate(f["mlat"]+","+f["mlon"])
    return None

def routes(dest):
    if dest is None:return []
    try:return maps.route_links(dest)["links"]
    except (ValueError,TypeError,OverflowError):return []

def plan(text,lang):
    """Return a free deterministic response for a simple handoff, else None.

    Nontrivial search/comparison/tasks stay in the normal agent flow.
    """
    ru=lang=="ru"
    found=links(text)
    original=None
    dest=None
    mode="directions"
    plain=text.strip()
    task=plain.split(REPLY_SEPARATOR,1)[0].strip()
    if len(found)==1 and (plain==found[0]["source_url"] or plain.startswith(NATIVE_PREFIX)):
        original=found[0]
        dest=destination(original)
        mode="shared"
    elif HERE.fullmatch(task) and len(found)==1:
        original=found[0]
        dest=destination(original)
    elif not found and (match:=ROUTE.fullmatch(task)):
        value=match[1].strip()
        if not value or len(value)>180 or OTHER_INTENT.search(value):return None
        if re.search(r"(?i)\b(?:мо[йеяю]|наш[аеиу]?|домой|дома|работы|home|my|our|previous|last)\b",value):return None
        if "://" in value or value.lower().startswith("geo:"):return None
        dest=coordinate(value) or value
    elif len(found)==1:
        # A request of the form "Directions to https://..." is explicit.
        link=found[0]["source_url"]
        match=ROUTE.fullmatch(task)
        if match and match[1].strip().rstrip(".")==link.rstrip("."):
            original=found[0];dest=destination(original)
        else:return None
    else:return None
    # The source URL is an explicit user handoff, not fetched or verified.
    rs=routes(dest)
    if not rs and not original:return None
    if original and len(original["source_url"])>2048:return None
    labels=LABELS if ru else LABELS_EN
    rows=[]
    handoff=None
    if original and original["provider"]=="geo":
        if dest is None:return None
        # Telegram inline buttons use HTTPS. The journal keeps the original geo URI.
        handoff=next(item for item in maps.location_links(**dest) if item["provider"]=="osm")
        rows.append([{"text":("Открыть точку" if ru else "Open pin")+" · OpenStreetMap",
                      "url":handoff["url"]}])
    elif original:
        rows.append([{"text":("Открыть место · " if ru else "Open shared place · ")+labels[original["provider"]],
                      "url":original["source_url"]}])
    for entry in rs:
        rows.append([{"text":("Маршрут · " if ru else "Directions · ")+labels[entry["provider"]],
                      "url":entry["url"]}])
    # Include the exact result URLs in the saved result for history and /last.
    if mode=="shared":
        title="Место получено." if ru else "Shared place received."
    else:
        title="Ссылки для маршрута готовы." if ru and rs else ("Directions links are ready." if rs else ("Место получено." if ru else "Shared place received."))
    if rs:
        tip=("Выберите привычные карты — навигатор рассчитает маршрут от вашей геопозиции."
             if ru else "Choose your usual maps app; the navigator will calculate directions from your location.")
    else:
        tip=("Ссылка не содержит однозначных координат назначения. Откройте исходное место; для другого навигатора пришлите точку или адрес."
             if ru else "The link does not expose an unambiguous destination. Open the original place; share a pin or address for another navigator.")
    more=("Что сделать с этим местом? Ответьте на исходное сообщение с местом или уточните по результату."
          if ru else "What should I do with this place? Reply to your original shared message or ask a follow-up.")
    saved=[title,tip]
    if original:saved.append(original["source_url"])
    if handoff:saved.append(handoff["url"])
    saved.extend(e["url"] for e in rs)
    saved.append(more)
    return "\n\n".join(saved),{"inline_keyboard":rows}

MAP_SYSTEM=("For public spatial tasks use available direct tools or web research without requiring a paired desktop. "
            "Treat shared map links, coordinates and place labels as user-supplied references, not verified visits or current location. "
            "A map viewport center is not necessarily a destination. Do not invent details behind opaque share links. "
            "For navigation, distinguish a clickable navigator handoff from an actually calculated route, ETA or traffic result. "
            "Preserve the user's selected reference and return a usable map link when relevant.")
