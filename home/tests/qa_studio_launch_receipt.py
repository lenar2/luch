"""Studio's exact HTTP/SQLite launch with a browser-side response fault."""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import selectors
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


SERVER = """
import server
class Route(server.Handler):
    def rewrite(self):
        if self.path.startswith('/home/'):
            self.path = self.path[len('/home'):]
    def do_GET(self):
        self.rewrite()
        return super().do_GET()
    def do_POST(self):
        self.rewrite()
        return super().do_POST()
server.initialize()
with server.BoundedServer(('127.0.0.1', 0), Route) as listener:
    server.PUBLIC_ORIGIN = 'http://127.0.0.1:' + str(listener.server_port)
    print(server.PUBLIC_ORIGIN, flush=True)
    listener.serve_forever()
"""
CASES = ("different_id", "missing_id", "unknown_status", "no_status_readback",
         "terminal_ack", "accepted")
ORIGINAL_BLOB = "a4e7733ec8c5ab6c7718cc8e2ee93f3cb98bbc96"
START_ROUTE = "/home/api/studio/sandbox/start"


def blob(p):
    from hashlib import sha1
    data = p.read_bytes()
    return sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


@contextmanager
def home(checkout):
    with TemporaryDirectory(prefix="studio-launch-receipt.") as directory:
        db = Path(directory) / "home.sqlite"
        env = dict(
            PATH=os.environ["PATH"], PYTHONPATH=str(checkout / "home/app"),
            TMPDIR=directory, PYTHONDONTWRITEBYTECODE="1",
            LUCH_HOME_DB=str(db), LUCH_STUDIO_ISOLATED_SANDBOX="1",
        )
        with (Path(directory) / "server.log").open("w+", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, "-B", "-c", SERVER],
                                       env=env, stdout=subprocess.PIPE, stderr=log, text=True)
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(process.stdout, selectors.EVENT_READ)
                    assert ready.select(timeout=8), "Home did not start"
                    origin = process.stdout.readline().strip()
                assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin), origin
                yield origin, db
            finally:
                process.terminate()
                try:
                    process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def read_jobs(db, app_id):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as database:
        return database.execute(
            "SELECT job_id,status,configuration_digest FROM studio_sandbox_jobs WHERE app_id=?",
            (app_id,),
        ).fetchall()


def check(browser, origin, db, language, case, baseline):
    context = browser.new_context(service_workers="block",
                                  viewport={"width": 390 if language == "ru" else 1150, "height": 844})
    posts, records, synthetic_reads, unexpected = [], [], [], []
    start_url = origin + START_ROUTE
    studio_api = origin + "/home/api/studio"
    ru = language == "ru"
    must_hold = case in ("different_id", "missing_id", "unknown_status", "no_status_readback")
    status = {"mutate_read": False}

    def block_external(route):
        if route.request.url.startswith(origin + "/"):
            return route.continue_()
        unexpected.append(route.request.url)
        route.abort()

    def record_post(req):
        if req.url == start_url and req.method == "POST":
            posts.append(req.post_data_json)

    def change_start_response(route):
        real = route.fetch()
        assert real.status == 202, real.text()
        admitted = real.json()
        records.append(admitted)
        assert admitted["status"] == "queued" and admitted["job_id"] == posts[-1]["intent_key"]
        fault = dict(admitted)
        if case == "different_id":
            fault.update(job_id="b" * 32, status="passed")
        elif case == "missing_id":
            fault.pop("job_id")
            fault["status"] = "passed"
        elif case == "unknown_status":
            fault["status"] = "unrecognised"
        elif case in ("terminal_ack", "no_status_readback"):
            fault["status"] = "passed"
            status["mutate_read"] = case == "no_status_readback"
        route.fulfill(status=real.status, json=fault)

    def readback(route):
        if not status["mutate_read"]:
            return route.continue_()
        status["mutate_read"] = False
        real = route.fetch()
        payload = real.json()
        original = payload["apps"][0]["sandbox_job"]
        assert original["job_id"] == records[0]["job_id"]
        synthetic_reads.append(original["job_id"])
        payload["apps"][0]["sandbox_job"] = None
        route.fulfill(status=real.status, json=payload)

    try:
        context.route("**/*", block_external)
        account = f"fixture_{language}_{case.split('_', 1)[0]}"
        response = context.request.post(origin + "/home/api/register", headers={"Origin": origin},
            data=dict(username=account, password="test-only-studio-quoted-2026",
                      accepted_terms=True))
        assert response.status == 200, response.text()
        page = context.new_page()
        page.on("request", record_post)
        page.set_default_timeout(6000)
        page.goto(origin + "/home/studio")
        page.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
        if page.locator("html").get_attribute("lang") != language:
            page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang", language)
        page.locator("#name").fill("Sandbox proof")
        page.locator("#redirect").fill("https://studio-app.invalid/return")
        page.locator("#save").click()
        expect(page.locator("#status")).to_have_text(
            "Приватный черновик сохранён." if ru else "Private draft saved.")
        saved = page.evaluate("""async () => {
            const response = await fetch('/home/api/studio',{credentials:'same-origin',cache:'no-store'});
            return {status:response.status,body:await response.json()};
        }""")
        assert saved["status"] == 200 and "apps" in saved["body"], (language,case,saved)
        app = saved["body"]["apps"][0]
        app_id = app["id"]
        page.route(start_url, change_start_response, times=1)
        page.route(studio_api, readback)
        page.locator("#sandbox-consent").check()
        page.locator("#sandbox-start").click()
        expect(page.locator("#refresh-result")).to_be_enabled()
        assert len(posts) == len(records) == 1
        job = records[0]["job_id"]
        assert read_jobs(db, app_id) == [(job, "queued", posts[0]["configuration_digest"])]

        marker = page.evaluate("sessionStorage.getItem(jobStorage())")
        reported = page.locator("#status").text_content()
        result_label = page.locator("#sandbox-job").text_content()
        finished = "Тест завершён" in result_label if ru else "Test completed" in result_label
        recovered = False
        if baseline:
            assert not marker
            assert reported.startswith("Запрос на тест принят." if ru else "Test request accepted.")
            assert finished == (case not in ("accepted", "unknown_status"))
        elif must_hold:
            assert json.loads(marker) == {"intent":job,"digest":posts[0]["configuration_digest"]}
            assert reported.startswith("Запрос не подтверждён." if ru else "Test request not confirmed.")
            assert not finished
            if case in ("different_id", "no_status_readback"):
                page.locator("#refresh-result").click()
            else:
                page.locator("#sandbox-consent").check()
                page.locator("#sandbox-start").click()
            expect(page.locator("#status")).to_have_text(
                "Существующий запрос на тест восстановлен." if ru else "Existing test request recovered.")
            expect(page.locator("#sandbox-job")).to_contain_text("В очереди." if ru else "Queued.")
            assert page.evaluate("sessionStorage.getItem(jobStorage())") is None
            recovered = True
        else:
            assert not marker and not finished
            expect(page.locator("#sandbox-job")).to_contain_text("В очереди." if ru else "Queued.")
            if case == "terminal_ack":
                assert reported.startswith("Запрос на тест подтверждён." if ru else "Test request confirmed.")
            else:
                assert reported.startswith("Запрос на тест принят." if ru else "Test request accepted.")
        if case == "no_status_readback":
            assert synthetic_reads == ([] if baseline else [job])
        assert len(posts) == 1 and not unexpected
        assert read_jobs(db, app_id) == [(job, "queued", posts[0]["configuration_digest"])]
        return dict(case=case, language=language, real_home_receipt_id=job,
                    actual_job_status="queued", shown_completed=finished,
                    original_intent_held=bool(marker), recovered_by_reading_same_id=recovered,
                    post_count=len(posts), persisted_jobs=1, external_requests=len(unexpected))
    finally:
        context.close()


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("--baseline", action="store_true")
    args = cli.parse_args()
    checkout = args.checkout.resolve()
    js = checkout / "home/frontend/studio.js"
    if args.baseline:
        assert blob(js) == ORIGINAL_BLOB
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path="/usr/bin/chromium", args=[
            "--disable-background-networking",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        ])
        version = browser.version
        result = []
        try:
            for language in ("en", "ru"):
                for case in CASES:
                    with home(checkout) as (origin, db):
                        result.append(check(browser, origin, db, language, case, args.baseline))
        finally:
            browser.close()
    print(json.dumps(dict(baseline=args.baseline, browser=version,
                          js_blob=blob(js), js_sha256=sha256(js.read_bytes()).hexdigest(),
                          scenarios=result), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

