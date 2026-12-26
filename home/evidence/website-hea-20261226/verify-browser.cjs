const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require('playwright');

const root = 'https://luchone.com';
const workspace = process.argv[2] || __dirname;
const uuid = '00000000-0000-4000-8000-000000000033';
const task = '#task=' + uuid;
const chat = '#chat=00000000000040008000000000000033';
const files = '#files=' + uuid;
const panel = '#panel-task=' + 'A'.repeat(43);
const returnKey = 'luch.home.return';
const signedShell = '<main><h1>Signed-in fixture</h1></main><script src="/home/login-return.js"></script>';
const fixtureSdk = 'window.supabase={createClient:()=>({auth:{signInWithOAuth:async()=>{' +
  'window.fixtureOAuthStarted=true;return {error:new Error("Fixture stops before external navigation")}}}})};';
const mobile = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true };
const desktop = { viewport: { width: 1440, height: 900 } };

function isHome(url) {
  return url.origin === root && url.pathname === '/home/';
}

async function source(directory, name) {
  return fs.readFile(path.join(workspace, directory, name), 'utf8');
}

async function fixtures(version) {
  const [guest, identity, liveLogin, login, consent, returning, catalog, en, ru] = await Promise.all([
    source('preimage', 'home-guest.html'),
    source('preimage', 'identity-consent.html'),
    source('preimage', 'home-login.js'),
    source(version, 'home-login.js'),
    source(version, 'identity-consent.js'),
    source(version, 'login-return.js'),
    source(version, 'luch-catalog.js'),
    source('preimage', 'catalog-en.html'),
    source('preimage', 'catalog-ru.html'),
  ]);
  const inline = /(<script>)([\s\S]*?)(<\/script>)/;
  assert.equal(guest.match(inline)?.[2].trim(), liveLogin.trim());
  return {
    guest: guest.replace(inline, (_, begin, old, end) => begin + '\n' + login + end),
    identity, consent, returning, catalog, en, ru,
  };
}

async function fixturePage(browser, bundle, options = {}) {
  const context = await browser.newContext({
    ...(options.desktop ? desktop : mobile),
    locale: options.language === 'en' ? 'en-GB' : 'ru-RU',
  });
  const activity = { login: 0, submissions: 0 };
  let signed = Boolean(options.signed);
  await context.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== root) return route.abort();
    const send = (body, contentType = 'text/html') => route.fulfill({ contentType, body });
    const json = body => send(JSON.stringify(body), 'application/json');
    const script = body => send(body, 'text/javascript');
    if (url.pathname === '/home/' && request.method() === 'GET') return send(signed ? signedShell : bundle.guest);
    if (url.pathname === '/identity/consent') return send(bundle.identity);
    if (url.pathname === '/identity/consent.js') return script(bundle.consent);
    if (url.pathname === '/home/login-return.js') return script(bundle.returning);
    if (url.pathname === '/browser-bridge-v1/oauth/supabase.js') return script(fixtureSdk);
    if (url.pathname === '/home/api/state') return json({ authenticated: signed });
    if (url.pathname === '/home/api/login/google' && request.method() === 'POST') {
      activity.login++;
      assert.equal(request.postDataJSON().accepted_terms, true);
      return json({ authorization_url: root + '/identity/consent?authorization_id=fixture-authorization' });
    }
    if (url.pathname === '/integrations/') return send(bundle.en);
    if (url.pathname === '/ru/integrations/') return send(bundle.ru);
    if (url.pathname === '/assets/luch-catalog.js') return script(bundle.catalog);
    if (request.method() !== 'GET' && request.method() !== 'HEAD') activity.submissions++;
    return route.fulfill({ status: 404, body: '' });
  });
  const page = await context.newPage();
  page.setDefaultTimeout(7500);
  return { context, page, activity, authorize: () => { signed = true; } };
}

async function coldReturn(browser, bundle, fragment, language, expected, isDesktop = false) {
  const fixture = await fixturePage(browser, bundle, { language, desktop: isDesktop });
  const { page, context, activity } = fixture;
  try {
    await page.goto(root + '/home/?lang=' + language + fragment);
    await page.waitForURL(u => u.pathname === '/identity/consent');
    assert.equal(new URL(page.url()).hash, expected);
    assert.equal(new URL(page.url()).searchParams.get('lang'), language);
    await page.locator('#google-button').click();
    await page.waitForFunction(() => window.fixtureOAuthStarted === true);
    assert.equal(await page.evaluate(key => sessionStorage.getItem(key), returnKey), expected || null);
    assert.equal(activity.login, 1);
    fixture.authorize();
    const callback = root + '/home/?login=ok&lang=' + language;
    await page.goto(callback);
    assert.equal(new URL(page.url()).hash, expected);
    assert.equal(await page.evaluate(key => sessionStorage.getItem(key), returnKey), null);
    await page.goto(callback);
    assert.equal(new URL(page.url()).hash, '');
    assert.equal(activity.submissions, 0);
    return { language, input: fragment, restored: expected, loginPreparations: activity.login, taskSubmissions: 0 };
  } finally {
    await context.close();
  }
}

async function existingSession(browser, bundle) {
  const { page, context, activity } = await fixturePage(browser, bundle, { signed: true });
  try {
    await page.goto(root + '/identity/consent?entry=home&lang=ru' + chat);
    await page.waitForURL(isHome);
    assert.equal(new URL(page.url()).hash, chat);
    assert.equal(activity.login, 0);
    assert.equal(activity.submissions, 0);
  } finally {
    await context.close();
  }
}

async function selectedService(browser, bundle) {
  const { page, context, activity } = await fixturePage(browser, bundle);
  try {
    await page.goto(root + '/home/?connections=services&service=instagram&lang=ru' + task);
    await page.waitForURL(u => u.pathname === '/identity/consent');
    assert.equal(new URL(page.url()).hash, '#permissions');
    assert.equal(await page.evaluate(() => sessionStorage.getItem('luch.home.open-service-id.v1')), 'instagram');
    assert.equal(activity.login, 0);
  } finally {
    await context.close();
  }
}

async function catalogSearch(browser, bundle, language, fixed, isDesktop = false) {
  const { page, context, activity } = await fixturePage(browser, bundle, { language, desktop: isDesktop });
  try {
    await page.goto(root + (language === 'ru' ? '/ru' : '') + '/integrations/');
    const search = page.locator('input[name="q"]');
    const results = [];
    for (const [name, expected] of [['amoCRM', fixed], ['amo crm', true], ['Kommo', true], ['GetCourse', false]]) {
      await search.fill(name);
      const card = page.locator('#kommo');
      await card.waitFor({ state: expected ? 'visible' : 'hidden' });
      assert.equal(await card.isVisible(), expected);
      assert.equal(new URL(page.url()).searchParams.get('q'), name);
      results.push({ name, kommoVisible: expected });
    }
    assert.equal(await page.locator('#getcourse').isVisible(), true);
    assert.equal(activity.submissions, 0);
    return results;
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', args: ['--no-sandbox'] });
  const report = {};
  try {
    for (const version of ['preimage', 'candidate']) {
      const fixed = version === 'candidate';
      const bundle = await fixtures(version);
      const auth = [];
      for (const [fragment, language, expected] of [
        [task, 'ru', fixed ? task : ''],
        [chat, 'en', fixed ? chat : ''],
        [files, 'ru', files],
        [panel, 'en', panel],
        ['#task=invalid-id', 'ru', ''],
      ]) auth.push(await coldReturn(browser, bundle, fragment, language, expected));
      const catalog = {};
      for (const language of ['ru', 'en']) catalog[language] = await catalogSearch(browser, bundle, language, fixed);
      report[version] = { auth, catalog };
      if (fixed) {
        report[version].desktop = {
          auth: [
            await coldReturn(browser, bundle, task, 'en', task, true),
            await coldReturn(browser, bundle, chat, 'ru', chat, true),
          ],
          catalog: {
            en: await catalogSearch(browser, bundle, 'en', true, true),
            ru: await catalogSearch(browser, bundle, 'ru', true, true),
          },
        };
        await existingSession(browser, bundle);
        await selectedService(browser, bundle);
        report[version].existingSession = { sameChat: true, loginPreparations: 0 };
        report[version].selectedService = { instagram: true, loginPreparations: 0 };
      }
    }
  } finally {
    await browser.close();
  }
  await fs.writeFile(path.join(workspace, 'browser-qa.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report));
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
