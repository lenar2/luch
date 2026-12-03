const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const { mkdtemp, readFile, rm } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { chromium } = require('playwright');

const api = 'https://luch.lenarsalimov.ru/home/telegram/oauth/agent/';
const panelOrigin = 'http://127.0.0.1:9494';
const jobs = { A: '00000000-0000-4000-8000-000000000001', B: '00000000-0000-4000-8000-000000000002' };
const pattern = Buffer.from(Array.from({length: 256}, (_, index) => (index * 97 + 53) % 256));
const bytes = { A: Buffer.alloc(2 * 1024 * 1024, pattern), B: Buffer.from([0, 66, 254]) };

async function run(zip) {
  const temp = await mkdtemp(join(tmpdir(), 'p029-companion-artifact-'));
  let browser;
  try {
    execFileSync('unzip', ['-q', zip, '-d', temp]);
    browser = await chromium.launch({executablePath: '/usr/bin/chromium', args: [
      '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND',
    ]});
    const context = await browser.newContext({acceptDownloads: true, serviceWorkers: 'block'});
    await context.addInitScript(() => {
      const state = {luch_agent_session: 'fixture-A'};
      window.browser = {storage: {local: {
        get: async keys => Object.fromEntries(keys.map(key => [key, state[key]])),
        set: async values => Object.assign(state, values),
        remove: async keys => { for (const key of [keys].flat()) delete state[key]; },
      }}, tabs: {create: async () => ({})}};
      const digest = crypto.subtle.digest.bind(crypto.subtle);
      window.artifactDigest = { held: false, waiting: false, release: null };
      crypto.subtle.digest = async (...args) => {
        if (window.artifactDigest.held) {
          window.artifactDigest.waiting = true;
          await new Promise(resolve => { window.artifactDigest.release = resolve; });
        }
        return digest(...args);
      };
    });
    const requests = [];
    const artifactStarted = Promise.withResolvers();
    const releaseArtifact = Promise.withResolvers();
    let holdA = false;
    let damage = null;
    await context.route('**/*', async route => {
      const request = route.request();
      if (request.url().startsWith(panelOrigin + '/')) {
        const file = new URL(request.url()).pathname.slice(1);
        const types = {'panel.html': 'text/html', 'panel-chat.js': 'application/javascript',
                       'panel-chat.css': 'text/css', 'assets/icon-48.png': 'image/png', 'assets/icon-128.png': 'image/png'};
        if (!Object.hasOwn(types, file)) return route.abort();
        return route.fulfill({contentType: types[file], body: await readFile(join(temp, file))});
      }
      if (!request.url().startsWith(api)) return route.abort();
      const headers = {'Access-Control-Allow-Origin': panelOrigin, 'Access-Control-Allow-Methods': 'POST, OPTIONS',
                       'Access-Control-Allow-Headers': 'content-type, authorization'};
      if (request.method() === 'OPTIONS') return route.fulfill({status: 204, headers});
      const op = request.url().slice(api.length);
      const account = request.headers().authorization?.split('-').at(-1);
      const body = request.postDataJSON();
      requests.push({op, account, body});
      const result = {ok: true};
      let status = 200;
      if (op === 'status') Object.assign(result, {remaining: 1000000, artifact_readback: true});
      else if (op === 'history') result.tasks = [{question: 'Question ' + account, answer: 'Saved answer ' + account}];
      else if (op === 'logout') result.signed_in = false;
      else if (op === 'auth/start') Object.assign(result, {claim: 'fixture-claim', authorization_url: 'https://fixture.invalid/authorize'});
      else if (op === 'auth/finish') result.session = 'fixture-B';
      else if (op === 'artifact') {
        if (account === 'A' && holdA) {
          artifactStarted.resolve();
          await releaseArtifact.promise;
        }
        if (body.jobId === jobs[account]) {
          const content = Buffer.from(bytes[account]);
          if (damage === 'bytes') content[0] ^= 1;
          result.artifact = {jobId: body.jobId, name: `${account}.bin`, size: bytes[account].length,
                             base64: content.toString('base64')};
          if (damage !== 'missing') result.artifact.sha256 = createHash('sha256').update(bytes[account]).digest('hex');
          damage = null;
          if (account === 'A') result.artifact.preferredName = 'Отчёт 2026.csv';
        } else {
          status = 404;
          Object.assign(result, {ok: false, error: 'artifact_unavailable'});
        }
      } else throw Error('Unexpected request: ' + op);
      await route.fulfill({status, headers, json: result});
    });

    const page = await context.newPage();
    const downloads = [];
    page.on('download', download => downloads.push(download));
    await page.goto(panelOrigin + '/panel.html');
    await page.getByText('Saved answer A').waitFor({timeout: 5000});
    assert.deepEqual(requests.map(request => request.op), ['status', 'history']);
    await page.locator('#artifact-summary').click();
    const read = async id => {
      await page.locator('#artifact-id').fill(id);
      await page.locator('#artifact-download').click();
    };
    const ownA = page.waitForEvent('download');
    await read(jobs.A);
    const downloadedA = await ownA;
    assert.equal(downloadedA.suggestedFilename(), 'Отчёт 2026.csv');
    assert.deepEqual(await readFile(await downloadedA.path()), bytes.A);

    for (const shape of ['bytes', 'missing']) {
      await page.locator('#notice').evaluate(node => { node.textContent = ''; });
      damage = shape;
      const outcome = Promise.race([
        page.waitForEvent('download').then(() => 'downloaded'),
        page.getByText('This saved file is unavailable.').waitFor().then(() => 'rejected'),
      ]);
      await read(jobs.A);
      assert.equal(await outcome, 'rejected', `Malformed artifact ${shape} must not download`);
    }

    await page.evaluate(() => { window.artifactDigest.held = true; });
    await read(jobs.A);
    await page.waitForFunction(() => window.artifactDigest.waiting);
    const peer = await context.newPage();
    await peer.goto(panelOrigin + '/panel.html');
    await peer.getByText('Saved answer A').waitFor();
    await peer.locator('#sign-out').click();
    await peer.locator('#sign-in').waitFor();
    await page.waitForFunction(() => document.getElementById('artifact-id').value === '');
    await page.evaluate(() => {
      window.artifactDigest.held = false;
      window.artifactDigest.release();
    });
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(downloads.length, 1);

    holdA = true;
    await read(jobs.A);
    await artifactStarted.promise;
    await page.locator('#sign-out').click();
    await page.locator('#sign-in').click();
    await page.getByText('Saved answer B').waitFor({timeout: 5000});
    const oldRequest = page.waitForResponse(response => response.url() === api + 'artifact');
    releaseArtifact.resolve();
    await (await oldRequest).finished();
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(downloads.length, 1);
    assert.equal(await page.locator('#artifact-id').inputValue(), '');
    await page.locator('#artifact-summary').evaluate(summary => { summary.parentElement.open = true; });

    await read(jobs.A);
    await page.getByText('This saved file is unavailable.').waitFor({timeout: 5000});
    assert.equal(downloads.length, 1);
    const ownB = page.waitForEvent('download');
    await read(jobs.B);
    const downloadedB = await ownB;
    assert.equal(downloadedB.suggestedFilename(), 'B.bin');
    assert.deepEqual(await readFile(await downloadedB.path()), bytes.B);
    assert.equal(downloads.length, 2);

    assert.equal(requests.some(request => request.op === 'chat'), false);
    console.log('PASS packaged Companion verifies exact 2 MiB and Unicode filename, rejects changed bytes and missing digest, and suppresses stale or foreign downloads');
  } finally {
    await browser?.close();
    await rm(temp, {recursive: true, force: true});
  }
}

run(process.argv[2]).catch(error => { console.error(error); process.exitCode = 1; });
