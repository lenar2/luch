"""Public release acceptance of the existing private-app lane; no credentials or writes."""
import hashlib
import json
from pathlib import Path
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

ORIGIN = "https://luchone.com"
MANIFEST = Path(__file__).with_name("manifest.json")
LIMIT = 1024 * 1024
INSTALLS = "/home/api/studio/private/installs"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def transport(origin):
    # No CookieProcessor, no auth handlers, no request body and no redirect.
    opener = urllib.request.build_opener(NoRedirect())

    def get(path):
        request = urllib.request.Request(origin + path, method="GET",
            headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"})
        try:
            response = opener.open(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read(LIMIT + 1)
    return get


def check(get, manifest):
    overlay = manifest["pilot_overlay"]
    base = manifest["aws_source"]
    required = {
        "/home/install": (overlay["frontend/install.html"], "text/html"),
        "/home/install/?lang=ru": (overlay["frontend/install.html"], "text/html"),
        "/home/install.js": (overlay["frontend/install.js"], "application/javascript"),
        "/home/studio-sdk-check.py": (overlay["frontend/studio-sdk-check.py"], "text/plain"),
        "/home/luch_core_sdk.py": (base["frontend/luch_core_sdk.py"], "text/plain"),
        INSTALLS: (None, "application/json"),
    }
    out = {}
    for path, (digest, expected_type) in required.items():
        try:
            status, headers, body = get(path)
            if 300 <= status < 400:
                target = urlsplit(headers.get("Location", ""))
                result = "REDIRECT_OTHER_ORIGIN" if target.netloc and (target.scheme, target.netloc.lower()) != ("https", "luchone.com") else "REDIRECT"
            elif path == INSTALLS and status == 200:
                result = "UNEXPECTED_ANONYMOUS_SUCCESS"
            elif status == 404:
                result = "NOT_EXPOSED"
            elif status != (401 if path == INSTALLS else 200):
                result = "UNEXPECTED_STATUS"
            elif len(body) > LIMIT:
                result = "RESPONSE_TOO_LARGE"
            elif headers.get("Content-Type","").split(";",1)[0].strip().lower() != expected_type:
                result = "WRONG_TYPE"
            elif (headers.get("Set-Cookie") is not None
                  or "no-store" not in {x.strip().lower() for x in headers.get("Cache-Control", "").split(",")}
                  or headers.get("Referrer-Policy","").strip().lower() != "no-referrer"
                  or headers.get("X-Content-Type-Options","").strip().lower() != "nosniff"):
                result = "RESPONSE_POLICY_MISMATCH"
            elif path == INSTALLS:
                try:
                    denied = json.loads(body) == {"ok":False,"error":"Sign in to continue."}
                except (ValueError, UnicodeError):
                    denied = False
                result = "EXACT_ANONYMOUS_DENIAL" if denied else "UNRECOGNIZED_DENIAL"
            else:
                result = "EXACT_BYTES" if hashlib.sha256(body).hexdigest() == digest else "VERSION_MISMATCH"
            out[path] = {"http":status,"result":result}
        except (OSError,ValueError,urllib.error.URLError):
            out[path] = {"http":None,"result":"NETWORK_OR_RESPONSE_UNCONFIRMED"}
    ready = all(x["result"] == ("EXACT_ANONYMOUS_DENIAL" if k == INSTALLS else "EXACT_BYTES")
                for k,x in out.items())
    return {"public_routes_ready":ready,"authenticated_install_verified":False,
            "authoritative_core_result_verified":False,"old_session_denial_verified":False,"routes":out}


def main():
    if sys.argv[1:] != ["--live"]:
        print("Usage: python public_probe.py --live",file=sys.stderr)
        return 2
    report=check(transport(ORIGIN),json.loads(MANIFEST.read_text()))
    print(json.dumps(report,indent=2))
    return 0 if report["public_routes_ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
