const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const http = require('node:http');
const path = require('node:path');
const { chromium } = require('playwright');

const frontend = path.resolve(__dirname, '../frontend');
const assets = {
  '/home/': ['index.html', 'text/html'],
  '/home/app.css': ['app.css', 'text/css'],
  '/home/app.js': ['app.js', 'application/javascript'],
  '/home/core-settings-panel.js': ['core-settings-panel.js', 'application/javascript'],
  '/home/core-settings-panel.css': ['core-settings-panel.css', 'text/css'],
  '/home/mark.svg': ['mark.svg', 'image/svg+xml'],
  '/home/brand-wordmark.svg': ['brand-wordmark.svg', 'image/svg+xml'],
};
const id = 'a0b1c2d3-0123-4abc-8def-0123456789ab';
const artifactPath = '/home/api/core/artifacts/' + id;
const jobsPath = '/home/api/core/native-jobs';
const pendingId = '10000000-0000-4000-8000-000000000003';
const pattern = Buffer.from(Array.from({length: 256}, (_, index) => (index * 97 + 53) % 256));
const bytes = Buffer.alloc(2 * 1024 * 1024, pattern);

function json(res, status, data) {
  res.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'});
  res.end(JSON.stringify(data));
}

(async () => {
  const downloads = [];
  const nativeJobsReads = [];
  const cancellations = [];
  const unexpected = [];
  const links = {A: true, B: true};
  const grants = {A: true, B: false};
  let holdA = false, startedA, releaseA;
  const pendingA = new Promise(resolve => { startedA = resolve; });
  const blockedA = new Promise(resolve => { releaseA = resolve; });
  let holdJobsA = false, startedJobsA, releaseJobsA;
  const pendingJobsA = new Promise(resolve => { startedJobsA = resolve; });
  const blockedJobsA = new Promise(resolve => { releaseJobsA = resolve; });
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const account = /(?:^|; *)fixture=(A|B)/.exec(req.headers.cookie || '')?.[1];
    if (req.method === 'POST' && url.pathname === '/home/api/logout') {
      res.setHeader('Set-Cookie', 'fixture=; Max-Age=0; Path=/');
      return json(res, 200, {ok: true});
    }
    if (req.method === 'POST' && url.pathname === '/home/api/login') {
      let raw = '';
      for await (const chunk of req) raw += chunk;
      assert.equal(JSON.parse(raw).username, 'B');
      res.setHeader('Set-Cookie', 'fixture=B; Path=/');
      return json(res, 200, {ok: true});
    }
    if (req.method === 'POST' && url.pathname === jobsPath + '/cancel') {
      let raw = '';
      for await (const chunk of req) raw += chunk;
      assert.equal(account, 'A');
      assert.deepEqual(JSON.parse(raw), {jobId: pendingId});
      assert.equal(req.headers['x-luch-csrf'], 'fixture-A');
      cancellations.push(pendingId);
      return json(res, 200, {ok: true, cancelled: true, job: {id: pendingId, state: 'DONE', error: 'CANCELLED_BY_USER'}});
    }
    if (req.method !== 'GET') {
      unexpected.push([req.method, url.pathname]);
      return json(res, 405, {});
    }
    if (url.pathname === '/home/api/state') {
      return json(res, 200, {authenticated: !!account, username: account, csrf: 'fixture-' + account});
    }
    if (url.pathname === '/home/api/agent') {
      return json(res, 200, {configured: false, authorized: false, jobs: []});
    }
    if (url.pathname === '/home/api/core') {
      if (account === 'A' && holdA) {
        startedA();
        await blockedA;
      }
      return json(res, 200, {
        configured: true, linked: !!account, session_ready: !!links[account], jobs: [],
        catalog: {observed_at: 1700000000, tools: ['job_status', 'job_list'].map(name => ({name, available: !!grants[account]}))},
      });
    }
    if (url.pathname === jobsPath) {
      nativeJobsReads.push(account);
      if (account !== 'A') return json(res, 403, {});
      if (holdJobsA) {
        startedJobsA();
        await blockedJobsA;
      }
      return json(res, 200, {partial: true, canCancel: true, jobs: [
        {id, tool: 'files_read', state: 'DONE'},
        {id: '10000000-0000-4000-8000-000000000001', tool: 'terminal_exec', state: 'CLAIMED', outcomeUnknown: true},
        {id: '10000000-0000-4000-8000-000000000002', tool: 'files_write', state: 'DONE', error: 'RESOURCE_GRANT_REVOKED_BEFORE_CLAIM'},
        {id: pendingId, tool: 'terminal_exec', state: cancellations.length ? 'DONE' : 'PENDING',
         ...(cancellations.length ? {error: 'CANCELLED_BY_USER'} : {})},
      ]});
    }
    if (url.pathname === artifactPath) {
      downloads.push({path: req.url, account, authorization: req.headers.authorization});
      if (account !== 'A' || !links.A || !grants.A) return json(res, 404, {});
      res.writeHead(200, {
        'Content-Type': 'application/octet-stream',
        'Content-Disposition': 'attachment; filename="saved.bin"',
        'Cache-Control': 'no-store',
      });
      return res.end(bytes);
    }
    const asset = assets[url.pathname];
    if (!asset) {
      if (url.pathname.startsWith('/home/api/')) unexpected.push([req.method, url.pathname]);
      return json(res, 404, {});
    }
    res.writeHead(200, {'Content-Type': asset[1]});
    res.end(await fs.readFile(path.join(frontend, asset[0])));
  });
  let browser;
  try {
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const origin = `http://127.0.0.1:${server.address().port}`;
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH});
    const context = await browser.newContext({acceptDownloads: true, viewport: {width: 390, height: 900}});
    await context.addCookies([{name: 'fixture', value: 'A', url: origin}]);
    const page = await context.newPage();
    await page.goto(origin + '/home/#assistants');
    const form = page.locator('#home-core-artifact');
    const input = page.getByLabel('Core job UUID');
    const button = page.getByRole('button', {name: 'Download saved file'});
    const jobsButton = page.getByRole('button', {name: 'Check recent Core jobs'});
    const jobs = page.locator('#home-core-jobs');
    const language = page.locator('[data-language]:visible').first();
    const isCoreResponse = response => new URL(response.url()).pathname === '/home/api/core';
    await form.waitFor({timeout: 5000});
    await jobsButton.click();
    await jobs.getByText('terminal_exec · Outcome not verified').waitFor();
    await jobs.getByText('files_write · Access revoked before dispatch').waitFor();
    await page.getByText('Core reports a partial list.').waitFor();
    await jobs.getByRole('button', {name: 'Use ID for download'}).click();
    assert.equal(await input.inputValue(), id);
    assert.deepEqual(nativeJobsReads, ['A']);
    assert.deepEqual(downloads, []);
    console.log('PASS explicit scoped status read and selection without a download or new job');
    await jobs.getByRole('button', {name: 'Cancel waiting job'}).click();
    await page.getByText('Job cancelled.', {exact: true}).waitFor();
    assert.deepEqual(cancellations, [pendingId]);
    assert.deepEqual(nativeJobsReads, ['A']);
    assert.equal(await jobs.getByRole('button', {name: 'Cancel waiting job'}).count(), 0);
    console.log('PASS one cancellation call with same-origin session and no automatic list or retry');
    await input.fill('rtr:' + id);
    assert.equal(await button.isDisabled(), true);
    assert.deepEqual(downloads, []);
    await input.fill(id.toUpperCase());
    const [download] = await Promise.all([page.waitForEvent('download'), button.click()]);
    assert.equal(download.suggestedFilename(), 'saved.bin');
    assert.deepEqual(await fs.readFile(await download.path()), bytes);
    assert.deepEqual(downloads, [{path: artifactPath, account: 'A', authorization: undefined}]);
    console.log('PASS same-origin cookie download with original filename and exact 2 MiB file');

    // Keep A's status list and discovery open while the same document refreshes to B.
    holdJobsA = true;
    await jobsButton.click();
    await pendingJobsA;
    holdA = true;
    await Promise.all([page.waitForRequest(request => new URL(request.url()).pathname === '/home/api/core'),
                       language.click()]);
    await pendingA;
    await page.locator('#logout').click();
    await page.locator('[data-login-shortcut]').click();
    await page.locator('#login-username').fill('B');
    await page.locator('#login-password').fill('fixture-only-password');
    await Promise.all([
      page.waitForResponse(isCoreResponse),
      page.locator('#login-form button[type=submit]').click(),
    ]);
    await page.waitForFunction(() => document.getElementById('user-chip').textContent === 'B');
    await page.locator('.workspace-agent-banner [data-go="assistants"]').click();
    await form.waitFor({state: 'hidden'});
    const old = page.waitForResponse(isCoreResponse);
    const oldList = page.waitForResponse(response => new URL(response.url()).pathname === jobsPath);
    releaseA();
    releaseJobsA();
    await Promise.all([(await old).finished(), (await oldList).finished()]);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await form.isHidden(), true);
    assert.equal(await page.locator('#home-core-artifact-id').inputValue(), '');
    assert.equal(downloads.length, 1);
    assert.equal(await jobs.isHidden(), true);
    assert.equal(await jobs.textContent(), '');
    assert.deepEqual(nativeJobsReads, ['A', 'A']);
    console.log('PASS late A catalogue and status list cannot expose previous jobs in B');

    grants.B = true;
    links.B = false;
    await Promise.all([page.waitForResponse(isCoreResponse), language.click()]);
    assert.equal(await form.isHidden(), true);
    links.B = true;
    await Promise.all([page.waitForResponse(isCoreResponse), language.click()]);
    await form.waitFor();
    assert.equal(await page.locator('#home-core-artifact-id').inputValue(), '');
    assert.equal(await page.locator('#home-core-artifact-download').isDisabled(), true);
    await page.locator('#logout').click();
    await form.waitFor({state: 'hidden'});
    assert.equal(await form.isHidden(), true);
    assert.deepEqual(unexpected, []);
    assert.equal(downloads.length, 1);
    console.log('PASS catalogue grant alone does not enable download without a bound session');
  } finally {
    releaseA();
    if (browser) await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
