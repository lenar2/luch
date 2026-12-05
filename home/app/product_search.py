"""Guest discovery over public sources. Candidates retain the retrieval provider's order."""

import html
import http.client
import ipaddress
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROUTE = "/api/luch/search/v1"
SCHEMA = "luch.search.v1"
USER_AGENT = "LUCH-Search/1.0 (+https://luchone.com)"
MAX_RESPONSE = 1024 * 1024


class ProviderUnavailable(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_json(endpoint, params):
    url = endpoint + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=6) as response:
            if response.headers.get_content_type() != "application/json":
                raise ProviderUnavailable
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ProviderUnavailable
            payload = json.loads(raw)
            if not isinstance(payload, dict) or "error" in payload:
                raise ProviderUnavailable
            return payload
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise ProviderUnavailable from exc


def public_url(value):
    if not isinstance(value, str) or len(value) > 8192 or re.search(r"[\s\\\x00-\x1f]", value):
        return None
    try:
        parts = urllib.parse.urlsplit(value)
        host = (parts.hostname or "").lower().rstrip(".")
        if parts.scheme not in ("http", "https") or parts.username is not None or parts.password is not None:
            return None
        if parts.port not in (None, 80, 443):
            return None
        try:
            if not ipaddress.ip_address(host).is_global:
                return None
        except ValueError:
            if "." not in host or not re.fullmatch(r"[\w.-]+", host) or host.endswith((".local", ".localhost", ".internal", ".invalid")):
                return None
        return value
    except ValueError:
        return None


def clean_text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def wiki_rows(query, locale, fetch):
    payload = fetch("https://" + locale + ".wikipedia.org/w/api.php", {
        "action": "query", "format": "json", "formatversion": 2, "generator": "search",
        "gsrsearch": query, "gsrlimit": 8, "gsrnamespace": 0, "prop": "info|extracts",
        "inprop": "url", "exintro": 1, "explaintext": 1, "exchars": 360,
    })
    # MediaWiki omits 'query' for a successful generator with no matches.
    pages = payload.get("query", {}).get("pages", [])
    if "batchcomplete" not in payload or not isinstance(pages, list):
        raise ProviderUnavailable
    if not all(isinstance(p, dict) and isinstance(p.get("index"), int) for p in pages):
        raise ProviderUnavailable
    ordered = sorted(pages, key=lambda page: page["index"])
    return [(p.get("fullurl"), p.get("title"), p.get("extract"), ["Wikipedia"]) for p in ordered]


def searx_rows(endpoint, query, locale, fetch):
    payload = fetch(endpoint, {"q": query, "language": locale, "format": "json", "categories": "general"})
    rows = payload.get("results")
    if not isinstance(rows, list) or (not rows and payload.get("unresponsive_engines")):
        raise ProviderUnavailable
    candidates = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        engines = row.get("engines") or [row.get("engine")]
        sources = [name for name in engines if isinstance(name, str)] if isinstance(engines, list) else []
        candidates.append((row.get("url"), row.get("title"), row.get("content"), sources))
    return candidates


def search(data, fetch=fetch_json):
    if not isinstance(data, dict):
        return 400, {"error": "INVALID_SEARCH"}
    query = data.get("query_text")
    locale = data.get("locale", "en")
    scope = data.get("scope", "public_web")
    if (not isinstance(query, str) or not query.strip() or len(query) > 1000
            or locale not in ("en", "ru") or scope not in ("public_web", "encyclopedia")
            or data.get("required_evidence_use_class", "DISCOVERY_ONLY") != "DISCOVERY_ONLY"):
        return 400, {"error": "INVALID_SEARCH"}

    provider = "Wikipedia" if scope == "encyclopedia" else "SearXNG"
    packet = {"schema": SCHEMA, "scope": scope, "provider": provider,
              "coverage": locale + ".wikipedia.org" if scope == "encyclopedia" else "public_web",
              "ordering": "BASELINE_RETRIEVAL_ORDER", "required_evidence_use_class": "DISCOVERY_ONLY"}
    try:
        if scope == "encyclopedia":
            rows = wiki_rows(query.strip(), locale, fetch)
        else:
            endpoint = os.environ.get("LUCH_SEARCH_SEARXNG_URL", "").rstrip("?")
            if not endpoint:
                return 503, {**packet, "error": "WEB_PROVIDER_NOT_CONFIGURED", "available_scopes": ["encyclopedia"]}
            rows = searx_rows(endpoint, query.strip(), locale, fetch)
    except (ProviderUnavailable, AttributeError, TypeError):
        return 503, {**packet, "error": "RETRIEVAL_UNAVAILABLE"}
    results, seen = [], set()
    for link, title, snippet, sources in rows:
        url = public_url(link)
        if not url or url in seen or not clean_text(title):
            continue
        seen.add(url)
        results.append({"url": url, "title": clean_text(title)[:500], "snippet": clean_text(snippet)[:1000],
                        "providers": sources, "freshness": "UNKNOWN", "evidence_use": "DISCOVERY_ONLY"})
        if len(results) >= 10:
            break
    if rows and not results:
        return 503, {**packet, "error": "NO_USABLE_RESPONSE"}
    return 200, {**packet, "retrieved_at": datetime.now(timezone.utc).isoformat(), "results": results}
