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

function send(res, status, data) {
  res.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'});
  res.end(JSON.stringify(data));
}

async function scenario(browser, acknowledgement) {
  const writes = [];
  const unexpectedWrites = [];
  const readsAfterAdmission = [];
  const jobs = [];
  let writesAtFirstStatus;
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    if (req.method !== 'GET' && url.pathname !== '/home/api/core/devices') {
      unexpectedWrites.push(url.pathname);
      return send(res, 405, {});
    }
    if (url.pathname === '/home/api/state') {
      return send(res, 200, {authenticated: true, username: 'fixture', csrf: 'fixture-csrf'});
    }
    if (url.pathname === '/home/api/agent') {
      return send(res, 200, {configured: false, authorized: false, jobs: []});
    }
    if (url.pathname === '/home/api/core' && req.method === 'GET') {
      if (jobs.length) {
        writesAtFirstStatus ??= writes.length;
        readsAfterAdmission.push(req.method);
        const outageRead = acknowledgement === 'complete' ? 2 : 1;
        if (readsAfterAdmission.length === outageRead) return send(res, 503, {error: 'interrupted'});
        if (readsAfterAdmission.length > outageRead) {
          jobs[0].state = 'done';
          jobs[0].result = {count: 1, devices: [{name: 'Saved fixture output', online: true}]};
        }
      }
      return send(res, 200, {configured: true, linked: true, session_ready: true, jobs});
    }
    if (url.pathname === '/home/api/core/devices' && req.method === 'POST') {
      let raw = '';
      for await (const chunk of req) raw += chunk;
      const {id, consent} = JSON.parse(raw);
      writes.push({id, consent, csrf: req.headers['x-luch-csrf']});
      if (!jobs.some(job => job.id === id)) jobs.push({id, state: 'pending', created: 1700000000});
      if (acknowledgement === 'lost') return res.destroy();
      if (acknowledgement === 'truncated') {
        res.writeHead(202, {'Content-Type': 'application/json', 'Content-Length': '2', Connection: 'close'});
        return res.end('{');
      }
      return send(res, 202, {id, state: 'pending'});
    }
    const asset = assets[url.pathname];
    if (!asset) return send(res, 404, {});
    res.writeHead(200, {'Content-Type': asset[1]});
    res.end(await fs.readFile(path.join(frontend, asset[0])));
  });
  const context = await browser.newContext();
  try {
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const page = await context.newPage();
    await page.goto(`http://127.0.0.1:${server.address().port}/home/#assistants`);
    await page.locator('#home-core-read').click();
    const history = page.locator('#home-core-history');
    if (acknowledgement === 'complete') await history.getByText('Running', {exact: false}).waitFor();
    await page.getByText('Connection interrupted.', {exact: false}).waitFor({timeout: 5000});
    await history.getByText('Saved fixture output', {exact: false}).waitFor({timeout: 8500});
    assert.equal(await page.locator('#home-core-read').isEnabled(), true);
    assert.equal(await page.locator('#agent-send').isDisabled(), true);
    // Chromium can retry dropped HTTP requests before returning a fetch error.
    assert.equal(jobs.length, 1);
    for (const write of writes) {
      assert.deepEqual(write, {id: jobs[0].id, consent: true, csrf: 'fixture-csrf'});
    }
    assert.equal(writes.length, writesAtFirstStatus);
    if (acknowledgement !== 'lost') assert.equal(writes.length, 1);
    assert.deepEqual(unexpectedWrites, []);
    assert.deepEqual(readsAfterAdmission, acknowledgement === 'complete' ? ['GET', 'GET', 'GET'] : ['GET', 'GET']);
    return writes.length;
  } finally {
    await context.close();
    await new Promise(resolve => server.close(resolve));
  }
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH});
  try {
    await scenario(browser, 'complete');
    console.log('PASS pending task survives a transient status error');
    const wireAttempts = await scenario(browser, 'lost');
    console.log(`PASS saved result survives a lost acknowledgement and status error (${wireAttempts} wire attempts, one request ID, one admitted job)`);
    await scenario(browser, 'truncated');
    console.log('PASS saved result survives a truncated acknowledgement and status error');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
