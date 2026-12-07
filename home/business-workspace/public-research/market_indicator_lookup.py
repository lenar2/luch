"""F220: human-operated lookup of dated public economic indicators.

A separate, fixed read-only public data route; it is not part of the offline
office menu or general agent registry. One configured World Bank WDI indicator
and country code are queried explicitly. No arbitrary URL, browser, crawling,
credentials, contact search, automatic research workflow or provider write.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import json
import re
import sys
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


INDICATORS = {
    "population": "SP.POP.TOTL",
    "gdp_usd": "NY.GDP.MKTP.CD",
    "gdp_per_capita_usd": "NY.GDP.PCAP.CD",
    "consumer_price_inflation_percent": "FP.CPI.TOTL.ZG",
    "internet_use_percent": "IT.NET.USER.ZS",
    "urban_population_percent": "SP.URB.TOTL.IN.ZS",
    "trade_percent_of_gdp": "NE.TRD.GNFS.ZS",
}
_DOCUMENTATION = "https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures"
_API = "https://api.worldbank.org/v2"
_MAX_BODY = 2 * 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirect())


def _reject_constant(_):
    raise ValueError("Nonfinite number from the source")


def _read(url):
    # URLs below are assembled exclusively from fixed provider paths and typed,
    # validated country/indicator/year inputs, never from supplied result URLs.
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "LUCH-public-market-research/1"}, method="GET")
    with _OPENER.open(req, timeout=20) as response:
        raw = response.read(_MAX_BODY + 1)
    if len(raw) > _MAX_BODY:
        raise ValueError("Public source response exceeds the local read budget")
    return json.loads(raw, parse_float=Decimal, parse_constant=_reject_constant)


def _page(value):
    if not isinstance(value, list) or len(value) != 2 or not isinstance(value[0], dict):
        raise ValueError("World Bank did not return one complete expected result page")
    if str(value[0].get("total")) == "0" and value[1] in (None, []) and str(value[0].get("pages")) in {"0", "1"}:
        return value[0], []
    if not isinstance(value[1], list) or str(value[0].get("pages")) != "1" or str(value[0].get("page")) != "1":
        raise ValueError("World Bank did not return one complete expected result page")
    if not all(isinstance(row, dict) for row in value[1]):
        raise ValueError("Unexpected records from the public source")
    return value[0], value[1]


def _optional_text(value):
    return value if isinstance(value, str) and value else None


def _source_date(value):
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError("Unexpected source update date")
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("Unexpected source update date")
    return value


def _decimal_text(value):
    if value is None:
        return None
    if type(value) is int:
        return str(value)
    if isinstance(value, Decimal) and value.is_finite():
        return format(value, "f")
    raise ValueError("Unexpected nonnumeric World Bank value")


def lookup_public_market_indicator(request):
    if type(request) is not dict or set(request) != {"indicator", "country_code", "first_year", "last_year"}:
        raise ValueError("Expected indicator, country_code, first_year, last_year")
    key, country = request["indicator"], request["country_code"]
    if not isinstance(key, str) or key not in INDICATORS:
        raise ValueError("Choose one displayed aggregate economic indicator")
    if not isinstance(country, str) or not re.fullmatch(r"[A-Z]{2,3}", country) or country == "ALL":
        raise ValueError("Choose one explicit World Bank country or aggregate code")
    first, last = request["first_year"], request["last_year"]
    if type(first) is not int or type(last) is not int or not 1960 <= first <= last <= datetime.now(timezone.utc).year:
        raise ValueError("Choose an ordered annual data range from 1960 through the current year")
    indicator = INDICATORS[key]
    indicator_url = f"{_API}/indicator/{indicator}?" + urlencode({"format": "json", "source": "2", "per_page": 10})
    data_url = f"{_API}/country/{country}/indicator/{indicator}?" + urlencode({"format": "json", "source": "2",
                "date": f"{first}:{last}", "per_page": last - first + 1})
    _, meta_rows = _page(_read(indicator_url))
    metadata = [row for row in meta_rows if row.get("id") == indicator and isinstance(row.get("source"), dict) and str(row["source"].get("id")) == "2"]
    if len(metadata) != 1:
        raise ValueError("The selected indicator does not have one matching WDI metadata record")
    meta = metadata[0]
    header, rows = _page(_read(data_url))
    if header.get("sourceid") is not None and str(header["sourceid"]) != "2":
        raise ValueError("Unexpected World Bank source ID")
    seen, observations = set(), []
    for row in rows:
        ind, place = row.get("indicator"), row.get("country")
        if not isinstance(ind, dict) or ind.get("id") != indicator or not isinstance(place, dict):
            raise ValueError("Unexpected indicator or country record")
        codes = {code for code in (row.get("countryiso3code"), place.get("id")) if isinstance(code, str)}
        if country not in {code.upper() for code in codes}:
            raise ValueError("Source result belongs to another country code")
        year = row.get("date")
        if not isinstance(year, str) or not re.fullmatch(r"[0-9]{4}", year) or not first <= int(year) <= last or year in seen:
            raise ValueError("Unexpected or duplicate annual observation")
        seen.add(year)
        value = _decimal_text(row.get("value"))
        observations.append({"year": int(year), "reported_value_decimal": value, "missing_value": value is None,
                             "country_name": _optional_text(place.get("value")), "country_codes": sorted(codes),
                             "observation_status": _optional_text(row.get("obs_status")), "unit": _optional_text(row.get("unit")),
                             "source_url": data_url})
    observed_at = datetime.now(timezone.utc).isoformat()
    return {"schema": "luch.public-economic-indicator-result.v1", "provider": "World Bank World Development Indicators",
            "query": {"indicator": key, "indicator_code": indicator, "country_code": country, "first_year": first, "last_year": last},
            "retrieved_at": observed_at, "source_last_updated": _source_date(header.get("lastupdated")),
            "indicator_metadata": {"name": _optional_text(meta.get("name")), "unit": _optional_text(meta.get("unit")),
                                   "source_organization": _optional_text(meta.get("sourceOrganization")),
                                   "source_note": _optional_text(meta.get("sourceNote")), "source_url": indicator_url},
            "observations": sorted(observations, key=lambda row: row["year"]),
            "years_not_returned": [year for year in range(first, last + 1) if str(year) not in seen],
            "source_urls": {"metadata": indicator_url, "data": data_url,
                            "indicator_page": f"https://data.worldbank.org/indicator/{indicator}", "api_documentation": _DOCUMENTATION},
            "note": "Public annual aggregate data; null observations and absent years remain missing, not zero. The source update date is not a date of each individual measurement."}


def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Open this public research workbench in an interactive local terminal.")
        return
    print("LUCH public research · World Bank economic data")
    print(json.dumps(INDICATORS, ensure_ascii=False, indent=2))
    print('Example: {"indicator":"gdp_usd","country_code":"DEU","first_year":2020,"last_year":2024}')
    print("One request queries only the selected public indicator and country. q exits.")
    while True:
        try:
            raw = input("Enter query JSON or q: ").strip()
            if raw.lower() == "q":
                return
            data = json.loads(raw)
            result = lookup_public_market_indicator(data)
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        except (ValueError, TypeError, OSError, ArithmeticError, KeyError) as error:
            print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        except (EOFError, KeyboardInterrupt):
            return


if __name__ == "__main__":
    main()
