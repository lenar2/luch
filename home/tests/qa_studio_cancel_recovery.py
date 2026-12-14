"""Recover a Studio cancellation after the POST receipt and first GET both disappear."""

from argparse import ArgumentParser
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from qa_studio_cancel_queued import CANCEL, page_for, queue_app
from qa_studio_exact_test_recovery import register, studio_get
from qa_studio_launch_receipt import START_ROUTE, home, read_jobs


def open_app(page, name):
    page.reload()
    page.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
    page.locator("#apps").get_by_role("button", name=name, exact=True).click()
    expect(page.locator("#preview-name")).to_have_text(name)
    expect(page.locator("#refresh-result")).to_be_enabled()


def run(browser, origin, db, language, case, before):
    ru = language == "ru"
    context = browser.new_context(service_workers="block", viewport={"width":390 if ru else 1150,"height":844})
    outside, posts, reads, committed = [], [], [], []
    label = "Queued isolated app"
    studio_api = origin + "/home/api/studio"
    later_id = "a7" * 16

    def network(route):
        if route.request.url.startswith(origin+"/"):
            return route.continue_()
        outside.append(route.request.url)
        route.abort()

    def trace(req):
        if req.url == origin+CANCEL:
            posts.append(req.post_data_json)
        if req.url.startswith(studio_api+"?"):
            reads.append(req.url)

    def lose_post(route):
        if case != "not_committed":
            result = route.fetch()
            assert result.status == 200 and result.json()["job_id"] == original
            committed.append(original)
        route.abort("failed")

    try:
        context.route("**/*", network)
        page = page_for(context, origin, f"cr_{language}_{case}", language)
        app_id, original, digest = queue_app(page, ru)
        exact = f"{studio_api}?app_id={app_id}&job_id={original}"
        page.on("request", trace)
        page.route(origin+CANCEL, lose_post, times=1)
        page.route(exact, lambda route: route.abort("failed"), times=1)
        page.locator("#sandbox-cancel").click()
        unconfirmed = "Отмена не подтверждена" if ru else "Cancellation not confirmed"
        confirmed = "Отмена подтверждена" if ru else "Cancellation confirmed"
        expect(page.locator("#status")).to_contain_text(unconfirmed)
        assert reads == [exact] and posts == [{"id":app_id,"job_id":original}]
        expected = [(original, "queued" if case == "not_committed" else "cancelled", digest)]
        assert read_jobs(db, app_id) == expected
        key = page.evaluate("jobStorage() + '.cancel'")
        assert page.evaluate("k => sessionStorage.getItem(k)", key) == (None if before else original)

        if case == "newer_test":
            sibling = context.new_page()
            try:
                sibling.goto(origin+"/home/studio")
                sibling.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
                later = sibling.evaluate("""async ([route, id, key, digest]) => {
                    const response = await fetch(route, {
                        method:'POST', headers:{'Content-Type':'application/json','X-LUCH-CSRF':csrf},
                        body:JSON.stringify({id, intent_key:key, configuration_digest:digest, synthetic_consent:true}),
                    });
                    return {status:response.status, data:await response.json()};
                }""", [START_ROUTE, app_id, later_id, digest])
                assert later["status"] == 202 and later["data"]["job_id"] == later_id
            finally:
                sibling.close()
            expected.append((later_id,"queued",digest))
        elif case == "switch_account":
            logout = page.evaluate("""async () => (await fetch('/home/api/logout', {
                method:'POST', headers:{'Content-Type':'application/json','X-LUCH-CSRF':csrf}, body:'{}',
            })).status""")
            assert logout == 200
            register(context, origin, f"cr_other_{language}")
            page.reload()
            page.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
            foreign_app, foreign_job, foreign_digest = queue_app(page, ru)
            assert foreign_app != app_id and foreign_job != original
            assert page.evaluate("jobStorage() + '.cancel'") != key

        open_app(page, label)
        reads.clear()
        page.locator("#refresh-result").click()
        expect(page.locator("#refresh-result")).to_be_enabled()
        refresh_reads = len(reads)
        if before or case == "switch_account":
            no_result = "Сохранённого результата пока нет." if ru else "No saved test result yet."
            expect(page.locator("#status")).to_have_text(no_result)
            assert not reads
            if case == "switch_account":
                response = studio_get(page, f"?app_id={app_id}&job_id={original}")
                assert response["status"] == 200 and response["data"]["requested_sandbox_job"] is None
                assert read_jobs(db, foreign_app) == [(foreign_job,"queued",foreign_digest)]
        elif case == "not_committed":
            expect(page.locator("#status")).to_contain_text(unconfirmed)
            assert reads == [exact] and len(posts) == 1 and not committed
            assert page.evaluate("k => sessionStorage.getItem(k)", key) == original
            expect(page.locator("#sandbox-cancel")).to_be_enabled()
            page.locator("#sandbox-cancel").click()
            expect(page.locator("#status")).to_contain_text(confirmed)
            expected = [(original,"cancelled",digest)]
        else:
            expect(page.locator("#status")).to_contain_text(confirmed)
            expect(page.locator("#status")).to_contain_text(original[:8])
            expect(page.locator("#sandbox-job")).to_contain_text("В очереди." if ru else "Queued.")
            assert reads == [exact]
        remaining = original if case == "switch_account" else None
        assert page.evaluate("k => sessionStorage.getItem(k)", key) == remaining
        assert len(posts) == (2 if case == "not_committed" else 1)
        assert read_jobs(db, app_id) == expected and not outside
        return {"language":language,"case":case,"before":before,"original":original,
                "latest":later_id if case=="newer_test" else None,"exact_reads_on_refresh":refresh_reads,
                "cancel_posts":len(posts),"automatic_cancel_posts_after_reopen":0}
    finally:
        context.close()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--before", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        try:
            for language in ("ru", "en"):
                for case in ("newer_test",) if args.before else ("newer_test", "not_committed", "switch_account"):
                    with home(args.checkout.resolve()) as (origin, db):
                        print(json.dumps(run(browser, origin, db, language, case, args.before)), flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
