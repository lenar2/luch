'use strict';

const assert = require('node:assert/strict');
const {createHash, randomUUID} = require('node:crypto');
const fs = require('node:fs/promises');
const {createServer} = require('node:http');
const {once} = require('node:events');
const {tmpdir} = require('node:os');
const {dirname, join} = require('node:path');
const {setTimeout: delay} = require('node:timers/promises');
const {pathToFileURL} = require('node:url');
const {parseArgs} = require('node:util');
const {chromium} = require('playwright');

const engineSha = 'e68fd38e1d1af8bd7109a22bfce6be333b476ee64dd8bd17658c47409f0f97fa';
const desktop = {width: 1280, height: 800};
const mobile = {width: 390, height: 844};

async function until(label, condition, timeout = 12000) {
    const deadline = Date.now() + timeout;
    do {
        const found = await condition();
        if (found) return found;
        await delay(35);
    } while (Date.now() < deadline);
    throw new Error('timeout: ' + label);
}

async function listen(server, port = 0) {
    const ready = once(server, 'listening');
    server.listen(port, '127.0.0.1');
    await ready;
    return 'http://127.0.0.1:' + server.address().port;
}

async function closeServer(server) {
    server.closeAllConnections();
    await new Promise(resolve => server.close(resolve));
}

// Both layers use a real HTTP origin. Only the server-side browser can reach it
// in the Home run: the Playwright Home clients are restricted to the Home origin.
async function witnessSite(port) {
    const key = 'luch_qa_' + randomUUID().replaceAll('-', '');
    const reports = new Map();
    const tags = new Set(['guest-a', 'guest-b', 'signed']);
    const server = createServer((req, res) => {
        const url = new URL(req.url, 'http://127.0.0.1');
        const test = url.searchParams.get('case');
        if (req.method !== 'GET' || !/^[a-z0-9-]{1,60}$/.test(test || '')) {
            res.writeHead(404).end();
            return;
        }
        if (url.pathname === '/report' && reports.has(test)) {
            const value = url.searchParams.get('before');
            reports.get(test).storage = tags.has(value) ? value : null;
            res.writeHead(204).end();
            return;
        }
        if (url.pathname !== '/page') {
            res.writeHead(404).end();
            return;
        }
        const cookie = (req.headers.cookie || '').split('; ').find(x => x.startsWith(key + '='));
        const prior = cookie?.slice(key.length + 1);
        reports.set(test, {cookie: tags.has(prior) ? prior : null});
        const value = url.searchParams.get('seed');
        const seed = tags.has(value) ? value : null;
        const headers = {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store'};
        if (seed) headers['Set-Cookie'] = key + '=' + seed + '; Path=/; SameSite=Lax';
        res.writeHead(200, headers).end(
            '<!doctype html><meta charset="utf-8"><title>' + test + '</title><h1>' + test + '</h1><script>' +
            'const k=' + JSON.stringify(key) + ', t=' + JSON.stringify(test) + ', s=' + JSON.stringify(seed) + ';' +
            'const old=localStorage.getItem(k); if(s) localStorage.setItem(k,s);' +
            'fetch("/report?case="+t+"&before="+encodeURIComponent(old||""),{cache:"no-store"});</script>'
        );
    });
    const origin = await listen(server, port);
    return {
        origin,
        url(test, seed) {
            const url = new URL('/page', origin);
            url.searchParams.set('case', test);
            if (seed) url.searchParams.set('seed', seed);
            return url.href;
        },
        async seen(test, expected) {
            const found = await until('HTTP and DOM witness ' + test, () => {
                const row = reports.get(test);
                return row && Object.hasOwn(row, 'storage') && row;
            });
            assert.deepEqual(found, {cookie: expected, storage: expected}, test);
        },
        close: () => closeServer(server),
    };
}

function wire() {
    const view = {state: null, frame: null, messages: new Map(), closed: false};
    view.receive = (payload, binary) => {
        if (!binary) {
            let msg;
            try { msg = JSON.parse(String(payload)); } catch { return; }
            if (!msg || typeof msg !== 'object') return;
            if (msg.id) {
                view.messages.set(msg.id, msg);
                if (view.messages.size > 64) view.messages.delete(view.messages.keys().next().value);
            }
            if (msg.tab && msg.document && Array.isArray(msg.tabs)) view.state = msg;
            return;
        }
        const buf = Buffer.from(payload);
        if (buf.length < 12) return;
        const bytes = buf.readUInt32BE();
        const offset = bytes + 4;
        if (bytes < 2 || bytes > 4096 || offset + 4 > buf.length) return;
        if (buf[offset] !== 0xff || buf[offset + 1] !== 0xd8 || buf.at(-2) !== 0xff || buf.at(-1) !== 0xd9) return;
        try { view.frame = JSON.parse(buf.subarray(4, offset).toString('utf8')); } catch {}
    };
    view.ready = () => !view.closed && view.state?.mode === 'HUMAN' && view.frame &&
        view.frame.tab === view.state.tab && view.frame.document === view.state.document &&
        view.frame.width > 0 && view.frame.height > 0;
    return view;
}

async function visit(site, view, navigate, test, seed, prior = null) {
    const url = site.url(test, seed);
    await navigate(url);
    await until('rendered navigation ' + test, () => view.ready() && view.state.url === url);
    await site.seen(test, prior);
}

async function loadPublishedChannel(manifest, directory) {
    const release = JSON.parse(await fs.readFile(manifest, 'utf8'));
    const item = release.source.find(entry => entry.path === 'runtime/live_tab_channel.mjs');
    assert.equal(item?.sha256, engineSha, 'expected published P024 release');
    assert.equal(createHash('sha256').update(item.source).digest('hex'), engineSha);
    const modules = join(directory, 'node_modules');
    await fs.mkdir(modules);
    await fs.symlink(dirname(require.resolve('playwright-core/package.json')), join(modules, 'playwright-core'), 'dir');
    const path = join(directory, 'live_tab_channel.mjs');
    await fs.writeFile(path, item.source);
    return import(pathToFileURL(path).href);
}

async function engineProof(browser, manifest, check) {
    const {ws: WS} = require('playwright-core/lib/utilsBundle');
    const tmp = await fs.mkdtemp(join(tmpdir(), 'luch-guest-engine-'));
    const site = await witnessSite(0);
    const channelServer = createServer((_, res) => res.writeHead(404).end());
    const profiles = new Map();
    const sockets = [];
    try {
        const {installLiveTabChannel} = await loadPublishedChannel(manifest, tmp);
        const stream = installLiveTabChannel(channelServer, {
            account: req => [req.headers['x-fixture-profile'], 'human'],
            current: name => profiles.get(name)?.control,
            serial: (_, callback) => callback(),
            browser: async name => profiles.get(name),
            allow: url => {
                assert.equal(new URL(url).origin, site.origin);
                return url;
            },
        });
        const origin = await listen(channelServer);

        async function newProfile(name, viewport) {
            const context = await browser.newContext({viewport});
            profiles.set(name, {context, page: await context.newPage(), control: {mode: 'HUMAN', epoch: 1}});
        }

        function attach(name) {
            const view = wire();
            const socket = new WS(origin.replace('http:', 'ws:') + '/human/live', {headers: {'X-Fixture-Profile': name}});
            sockets.push(socket);
            socket.on('open', () => { view.opened = true; });
            socket.on('message', (payload, binary) => view.receive(payload, binary));
            socket.on('close', code => { view.closed = true; view.closeCode = code; });
            socket.on('error', () => {});
            view.command = async (op, args = {}, expected) => {
                const id = randomUUID();
                const {epoch, tab, document} = view.state;
                socket.send(JSON.stringify({id, op, epoch, tab, document, ...args}));
                const reply = await until('P024 ' + op, () => view.messages.get(id));
                assert.equal(reply.type, expected ? 'error' : 'ack', op);
                if (expected) assert.equal(reply.error, expected);
            };
            view.navigate = url => view.command('navigate', {url});
            return view;
        }

        await newProfile('signed', desktop);
        await newProfile('guest-a', mobile);
        await newProfile('guest-b', desktop);
        const [signed, a, b] = ['signed', 'guest-a', 'guest-b'].map(attach);
        await until('three P024 streams with Chromium JPEG', () => [signed, a, b].every(v => v.ready()));
        assert.deepEqual([a.frame.width, a.frame.height], [390, 844]);
        assert.deepEqual([b.frame.width, b.frame.height], [1280, 800]);
        check('P024 Chromium streamed desktop and mobile frames');

        await visit(site, signed, signed.navigate, 'engine-signed', 'signed');
        await visit(site, a, a.navigate, 'engine-a', 'guest-a');
        const first = a.state.tab;
        await a.command('tab.new', {url: site.url('engine-a-new')});
        await until('second guest tab', () => a.ready() && a.state.tabs.length === 2);
        const second = a.state.tab;
        assert.notEqual(first, second);
        await site.seen('engine-a-new', 'guest-a');
        await a.command('tab.select', {target: first});
        await until('select original guest tab', () => a.ready() && a.state.tab === first);
        await a.command('tab.close', {target: second});
        assert.equal(a.state.tabs.length, 1);
        check('ordinary HTTP, cookie and localStorage within one guest and its tabs');

        await visit(site, b, b.navigate, 'engine-b', 'guest-b');
        await b.command('tab.select', {target: first}, 'tab_not_found');
        await visit(site, signed, signed.navigate, 'engine-signed-again', null, 'signed');
        await visit(site, a, a.navigate, 'engine-a-again', null, 'guest-a');
        await visit(site, b, b.navigate, 'engine-b-again', null, 'guest-b');
        check('two ephemeral profiles are isolated from one another and the signed fixture profile');

        const old = profiles.get('guest-a');
        const closed = once(old.context, 'close');
        // The published channel closes transport. This test owns the lease and
        // BrowserContext disposal; production guest lease admission is separate.
        await delay(80);
        await stream.disconnect('guest-a');
        profiles.delete('guest-a');
        await old.context.close();
        await closed;
        await until('expired wire closed', () => a.closed);
        assert.equal(a.closeCode, 4003);
        const expired = attach('guest-a');
        await until('expired fixture admission denied', () => expired.closed);
        assert.ok(!expired.opened);
        await newProfile('fresh-guest', mobile);
        const fresh = attach('fresh-guest');
        await until('fresh guest frame', () => fresh.ready());
        await visit(site, fresh, fresh.navigate, 'engine-fresh', null);
        assert.equal(fresh.state.tabs.length, 1);
        assert.notEqual(fresh.state.tab, first);
        await visit(site, b, b.navigate, 'engine-b-unaffected', null, 'guest-b');
        check('fixture lease expiry closed the real context and stream, with clean renewal');
    } finally {
        for (const socket of sockets) socket.terminate();
        await Promise.all([...profiles.values()].map(({context}) => context.close()));
        await closeServer(channelServer);
        await site.close();
        await fs.rm(tmp, {recursive: true, force: true});
    }
}

function homeUrl(input) {
    const url = new URL(input);
    if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1' || url.username || url.password ||
            url.search || url.hash || !url.pathname.endsWith('/')) {
        throw new Error('use an isolated http://127.0.0.1 Home URL ending with /');
    }
    return url;
}

async function homeClient(browser, base, isMobile, storageState) {
    const context = await browser.newContext({
        viewport: isMobile ? mobile : desktop, isMobile, hasTouch: isMobile, storageState,
        serviceWorkers: 'block',
    });
    // Restrict outgoing client requests without fulfilling any response.
    await context.route('**/*', route => {
        return new URL(route.request().url()).origin === base.origin ? route.continue() : route.abort();
    });
    await context.routeWebSocket('**/*', route => {
        const url = new URL(route.url());
        if (url.hostname === base.hostname && url.port === base.port) route.connectToServer();
        else route.close();
    });
    const page = await context.newPage();
    const streams = [];
    page.on('websocket', socket => {
        const view = wire();
        view.url = socket.url();
        streams.push(view);
        socket.on('framereceived', ({payload}) => view.receive(payload, Buffer.isBuffer(payload)));
        socket.on('close', () => { view.closed = true; });
    });
    const landing = new URL(base);
    landing.searchParams.set('lang', 'en');
    if (storageState) landing.hash = 'browser';
    await page.goto(landing.href, {waitUntil: 'domcontentloaded'});
    const state = await context.request.get(new URL('api/state', base).href, {maxRedirects: 0});
    assert.equal(state.status(), 200, 'Home state');
    assert.equal((await state.json()).authenticated, !!storageState, 'expected fixture Home authentication');
    return {context, page, streams, isMobile, stateUrl: new URL('api/state', base).href};
}

function guestButton(client) {
    return client.page.getByRole('button', {name: /^(Open browser|Открыть браузер)$/i}).first();
}

async function openHomeBrowser(client, guest) {
    const old = client.streams.length;
    const control = guest ? guestButton(client) : client.page.locator('#db-open');
    if (client.isMobile) await control.tap({timeout: 3000});
    else await control.click({timeout: 3000});
    const view = await until('new direct-browser state and real JPEG', () => client.streams.slice(old).find(v => v.ready()));
    assert.equal(client.streams.slice(old).filter(v => v.ready()).length, 1, 'one browser stream per opening');
    await client.page.locator('#db-live').waitFor({state: 'visible', timeout: 5000});
    if (guest) {
        const status = await client.context.request.get(client.stateUrl, {maxRedirects: 0});
        assert.equal(status.status(), 200);
        assert.equal((await status.json()).authenticated, false, 'guest stayed unauthenticated');
    }
    if (client.isMobile) {
        await until('mobile remote frame fits the viewport', () => view.ready() && view.frame.width <= mobile.width);
    }
    return view;
}

async function expiredAdmissionDenied(client, url) {
    const home = new URL(client.stateUrl);
    const socket = new URL(url);
    assert.equal(socket.protocol, 'ws:');
    assert.equal(socket.host, home.host);
    const result = await client.page.evaluate(address => new Promise(resolve => {
        const ws = new WebSocket(address);
        const timer = setTimeout(() => finish('timeout'), 5000);
        const finish = outcome => {
            clearTimeout(timer);
            if (ws.readyState < WebSocket.CLOSING) ws.close();
            resolve(outcome);
        };
        ws.addEventListener('open', () => finish('opened'), {once: true});
        ws.addEventListener('error', () => finish('denied'), {once: true});
        ws.addEventListener('close', () => finish('denied'), {once: true});
    }), url);
    assert.equal(result, 'denied', 'expired guest cannot attach its old stream');
}

function navigateIn(client) {
    return async url => {
        const address = client.page.locator('#db-address');
        await address.fill(url);
        await address.press('Enter');
    };
}

async function homeAcceptance(browser, base, options, check) {
    const a = await homeClient(browser, base, true);
    const b = await homeClient(browser, base, false);
    let site;
    try {
        const missing = await Promise.all([['mobile', a], ['desktop', b]].map(async ([label, client]) => {
            try {
                await guestButton(client).waitFor({state: 'visible', timeout: 2500});
                return null;
            } catch { return label; }
        }));
        const blocked = missing.filter(Boolean);
        if (blocked.length) throw new Error('guest_open_browser_missing: anonymous Home on ' + blocked.join(', '));
        check('anonymous Home provides visible browser entry on mobile and desktop');
        if (!options['signed-state']) throw new Error('staging signed profile storage state required for isolation witness');
        site = await witnessSite(Number(options['site-port'] || 19430));
        const signed = await homeClient(browser, base, false, options['signed-state']);
        const signedView = await openHomeBrowser(signed, false);
        await visit(site, signedView, navigateIn(signed), 'home-signed', 'signed');
        const aView = await openHomeBrowser(a, true);
        const bView = await openHomeBrowser(b, true);
        check('one guest tap or click produced a real interactive frame, without Home login');

        await visit(site, aView, navigateIn(a), 'home-a', 'guest-a');
        const originalTab = aView.state.tab;
        await a.page.locator('#db-new-tab').click();
        await until('guest second tab', () => aView.ready() && aView.state.tabs.length === 2 &&
            aView.state.tab !== originalTab);
        await visit(site, aView, navigateIn(a), 'home-a-second', null, 'guest-a');
        const tabs = a.page.locator('#db-tabs .db-tab');
        await tabs.first().locator('button').first().click();
        await until('guest tab selected', () => aView.ready() && aView.state.tab === originalTab);
        await tabs.nth(1).locator('button').last().click();
        await until('guest tab closed', () => aView.ready() && aView.state.tabs.length === 1);
        check('address navigation and tab open, switch and close reached the remote Chromium');

        await visit(site, bView, navigateIn(b), 'home-b', 'guest-b');
        assert.ok(!bView.state.tabs.some(tab => tab.id === originalTab));
        await visit(site, signedView, navigateIn(signed), 'home-signed-again', null, 'signed');
        await visit(site, aView, navigateIn(a), 'home-a-again', null, 'guest-a');
        await visit(site, bView, navigateIn(b), 'home-b-again', null, 'guest-b');
        check('two simultaneous guests and the signed profile have separate site state and tabs');

        const leaseWait = Number(options['lease-wait-ms'] || 45000);
        await until('guest lease retires the stream in the isolated service',
            async () => aView.closed && !(await a.page.locator('#db-live').isVisible()), leaseWait);
        await expiredAdmissionDenied(a, aView.url);
        const fresh = await openHomeBrowser(a, true);
        assert.ok(!fresh.state.tabs.some(tab => tab.id === originalTab));
        await visit(site, fresh, navigateIn(a), 'home-after-expiry', null);
        check('expired guest stream closed and the same client restarted without its old tabs or site state');
    } finally {
        await Promise.all(browser.contexts().map(context => context.close()));
        if (site) await site.close();
    }
}

async function main() {
    const {values} = parseArgs({options: {
        'engine-manifest': {type: 'string'},
        home: {type: 'string'},
        'signed-state': {type: 'string'},
        'site-port': {type: 'string'},
        'lease-wait-ms': {type: 'string'},
        chromium: {type: 'string', default: '/usr/bin/chromium'},
    }});
    assert.ok(!!values.home !== !!values['engine-manifest'], 'select --home or --engine-manifest');
    const base = values.home && homeUrl(values.home);
    const scope = base ? 'isolated Home guest E2E' : 'published P024 channel with fixture-managed contexts';
    const checks = [];
    const browser = await chromium.launch({executablePath: values.chromium, headless: true});
    try {
        const check = name => checks.push(name);
        if (base) await homeAcceptance(browser, base, values, check);
        else await engineProof(browser, values['engine-manifest'], check);
        console.log(JSON.stringify({ok: true, scope, chromium: browser.version(), checks}));
    } catch (error) {
        console.error(JSON.stringify({ok: false, scope, chromium: browser.version(), checks, error: error.message}));
        process.exitCode = 1;
    } finally {
        await browser.close();
    }
}

main().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
