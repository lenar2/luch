"""Verify cancellation of the exact queued Studio test through Home and SQLite."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from qa_studio_exact_test_recovery import register, studio_get
from qa_studio_launch_receipt import home, read_jobs


CANCEL = "/home/api/studio/sandbox/cancel"
CLAIM = """
import json, sqlite3, sys
import studio_sandbox
with sqlite3.connect(sys.argv[1]) as database:
    database.row_factory = sqlite3.Row
    result = studio_sandbox.claim(database)
    print(json.dumps(result[0] if result else None))
"""
RACE = """
from concurrent.futures import ThreadPoolExecutor
import json, sqlite3, sys, threading
import studio_sandbox

db, app_id, job_id = sys.argv[1:]
with sqlite3.connect(db) as database:
    owner, = database.execute("SELECT user_id FROM studio_apps WHERE id=?", (app_id,)).fetchone()
barrier = threading.Barrier(2)

def act(cancel):
    with sqlite3.connect(db) as database:
        database.row_factory = sqlite3.Row
        barrier.wait(timeout=4)
        if cancel:
            return studio_sandbox.cancel(database, owner, {"id": app_id, "job_id": job_id})[0]
        attempt = studio_sandbox.claim(database)
        return attempt[0] if attempt else None

with ThreadPoolExecutor(max_workers=2) as pool:
    cancelled, claimed = (pending.result(timeout=6) for pending in
                          [pool.submit(act, True), pool.submit(act, False)])
assert (cancelled, claimed) in [(200, None), (409, job_id)], (cancelled, claimed)
print(json.dumps("cancelled" if cancelled == 200 else "running"))
"""


def queue_fixture(checkout, db, script, *args):
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(checkout/"home/app"),
           "LUCH_STUDIO_ISOLATED_SANDBOX": "1"}
    result = subprocess.run([sys.executable, "-B", "-c", script, str(db), *args], env=env,
                            check=True, capture_output=True, text=True, timeout=8)
    return json.loads(result.stdout)


def page_for(context, origin, username, lang):
    register(context, origin, username)
    page = context.new_page()
    page.set_default_timeout(6000)
    page.goto(origin+"/home/studio")
    page.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
    if page.locator("html").get_attribute("lang") != lang:
        page.locator("#language").click()
    return page


def post_cancel(page, app_id, job_id):
    return page.evaluate("""async ([route, id, job_id]) => {
        const response = await fetch(route, {
            method:'POST', headers:{'Content-Type':'application/json','X-LUCH-CSRF':csrf},
            body:JSON.stringify({id, job_id}),
        });
        return {status:response.status, data:await response.json()};
    }""", [CANCEL, app_id, job_id])


def queue_app(page, ru):
    page.locator("#name").fill("Queued isolated app")
    page.locator("#redirect").fill("https://studio-fixture.invalid/callback")
    page.locator("#save").click()
    expect(page.locator("#status")).to_have_text("Приватный черновик сохранён." if ru else "Private draft saved.")
    page.locator("#sandbox-consent").check()
    page.locator("#sandbox-start").click()
    expect(page.locator("#sandbox-job")).to_contain_text("В очереди." if ru else "Queued.")
    app, = studio_get(page)["data"]["apps"]
    assert app["sandbox_job"]["status"] == "queued"
    return app["id"], app["sandbox_job"]["job_id"], app["configuration_digest"]


def check(browser, checkout, origin, db, lang, scenario, before):
    ru = lang == "ru"
    context = browser.new_context(service_workers="block",
                                  viewport={"width":390 if ru else 1150,"height":844})
    outside = []

    def network(route):
        if route.request.url.startswith(origin+"/"):
            return route.continue_()
        outside.append(route.request.url)
        route.abort()

    try:
        context.route("**/*", network)
        page = page_for(context, origin, f"cancel_{lang}_{scenario}", lang)
        app_id, job_id, digest = queue_app(page, ru)
        if before:
            response = post_cancel(page, app_id, job_id)
            assert response["status"] == 404 and page.locator("#sandbox-cancel").count() == 0
            assert read_jobs(db, app_id) == [(job_id, "queued", digest)]
            assert not outside
            return {"language":lang,"case":"baseline_no_cancel","cancel_http":404,"job_status":"queued"}

        cancel = page.locator("#sandbox-cancel")
        expect(cancel).to_be_visible()
        if scenario == "claim_first":
            assert queue_fixture(checkout, db, CLAIM) == job_id
        else:
            foreign = browser.new_context(service_workers="block")
            try:
                foreign.route("**/*", network)
                foreign_page = page_for(foreign, origin, f"other_{lang}", lang)
                missing = post_cancel(foreign_page, app_id, job_id)
                assert missing["status"] == 404
                assert read_jobs(db, app_id) == [(job_id, "queued", digest)]
            finally:
                foreign.close()

        cancel_posts, committed = [], []
        page.on("request", lambda req: cancel_posts.append(req.post_data_json) if req.url == origin+CANCEL else None)

        def drop_cancel_response(route):
            response = route.fetch()
            committed.append((response.status, response.json()))
            route.abort("failed")

        page.route(origin+CANCEL, drop_cancel_response, times=1)
        cancel.click()
        if scenario == "claim_first":
            expect(page.locator("#sandbox-job")).to_contain_text("Выполняется" if ru else "is running")
            expect(page.locator("#status")).to_contain_text("уже начался" if ru else "already started")
            assert committed[0][0] == 409
            assert read_jobs(db, app_id) == [(job_id, "running", digest)]
            state = "running"
        else:
            expect(page.locator("#sandbox-job")).to_contain_text("Отменён в очереди" if ru else "Cancelled while queued")
            expect(page.locator("#status")).to_contain_text("Отмена подтверждена" if ru else "Cancellation confirmed")
            expect(page.locator("#status")).to_contain_text(job_id[:8])
            assert committed == [(200, {"ok":True,"job_id":job_id,"status":"cancelled"})]
            assert read_jobs(db, app_id) == [(job_id, "cancelled", digest)]
            assert queue_fixture(checkout, db, CLAIM) is None
            state = "cancelled"
        expect(cancel).to_be_hidden()
        assert cancel_posts == [{"id":app_id,"job_id":job_id}] and not outside
        race = None
        if state == "cancelled":
            repeated = post_cancel(page, app_id, job_id)
            assert repeated["status"] == 200 and repeated["data"] == committed[0][1]
            assert read_jobs(db, app_id) == [(job_id, state, digest)]
            assert queue_fixture(checkout, db, CLAIM) is None
            page.locator("#name").fill("Updated after cancellation")
            page.locator("#save").click()
            expect(page.locator("#preview-name")).to_have_text("Updated after cancellation")
            expect(page.locator("#sandbox-job")).to_contain_text("Отменён в очереди" if ru else "Cancelled while queued")
            saved = studio_get(page)["data"]["apps"][0]
            latest_digest = saved["configuration_digest"]
            assert latest_digest != digest and not saved["sandbox_job"]["configuration_current"]
            page.locator("#sandbox-consent").check()
            page.locator("#sandbox-start").click()
            expect(page.locator("#sandbox-job")).to_contain_text("В очереди." if ru else "Queued.")
            later = studio_get(page)["data"]["apps"][0]["sandbox_job"]["job_id"]
            assert later != job_id
            race = queue_fixture(checkout, db, RACE, app_id, later)
            assert sorted(read_jobs(db, app_id)) == sorted([(job_id, state, digest), (later, race, latest_digest)])
        return {"language":lang,"case":scenario,"job_status":state,"original_id":job_id,
                "initial_cancel_http":committed[0][0],"automatic_cancel_posts":1,"parallel_outcome":race}
    finally:
        context.close()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--before", action="store_true")
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        try:
            for lang in ("ru", "en"):
                for scenario in ("lost_ack",) if args.before else ("lost_ack", "claim_first"):
                    with home(checkout) as (origin, db):
                        print(json.dumps(check(browser, checkout, origin, db, lang, scenario, args.before)),
                              flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
