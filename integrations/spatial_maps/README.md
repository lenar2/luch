# LUCH Spatial Intelligence — free R1

A lightweight stdio MCP adapter (Python standard library only). No trial, billing account, paid API, map dataset, background tracking, scraping, or third-party API request is required by this adapter.

## Run

    python3 integrations/spatial_maps/server.py

Register this executable with the existing CORE MCP integration mechanism, using the authenticated user's session and existing tool dispatch. Do not mount a separate public network service.

    python3 -m unittest discover -s integrations/spatial_maps -p 'test_*.py' -v

## Tools

- maps_search_links: Google Maps, Yandex Maps web, Apple Maps, OpenStreetMap user-opened search links.
- maps_route_links: Google and Apple directions handoff; Yandex Maps web directions for explicit coordinates. The chosen navigator calculates the route. No route geometry, distance, duration or availability is returned by this tool.
- maps_location_links: open explicit latitude and longitude in supported map applications/websites.
- maps_parse_shared_link: accept a user-supplied link from supported maps including 2GIS and NSPD; extract only explicit URL fields. Opaque share links remain unresolved. No automatic fetching or visit inference.

Example:
    {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"maps_route_links","arguments":{"destination":"Gorno-Altaisk","mode":"driving"}}}

- maps_parse_shared_text: recognize explicitly shared links inside mobile map share text and Telegram messages; duplicate links are removed, short links remain unresolved. No automatic location history or storage.

## Product integration

R1: register in CORE owner/public through the existing release path; expose handoff links in normal Telegram answers and the Mini App, and route shared user URLs to the parser. Test actual opening on iOS/Android. For precise location use Telegram Mini App LocationManager on user request, with platform permission. Do not silently use server location or claim that opening a link means someone visited a place.

The local timeline_import.py candidate now normalizes supported Google Timeline semantic exports; its default CLI prints only a summary, and source-inferred visits are not marked as user-confirmed. Verified using synthetic fixtures, not a customer's actual export. Native share-sheet entry, account-scoped storage, production Telegram dispatch and independent open-data lookup remain to be implemented. Data lookup, route calculation, automatic personal history, short-link resolution and cadastral data queries are NOT implemented by R1. 2GIS paid API and all paid or trial services are deferred.

Do not preload a world map on AWS. Use open-data subsets when independent search or routing is needed. Public OSM infrastructure has usage restrictions; do not turn it into a generic LLM geocoding service. Commercial Google/Yandex data APIs are separate from ordinary user-opened URLs and require appropriate licensing. Yandex native URL-scheme signatures require an access key; this adapter generates web URLs, not signed native app URLs. No commercial Google/Yandex API integration is claimed.

References:
- https://developers.google.com/maps/documentation/urls/get-started
- https://yandex.ru/dev/yandex-apps-launch-maps/doc/ru/
- https://yandex.ru/support/maps/ru/concept/get-map-reference
- https://developer.apple.com/library/archive/featuredarticles/iPhoneURLScheme_Reference/MapLinks.html
- https://wiki.openstreetmap.org/wiki/Browse
- https://operations.osmfoundation.org/policies/nominatim/
- https://core.telegram.org/bots/webapps
- https://support.google.com/maps/answer/6258979

Acceptance of R1 in production requires both CORE discovery and actual user-facing mobile handoff; passing adapter tests alone is not release acceptance.

## Browser Companion R21 composition

The map context action is integrated into the exact audited 0.8.21 preview from existing publisher PR #4224 (evidence commit d5bede32ef7358036b3b03db738f51d6ec96fd24). Use browser/prepare_candidate.py with that exact preview and a new target directory. The old 0.8.19 candidate is superseded. No manifest, permissions, auth or agent transport change. Node tests passed on Zagon, but isolated real Chromium QA timed out; its test container was stopped. Production publication and native mobile share extensions are not yet complete. Phone users may explicitly share/copy a map link into the Telegram chat; support in the new MCP must still be mounted and exercised on that actual route.
