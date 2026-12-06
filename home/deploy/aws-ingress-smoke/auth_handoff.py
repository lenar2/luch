"""Witness the current legacy Google continuation without starting OAuth."""
import argparse
import asyncio
import json
import os
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright

CANON, LEGACY = "luchone.com", "luch.lenarsalimov.ru"


async def run(binary):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=binary, args=["--no-sandbox"],
            proxy={"server": os.environ["HTTPS_PROXY"]} if os.getenv("HTTPS_PROXY") else None)
        receipts = []
        for lang in ("ru", "en"):
            ctx = await browser.new_context(service_workers="block")
            page = await ctx.new_page()
            docs, posts = [], []
            observed = asyncio.Event()

            async def guard(route):
                req = route.request
                u = urlsplit(req.url)
                if (u.scheme == "https" and u.hostname in {CANON, LEGACY}
                        and req.method == "GET" and "/api/" not in u.path):
                    await route.continue_()
                    return
                if req.method == "POST":
                    posts.append([u.hostname, u.path, req.post_data_json])
                    observed.set()
                await route.abort()

            await ctx.route("**/*", guard)
            await ctx.route_web_socket("**/*", lambda ws: ws.close())
            page.on("response", lambda r: docs.append([r.status, r.url])
                    if r.request.resource_type == "document" else None)
            await page.goto(f"https://{CANON}/home/?lang={lang}#permissions",
                            wait_until="domcontentloaded", timeout=25000)
            await page.get_by_role("button", name=("Войти через Google" if lang == "ru"
                                                    else "Continue with Google")).click()
            await asyncio.wait_for(observed.wait(), timeout=20)
            current = urlsplit(page.url)
            status = await page.evaluate("sessionStorage.getItem('luch.home.return')")
            assert len(docs) == 2, docs
            assert docs[0][0] == docs[1][0] == 200 and urlsplit(docs[0][1]).hostname == CANON, docs
            landing = urlsplit(docs[1][1])
            assert landing.hostname == current.hostname == LEGACY and current.path == "/home/", docs
            assert parse_qs(landing.query) == {"lang":[lang], "signin":["google"]}, docs
            assert parse_qs(current.query) == {"lang":[lang]} and current.fragment == "permissions", current
            assert status == "#permissions", status
            assert posts == [[LEGACY, "/home/api/login/google", {"accepted_terms":True,"lang":lang}]], posts
            receipts.append({"lang":lang, "documents":docs, "intercepted_and_aborted":posts,
                             "return_section":status, "continuation_removed":True})
            await ctx.close()
        await browser.close()
    print(json.dumps({"environment":"read-only Chromium; no provider/session activity",
                      "witnesses":receipts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", required=True)
    raise SystemExit(asyncio.run(run(p.parse_args().chromium)))
