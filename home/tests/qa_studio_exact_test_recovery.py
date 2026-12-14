"""Recover an earlier Studio attempt after a newer run became the latest."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from qa_studio_launch_receipt import START_ROUTE, home, read_jobs


LOGIN = 'studio-exact-test-password'
NEWER = 'a4' * 16


def register(context, origin, username):
    response = context.request.post(origin+'/home/api/register', headers={'Origin': origin},
        data={'username': username, 'password': LOGIN, 'accepted_terms': True})
    assert response.status == 200, response.text()


def studio_get(page, suffix=''):
    return page.evaluate("""async suffix => {
        const response = await fetch('/home/api/studio'+suffix, {cache:'no-store'});
        return {status:response.status, data:await response.json()};
    }""", suffix)


def finish_interrupted(checkout, db, job):
    script = """
import sqlite3,sys
import studio_sandbox
with sqlite3.connect(sys.argv[1]) as c:
    c.row_factory=sqlite3.Row
    attempt=studio_sandbox.claim(c)
    assert attempt[0]==sys.argv[2]
    assert studio_sandbox.recover_interrupted(c)==1
"""
    env = {'PATH': os.environ['PATH'], 'PYTHONPATH': str(checkout/'home/app'),
           'LUCH_STUDIO_ISOLATED_SANDBOX': '1'}
    subprocess.run([sys.executable, '-B', '-c', script, str(db), job], env=env, check=True, timeout=8)


def check(browser, checkout, origin, db, lang, action, before):
    context = browser.new_context(service_workers='block',
        viewport={'width': 390 if lang == 'ru' else 1150, 'height': 844})
    browser_posts, committed, exact_reads, outside = [], [], [], []
    start = origin+START_ROUTE
    studio_api = origin+'/home/api/studio'
    ru = lang == 'ru'
    tag = lang + '_' + action

    def routing(route):
        if route.request.url.startswith(origin+'/'):
            return route.continue_()
        outside.append(route.request.url)
        route.abort()

    def trace(request):
        if request.url == start and request.method == 'POST':
            browser_posts.append(request.post_data_json)
        if request.url.startswith(studio_api+'?') and request.method == 'GET':
            exact_reads.append(request.url)

    def drop_after_commit(route):
        result = route.fetch()
        assert result.status == 202
        committed.append(result.json()['job_id'])
        route.abort('failed')

    try:
        context.route('**/*', routing)
        register(context, origin, 'older_'+tag)
        page = context.new_page()
        page.set_default_timeout(6000)
        page.on('request', trace)
        page.goto(origin+'/home/studio')
        page.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
        if page.locator('html').get_attribute('lang') != lang:
            page.locator('#language').click()
        page.locator('#name').fill('Saved app for two adjacent tests')
        page.locator('#redirect').fill('https://studio-fixture.invalid/callback')
        page.locator('#save').click()
        expect(page.locator('#status')).to_have_text('Приватный черновик сохранён.' if ru else 'Private draft saved.')
        app, = studio_get(page)['data']['apps']
        app_id, digest = app['id'], app['configuration_digest']
        page.route(start, drop_after_commit, times=1)
        page.locator('#sandbox-consent').check()
        page.locator('#sandbox-start').click()
        expect(page.locator('#status')).to_contain_text('Запрос не подтверждён.' if ru else 'Test request not confirmed.')
        original, = committed
        assert original != NEWER and len(browser_posts) == 1
        assert json.loads(page.evaluate('sessionStorage.getItem(jobStorage())'))['intent'] == original

        finish_interrupted(checkout, db, original)
        other_tab = context.new_page()
        other_tab.goto(origin+'/home/studio')
        other_tab.wait_for_function("() => typeof storageKey === 'string' && !!storageKey")
        later = other_tab.evaluate("""async ([route, id, key, digest]) => {
            const response = await fetch(route, {
                method:'POST', headers:{'Content-Type':'application/json','X-LUCH-CSRF':csrf},
                body:JSON.stringify({id, intent_key:key, configuration_digest:digest, synthetic_consent:true}),
            });
            return {status:response.status, data:await response.json()};
        }""", [START_ROUTE, app_id, NEWER, digest])
        other_tab.close()
        assert later['status'] == 202 and later['data']['job_id'] == NEWER, later
        expected_jobs = [(original, 'interrupted', digest), (NEWER, 'queued', digest)]
        assert sorted(read_jobs(db, app_id)) == sorted(expected_jobs)
        ordinary = studio_get(page)['data']
        assert ordinary['apps'][0]['sandbox_job']['job_id'] == NEWER

        if action == 'refresh':
            page.locator('#refresh-result').click()
        else:
            page.locator('#sandbox-consent').check()
            page.locator('#sandbox-start').click()
        expect(page.locator('#sandbox-job')).to_contain_text('В очереди.' if ru else 'Queued.')
        if before:
            stale = ('Сохранённого результата пока нет.' if ru else 'No saved test result yet.') if action == 'refresh' else (
                     'Предыдущий тест ещё выполняется.' if ru else 'A previous test is active.')
            expect(page.locator('#status')).to_contain_text(stale)
            assert json.loads(page.evaluate('sessionStorage.getItem(jobStorage())'))['intent'] == original
            assert not exact_reads
        else:
            expect(page.locator('#status')).to_contain_text(original[:8])
            expect(page.locator('#status')).to_contain_text('прерван' if ru else 'interrupted')
            assert page.evaluate('sessionStorage.getItem(jobStorage())') is None
            assert exact_reads == [f'{studio_api}?app_id={app_id}&job_id={original}']
            page.remove_listener('request', trace)
            suffix = f'?app_id={app_id}&job_id={original}'
            scoped = studio_get(page, suffix)['data']
            assert scoped['requested_sandbox_job']['job_id'] == original
            assert scoped['requested_sandbox_job']['status'] == 'interrupted'
            assert scoped['apps'][0]['sandbox_job']['job_id'] == NEWER
            assert 'requested_sandbox_job' not in ordinary
            assert studio_get(page, f'?app_id={app_id}&job_id=')['status'] == 400
            assert studio_get(page, suffix+'&job_id='+original)['status'] == 400
            missing_id = 'e1'*16
            assert studio_get(page, f'?app_id={app_id}&job_id={missing_id}')['data']['requested_sandbox_job'] is None
            foreign = browser.new_context(service_workers='block')
            try:
                register(foreign, origin, 'other_'+tag)
                foreign_page = foreign.new_page()
                foreign_page.goto(origin+'/home/studio')
                missing = studio_get(foreign_page, suffix)
                assert missing['status'] == 200 and missing['data']['requested_sandbox_job'] is None
            finally:
                foreign.close()
        assert len(browser_posts) == 1 and not outside
        assert sorted(read_jobs(db, app_id)) == sorted(expected_jobs)
        return {'language':lang,'action':action,'older_attempt_recovered':not before,'original_id':original,
                'original_status':'interrupted','latest_status':'queued','browser_start_requests':len(browser_posts),
                'exact_status_checks':len(exact_reads),'extra_jobs_on_recovery':0}
    finally:
        context.close()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--before', action='store_true')
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        try:
            for locale in ('ru','en'):
                for action in ('refresh','retry'):
                    with home(checkout) as (origin, db):
                        print(json.dumps(check(browser, checkout, origin, db, locale, action, args.before)), flush=True)
        finally:
            browser.close()


if __name__ == '__main__':
    main()
