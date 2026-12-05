const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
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
const imageId = 'a0b1c2d3-0123-4abc-8def-0123456789ac';
const imagePath = '/home/api/core/artifacts/' + imageId;
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAIAAAABCAIAAAB7QOjdAAAAD0lEQVR4nGP4z8DA8J8BAAf/Af8Bf4mnAAAAAElFTkSuQmCC', 'base64');
const documentId = 'a0b1c2d3-0123-4abc-8def-0123456789ad';
const documentPath = '/home/api/core/artifacts/' + documentId;
const documentBytes = Buffer.from('Сохранённый отчёт\nДанные за 6 декабря.\n');
const statId = '10000000-0000-4000-8000-000000000004';
const statArtifactPath = '/home/api/core/artifacts/' + statId;
const jobsPath = '/home/api/core/native-jobs';
const pendingId = '10000000-0000-4000-8000-000000000003';
const pattern = Buffer.from(Array.from({length: 256}, (_, index) => (index * 97 + 53) % 256));
const bytes = Buffer.alloc(2 * 1024 * 1024, pattern);
const unicodeName = 'Отчёт 2026.csv';

function json(res, status, data) {
  res.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'});
  res.end(JSON.stringify(data));
}

(async () => {
  const artifactReads = [];
  const imageReads = [];
  const documentReads = [];
  const downloadedFiles = [];
  const nativeJobsReads = [];
  const stateReads = [];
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
  let holdArtifactA = false, releaseArtifactA, finishedArtifactA;
  let disposition = 'attachment; filename="saved file.bin"';
  let artifactStatus = 200;
  let imageMode = 'ready', releaseImage, imageStarted;
  let documentGate, releaseDocument;
  const blockedImage = new Promise(resolve => { releaseImage = resolve; });
  const pendingImage = new Promise(resolve => { imageStarted = resolve; });
  const blockedArtifactA = new Promise(resolve => { releaseArtifactA = resolve; });
  const sentArtifactA = new Promise(resolve => { finishedArtifactA = resolve; });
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
    if (req.method === 'POST' && url.pathname === '/home/api/core/revoke') {
      assert.equal(account, 'A');
      assert.equal(req.headers['x-luch-csrf'], 'fixture-A');
      links.A = false;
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
      stateReads.push(account);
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
    if (url.pathname === '/home/api/core/chats') {
      return links[account] ? json(res, 200, {ok: true, jobs: []}) : json(res, 403, {});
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
        {id: statId, tool: 'files_read', state: 'DONE'},
        {id: '10000000-0000-4000-8000-000000000001', tool: 'terminal_exec', state: 'CLAIMED', outcomeUnknown: true},
        {id: '10000000-0000-4000-8000-000000000002', tool: 'files_write', state: 'DONE', error: 'RESOURCE_GRANT_REVOKED_BEFORE_CLAIM'},
        {id: pendingId, tool: 'terminal_exec', state: cancellations.length ? 'DONE' : 'PENDING',
         ...(cancellations.length ? {error: 'CANCELLED_BY_USER'} : {})},
      ]});
    }
    if (url.pathname === imagePath) {
      const csrf = req.headers['x-luch-csrf'];
      const preview = url.search === '?view=image';
      imageReads.push({account, csrf, preview});
      if (!account) return json(res, 401, {});
      if (csrf !== 'fixture-' + account || !links[account]) return json(res, 403, {});
      if (account !== 'A' || imageMode === 'pending') return json(res, 404, {});
      if (preview && imageMode === 'unsupported') return json(res, 415, {});
      if (preview && imageMode === 'lost') return json(res, 503, {});
      const content = imageMode === 'bad-image' ? Buffer.from('not PNG') : png;
      const digest = imageMode === 'bad-hash' ? '0'.repeat(64) : createHash('sha256').update(content).digest('hex');
      res.writeHead(200, {
        'Content-Type': preview ? 'image/png' : 'application/octet-stream',
        'Content-Disposition': 'attachment; filename="provider-output.png"',
        'Content-Length': content.length,
        'Cache-Control': 'no-store',
        'X-LUCH-Artifact-SHA256': digest,
      });
      if (imageMode === 'blocked') {
        res.flushHeaders();
        imageStarted();
        await blockedImage;
      }
      if (!res.destroyed) res.end(content);
      return;
    }
    if (url.pathname === documentPath) {
      const csrf = req.headers['x-luch-csrf'];
      documentReads.push({account, csrf, search:url.search});
      if (!account) return json(res, 401, {});
      if (csrf !== 'fixture-' + account || !links[account]) return json(res, 403, {});
      if (account !== 'A') return json(res, 404, {});
      res.writeHead(200, {
        'Content-Type': 'application/octet-stream',
        'Content-Disposition': 'attachment; filename="saved-report.txt"',
        'Content-Length': documentBytes.length,
        'Cache-Control': 'no-store',
      });
      if (documentGate) {
        res.flushHeaders();
        await documentGate;
      }
      if (!res.destroyed) res.end(documentBytes);
      return;
    }
    if (url.pathname === artifactPath || url.pathname === statArtifactPath) {
      artifactReads.push({path: req.url, account, authorization: req.headers.authorization});
      if (url.pathname === statArtifactPath || account !== 'A' || !links.A || !grants.A) return json(res, 404, {});
      if (artifactStatus !== 200) return json(res, artifactStatus, {});
      res.writeHead(200, {
        'Content-Type': 'application/octet-stream',
        'Content-Disposition': disposition,
        'Content-Length': bytes.length,
        'Cache-Control': 'no-store',
      });
      if (holdArtifactA) {
        res.write(bytes.subarray(0, 1024));
        await blockedArtifactA;
        if (!res.destroyed) res.end(bytes.subarray(1024));
        finishedArtifactA();
        return;
      }
      return res.end(bytes);
    }
    const asset = assets[url.pathname];
    if (!asset) {
      if (url.pathname.startsWith('/home/api/')) unexpected.push([req.method, url.pathname]);
      return json(res, 404, {});
    }
    res.writeHead(200, {
      'Content-Type': asset[1],
      'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    });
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
    page.setDefaultTimeout(5000);
    page.on('download', download => downloadedFiles.push(download));
    await page.goto(origin + '/home/#assistants');
    const form = page.locator('#home-core-artifact');
    const input = page.getByLabel('Core job UUID');
    const button = page.getByRole('button', {name: 'Download saved file'});
    const jobsButton = page.getByRole('button', {name: 'Check recent Core jobs'});
    const jobs = page.locator('#home-core-jobs');
    const savedFile = jobId => jobs.locator('li').filter({hasText: jobId})
      .getByRole('button', {name: 'Check for saved file'});
    const artifactState = page.locator('#home-core-artifact-state');
    const language = page.locator('[data-language]:visible').first();
    const isCoreResponse = response => new URL(response.url()).pathname === '/home/api/core';
    await form.waitFor({timeout: 5000});
    await jobsButton.click();
    await jobs.getByText('terminal_exec · Outcome not verified').waitFor();
    await jobs.getByText('files_write · Access revoked before dispatch').waitFor();
    await page.getByText('Core reports a partial list.').waitFor();
    assert.deepEqual(nativeJobsReads, ['A']);
    assert.deepEqual(artifactReads, []);
    assert.equal(await jobs.getByRole('button', {name: 'Check for saved file'}).count(), 2);
    await savedFile(statId).click();
    await artifactState.getByText('No verified file is available for this job.', {exact: true}).waitFor();
    const [download] = await Promise.all([page.waitForEvent('download'), savedFile(id).click()]);
    assert.equal(download.suggestedFilename(), 'saved file.bin');
    assert.deepEqual(await fs.readFile(await download.path()), bytes);
    assert.equal(await input.inputValue(), '');
    assert.deepEqual(artifactReads, [
      {path: statArtifactPath, account: 'A', authorization: undefined},
      {path: artifactPath, account: 'A', authorization: undefined},
    ]);
    assert.deepEqual(nativeJobsReads, ['A']);
    console.log('PASS mobile row action reads one existing file with original filename and exact 2 MiB; completed stat row reports unavailable');
    await jobs.getByRole('button', {name: 'Cancel waiting job'}).click();
    await page.getByText('Job cancelled.', {exact: true}).waitFor();
    assert.deepEqual(cancellations, [pendingId]);
    assert.deepEqual(nativeJobsReads, ['A']);
    assert.equal(await jobs.getByRole('button', {name: 'Cancel waiting job'}).count(), 0);
    console.log('PASS one cancellation call with same-origin session and no automatic list or retry');
    await input.fill('rtr:' + id);
    assert.equal(await button.isDisabled(), true);
    assert.equal(artifactReads.length, 2);
    await input.fill(id.toUpperCase());
    disposition = `attachment; filename="_____ 2026.csv"; filename*=UTF-8''${encodeURIComponent(unicodeName)}`;
    await button.click();
    await artifactState.getByText(/download started|unavailable right now/).waitFor();
    assert.equal(await artifactState.textContent(), 'Saved file download started.');
    const manualDownload = downloadedFiles[1] || await page.waitForEvent('download');
    assert.equal(manualDownload.suggestedFilename(), unicodeName);
    assert.deepEqual(await fs.readFile(await manualDownload.path()), bytes);
    assert.deepEqual(artifactReads[2], {path: artifactPath, account: 'A', authorization: undefined});
    console.log('PASS manual UUID saves the original Unicode filename and exact bytes; invalid aliases do not read Core');

    // Keep A's artifact body, status list and discovery open across a same-page switch to B.
    holdArtifactA = true;
    await Promise.all([
      page.waitForResponse(response => new URL(response.url()).pathname === artifactPath),
      savedFile(id).click(),
    ]);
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
    releaseArtifactA();
    await Promise.all([(await old).finished(), (await oldList).finished()]);
    await sentArtifactA;
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await form.isHidden(), true);
    assert.equal(await page.locator('#home-core-artifact-id').inputValue(), '');
    assert.equal(artifactReads.length, 4);
    assert.equal(downloadedFiles.length, 2);
    assert.equal(await artifactState.isHidden(), true);
    assert.equal(await jobs.isHidden(), true);
    assert.equal(await jobs.textContent(), '');
    assert.deepEqual(nativeJobsReads, ['A', 'A']);
    console.log('PASS late A artifact body, catalogue and jobs cannot download or expose previous activity in B');

    grants.B = true;
    links.B = false;
    await Promise.all([page.waitForResponse(isCoreResponse), language.click()]);
    assert.equal(await form.isHidden(), true);
    links.B = true;
    await Promise.all([page.waitForResponse(isCoreResponse), language.click()]);
    await form.waitFor();
    assert.equal(await page.locator('#home-core-artifact-id').inputValue(), '');
    assert.equal(await page.locator('#home-core-artifact-download').isDisabled(), true);
    await page.locator('#home-core-artifact-id').fill(id);
    await page.locator('#home-core-artifact-download').click();
    await artifactState.getByText(/No verified file is available for this job|Для этого задания нет доступного проверенного файла/).waitFor();
    assert.deepEqual(artifactReads[4], {path: artifactPath, account: 'B', authorization: undefined});
    await page.locator('#logout').click();
    await form.waitFor({state: 'hidden'});
    assert.equal(await form.isHidden(), true);
    assert.deepEqual(unexpected, []);
    assert.equal(artifactReads.length, 5);
    assert.equal(downloadedFiles.length, 2);
    console.log('PASS bound job_status required; B gets the same unavailable result for a foreign UUID and never downloads A bytes');

    await context.addCookies([{name: 'fixture', value: 'A', url: origin}]);
    await page.goto(origin + '/home/#assistants');
    await form.waitFor();
    const draft = page.locator('#home-core-artifact-id');
    const draftDownload = page.locator('#home-core-artifact-download');
    async function refreshCatalogue(status = 200) {
      if (status !== 200) {
        await page.route('**/home/api/core', route => route.fulfill({
          status, contentType: 'application/json', body: JSON.stringify({error: 'fixture unavailable'}),
        }), {times: 1});
      }
      const [response] = await Promise.all([page.waitForResponse(isCoreResponse), language.click()]);
      assert.equal(response.status(), status);
    }
    async function suspendDraft() {
      await draft.fill(id);
      await refreshCatalogue(503);
      await form.waitFor({state: 'hidden'});
      assert.equal(await draftDownload.isDisabled(), true);
      assert.equal(await draft.inputValue(), id, 'transient catalogue fault must retain the unsent draft');
    }
    async function sameSessionRestored(expected) {
      await refreshCatalogue();
      await form.waitFor();
      assert.equal(await draft.inputValue(), expected);
      assert.equal(await draftDownload.isDisabled(), !expected);
    }

    const readsBeforeDraftRecovery = artifactReads.length;
    await suspendDraft();
    await sameSessionRestored(id);
    assert.equal(artifactReads.length, readsBeforeDraftRecovery);
    const [recoveredDownload] = await Promise.all([page.waitForEvent('download'), draftDownload.click()]);
    assert.deepEqual(await fs.readFile(await recoveredDownload.path()), bytes);
    assert.deepEqual(artifactReads.slice(readsBeforeDraftRecovery), [
      {path: artifactPath, account: 'A', authorization: undefined},
    ]);
    console.log('PASS same-session recovery retains the UUID and only one explicit click reads the file');

    await suspendDraft();
    await refreshCatalogue(401);
    await page.waitForFunction(() => document.getElementById('home-core-artifact-id').value === '');
    await sameSessionRestored('');
    await suspendDraft();
    grants.A = false;
    await refreshCatalogue();
    await page.waitForFunction(() => document.getElementById('home-core-artifact-id').value === '');
    grants.A = true;
    await sameSessionRestored('');
    await suspendDraft();
    await Promise.all([page.waitForResponse(isCoreResponse), page.locator('#home-core-revoke').click()]);
    assert.equal(links.A, false);
    assert.equal(await draft.inputValue(), '');
    links.A = true;
    await sameSessionRestored('');
    console.log('PASS confirmed 401, missing job_status grant and explicit unlink clear the suspended UUID');

    await suspendDraft();
    await page.locator('#logout').click();
    await page.locator('[data-login-shortcut]').click();
    await page.locator('#login-username').fill('B');
    await page.locator('#login-password').fill('fixture-only-password');
    await Promise.all([page.waitForResponse(isCoreResponse), page.locator('#login-form button[type=submit]').click()]);
    await page.locator('.workspace-agent-banner [data-go="assistants"]').click();
    await form.waitFor();
    assert.equal(await page.locator('#user-chip').textContent(), 'B');
    assert.equal(await draft.inputValue(), '');
    assert.equal(await draftDownload.isDisabled(), true);
    assert.equal(artifactReads.length, readsBeforeDraftRecovery + 1);
    assert.deepEqual(unexpected, []);
    console.log('PASS a same-page switch to an eligible B clears the suspended A draft with no read');

    await context.addCookies([{name: 'fixture', value: 'A', url: origin}]);
    await page.goto(origin + '/home/#assistants');
    await form.waitFor();
    await suspendDraft();
    await page.reload();
    await form.waitFor();
    assert.equal(await draft.inputValue(), '');
    assert.equal(artifactReads.length, readsBeforeDraftRecovery + 1);
    console.log('PASS a suspended draft is not restored after a page reload');

    const downloadsBeforeDenial = downloadedFiles.length;
    for (const status of [401, 403]) {
      artifactStatus = status;
      await draft.fill(id);
      const [response] = await Promise.all([
        page.waitForResponse(response => new URL(response.url()).pathname === artifactPath),
        draftDownload.click(),
      ]);
      assert.equal(response.status(), status);
      await form.waitFor({state: 'hidden'});
      assert.equal(await draft.inputValue(), '');
      await sameSessionRestored('');
    }
    assert.equal(downloadedFiles.length, downloadsBeforeDenial);
    assert.equal(artifactReads.length, readsBeforeDraftRecovery + 3);
    console.log('PASS direct 401 and 403 file responses clear the draft and never download');

    await suspendDraft();
    const otherTab = await context.newPage();
    await otherTab.goto(origin + '/home/');
    await otherTab.locator('#logout').click();
    await otherTab.locator('[data-login-shortcut]').click();
    await otherTab.locator('#login-username').fill('B');
    await otherTab.locator('#login-password').fill('fixture-only-password');
    await otherTab.locator('#login-form button[type=submit]').click();
    await otherTab.waitForFunction(() => document.getElementById('user-chip').textContent === 'B');
    assert.equal(await page.locator('#user-chip').textContent(), 'A');
    assert.equal(await draft.inputValue(), id);
    const readsBeforeTabSwitch = artifactReads.length;
    const stateReadsBeforeTabSwitch = stateReads.length;
    await sameSessionRestored('');
    assert.equal(await page.locator('#user-chip').textContent(), 'B');
    assert.deepEqual(stateReads.slice(stateReadsBeforeTabSwitch), ['B']);
    assert.equal(artifactReads.length, readsBeforeTabSwitch);
    await otherTab.close();
    console.log('PASS normal login B in another tab cannot restore A’s UUID under the new cookie');

    await context.addCookies([{name: 'fixture', value: 'A', url: origin}]);
    await page.goto(origin + '/home/#assistants');
    await form.waitFor();
    await draft.fill(id);
    const stateReadsBeforeHealthyRefresh = stateReads.length;
    await sameSessionRestored(id);
    assert.equal(stateReads.length, stateReadsBeforeHealthyRefresh);
    await suspendDraft();
    await page.route('**/home/api/state', route => route.fulfill({
      status: 503, contentType: 'application/json', body: JSON.stringify({error: 'fixture state unavailable'}),
    }), {times: 1});
    const [stateFailure] = await Promise.all([
      page.waitForResponse(response => new URL(response.url()).pathname === '/home/api/state'),
      refreshCatalogue(),
    ]);
    assert.equal(stateFailure.status(), 503);
    await page.locator('#home-core-state').getByText(/Unable to verify connection|Не удалось проверить подключение/).waitFor();
    assert.equal(await form.isHidden(), true);
    assert.equal(await draftDownload.isDisabled(), true);
    assert.equal(await draft.inputValue(), id);
    await sameSessionRestored(id);
    assert.deepEqual(stateReads.slice(stateReadsBeforeHealthyRefresh), ['A']);
    assert.equal(artifactReads.length, readsBeforeTabSwitch);
    console.log('PASS healthy refresh adds no state read; transient state failure keeps the draft suspended');

    const preview = page.locator('#home-core-artifact-preview');
    const image = page.locator('#home-core-artifact-image img');
    await draft.fill(imageId);
    assert.equal(imageReads.length, 0);
    await preview.click();
    await image.waitFor();
    assert.deepEqual(await image.evaluate(img => [img.naturalWidth, img.naturalHeight]), [2, 1]);
    assert.equal(await image.getAttribute('src'), 'data:image/png;base64,' + png.toString('base64'));
    assert.equal(await image.getAttribute('alt'), 'provider-output.png');
    const [imageDownload] = await Promise.all([page.waitForEvent('download'), draftDownload.click()]);
    assert.equal(imageDownload.suggestedFilename(), 'provider-output.png');
    assert.deepEqual(await fs.readFile(await imageDownload.path()), png);
    assert.deepEqual(imageReads, [{account:'A', csrf:'fixture-A', preview:true}, {account:'A', csrf:'fixture-A', preview:false}]);
    console.log('PASS same-session PNG preview decodes real pixels on mobile and download returns exact original bytes');

    for (const [mode, notice] of [
      ['pending', /No verified image|нет доступного проверенного изображения/],
      ['unsupported', /cannot be previewed as PNG|нельзя показать как PNG/],
      ['bad-hash', /Could not verify the saved image|Не удалось проверить сохранённое изображение/],
      ['bad-image', /Could not verify the saved image|Не удалось проверить сохранённое изображение/],
      ['lost', /Could not verify the saved image|Не удалось проверить сохранённое изображение/],
    ]) {
      imageMode = mode;
      await preview.click();
      await artifactState.getByText(notice).waitFor();
      assert.equal(await image.count(), 0);
    }
    imageMode = 'ready';
    await preview.click();
    await image.waitFor();
    assert.equal(await image.getAttribute('src'), 'data:image/png;base64,' + png.toString('base64'));
    await page.reload();
    await form.waitFor();
    assert.equal(await image.count(), 0);
    await draft.fill(imageId);
    await preview.click();
    await image.waitFor();
    console.log('PASS pending, corrupt and lost previews are honest; same UUID recovers after explicit retry and page reload');

    await context.addCookies([{name: 'fixture', value: 'B', url: origin}]);
    assert.equal(await page.locator('#user-chip').textContent(), 'A');
    await preview.click();
    await form.waitFor({state: 'hidden'});
    assert.deepEqual(imageReads.at(-1), {account:'B', csrf:'fixture-A', preview:true});
    assert.equal(await image.count(), 0);
    await context.addCookies([{name: 'fixture', value: 'A', url: origin}]);
    await page.reload();
    await form.waitFor();
    await draft.fill(imageId);
    imageMode = 'blocked';
    await preview.click();
    await pendingImage;
    await context.addCookies([{name: 'fixture', value: 'B', url: origin}]);
    releaseImage();
    await page.waitForFunction(() => document.getElementById('user-chip').textContent === 'B');
    assert.equal(await image.count(), 0);
    assert.equal(await draft.inputValue(), '');
    assert.deepEqual(unexpected, []);
    console.log('PASS a replaced Home session before or during a PNG read exposes no pixels');

    async function reopenDocumentAsOwner() {
      await context.addCookies([{name: 'fixture', value: 'A', url: origin}]);
      await page.reload();
      await form.waitFor();
      await draft.fill(documentId);
    }
    const downloadsBeforeSessionChange = downloadedFiles.length;
    for (const nextAccount of ['B', null]) {
      await reopenDocumentAsOwner();
      documentGate = new Promise(resolve => { releaseDocument = resolve; });
      await Promise.all([
        page.waitForResponse(response => new URL(response.url()).pathname === documentPath),
        draftDownload.click(),
      ]);
      assert.equal(await page.locator('#user-chip').textContent(), 'A');
      if (nextAccount) await context.addCookies([{name: 'fixture', value: nextAccount, url: origin}]);
      else await context.clearCookies({name:'fixture'});
      const shown = nextAccount
        ? page.waitForFunction(account => document.getElementById('user-chip').textContent === account, nextAccount)
        : form.waitFor({state:'hidden'});
      const outcome = Promise.race([
        shown.then(() => 'session updated'),
        page.waitForEvent('download').then(() => 'stale document downloaded'),
      ]);
      releaseDocument();
      documentGate = null;
      assert.equal(await outcome, 'session updated');
      assert.equal(await draft.inputValue(), '');
    }
    assert.equal(downloadedFiles.length, downloadsBeforeSessionChange);
    assert.deepEqual(documentReads, Array(2).fill({account:'A', csrf:'fixture-A', search:''}));
    console.log('PASS ordinary document readback discards a late body after session replacement or logout in another tab');

    await reopenDocumentAsOwner();
    const downloadsBeforeStateFailure = downloadedFiles.length;
    await page.route('**/home/api/state', route => route.fulfill({
      status: 503, contentType: 'application/json', body: JSON.stringify({error:'fixture state unavailable'}),
    }), {times:1});
    await draftDownload.click();
    await artifactState.getByText(/saved file is unavailable|Сохранённый файл сейчас недоступен/).waitFor();
    assert.equal(downloadedFiles.length, downloadsBeforeStateFailure);
    assert.equal(await draft.inputValue(), documentId);
    assert.equal(documentReads.length, 3);
    const [reopenedDocument] = await Promise.all([page.waitForEvent('download'), draftDownload.click()]);
    assert.equal(reopenedDocument.suggestedFilename(), 'saved-report.txt');
    assert.deepEqual(await fs.readFile(await reopenedDocument.path()), documentBytes);
    assert.equal(documentReads.length, 4);
    assert.deepEqual(unexpected, []);
    console.log('PASS after an unavailable session check, only an explicit retry of the same UUID saves exact document bytes');
  } finally {
    releaseA();
    releaseJobsA();
    releaseArtifactA();
    releaseImage();
    releaseDocument?.();
    if (browser) await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
