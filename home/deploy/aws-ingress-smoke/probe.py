"""Anonymous Home ingress smoke. Does not start a guest session or OAuth."""
import argparse
import asyncio
import json
import os
import time
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, Error

CANON = "luchone.com"
OLD = "luch.lenarsalimov.ru"
ROUTES = {
    "home": ("/home/", "#google-signin", "#heading"),
    "guest": ("/home/guest-browser/", "#db-open", "#db-address"),
}


async def check(browser, device, route, lang):
    path, button, content = ROUTES[route]
    url = f"https://{CANON}{path}?lang={lang}"
    ctx = await browser.new_context(**device, service_workers="block")
    page = await ctx.new_page()
    documents, failures, blocked, errors = [], [], [], []

    async def restrict(r):
        q = r.request
        u = urlsplit(q.url)
        safe = u.scheme == "https" and u.hostname in {CANON, OLD}
        if q.method != "GET" or not safe or "/api/" in u.path:
            if q.method != "GET":
                blocked.append([q.method, u.path])
            await r.abort()
        else:
            await r.continue_()

    await ctx.route("**/*", restrict)
    await ctx.route_web_socket("**/*", lambda ws: ws.close())
    page.on("response", lambda r: documents.append(
        [r.status, urlsplit(r.url).hostname, urlsplit(r.url).path]
    ) if r.request.resource_type == "document" else None)
    page.on("response", lambda r: failures.append(
        [r.status, urlsplit(r.url).path]
    ) if r.status >= 400 and r.request.resource_type in {"script", "stylesheet"} else None)
    page.on("requestfailed", lambda q: failures.append(
        [q.failure, urlsplit(q.url).path]
    ) if q.resource_type in {"script", "stylesheet"} else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    start = time.monotonic()
    out = {"route": route, "language": lang}
    try:
        response = await page.goto(url, wait_until="domcontentloaded", timeout=25000)
        if response is None or response.status != 200:
            raise RuntimeError(f"document HTTP {getattr(response, 'status', None)}")
        await page.locator(content).wait_for(state="visible", timeout=5000)
        if route == "home":
            await page.locator(button).wait_for(state="visible", timeout=3000)
            await page.wait_for_function(
                "(text) => document.querySelector('#google-text')?.textContent === text",
                arg="Войти через Google" if lang == "ru" else "Continue with Google", timeout=3000,
            )
        await page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        final = urlsplit(page.url)
        out.update({
            "shell_visible_ms": round((time.monotonic()-start)*1000),
            "locale_preserved": parse_qs(final.query).get("lang") == [lang]
                and await page.locator("html").get_attribute("lang") == lang,
            "canonical_no_redirect": documents == [[200, CANON, path]],
            "shell_anchor": content, "terminal_host": final.hostname,
        })
    except (Error, RuntimeError) as e:
        out["failure"] = str(e).splitlines()[0]
    finally:
        out.update(documents=documents, asset_failures=failures, js_errors=errors,
                   blocked_writes=blocked)
        await ctx.close()
    return out


async def run(args):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox"],
            proxy={"server": os.environ["HTTPS_PROXY"]} if os.environ.get("HTTPS_PROXY") else None,
        )
        device = dict(pw.devices["iPhone 13"])
        device.pop("default_browser_type", None)
        out = await asyncio.gather(*(check(browser,device,k,n) for k in ROUTES for n in ("ru", "en")))
        await browser.close()
    print(json.dumps({"environment":"Chromium mobile viewport; not physical Safari",
                      "coverage":"anonymous document and shell, not OAuth, video or private pilot",
                      "checks":out}, ensure_ascii=False, indent=2))
    return any(r.get("failure") or r["asset_failures"] or r["js_errors"]
               or not r.get("locale_preserved")
               or (args.require_canonical and not r.get("canonical_no_redirect")) for r in out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", required=True, help="Chromium binary")
    p.add_argument("--require-canonical", action="store_true")
    raise SystemExit(asyncio.run(run(p.parse_args())))
