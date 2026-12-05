/* Real DOM and toolbar, with a fixture stream for the existing Chromium transport. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(require.resolve('playwright-core'));

(async () => {
  const frontend = path.join(__dirname, '../frontend');
  const home = fs.readFileSync(path.join(frontend, 'index.html'), 'utf8')
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/g, '') +
    '<script src="/home/direct-browser.js"></script>';
  const script = fs.readFileSync(process.env.LUCH_TEST_BROWSER_JS || path.join(frontend, 'direct-browser.js'), 'utf8');
  const executablePath = process.env.CHROMIUM_BIN ||
    (!fs.existsSync(chromium.executablePath()) && fs.existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined);
  const browser = await chromium.launch({executablePath});
  try {
    const test = async (frameFirst, locale) => {
      const page = await browser.newPage();
      const messages = [];
      const report = m => messages.push(JSON.parse(m));
      await page.exposeFunction('sentBrowserCommand', report);
      await page.addInitScript(() => {
        window.WebSocket = class {
          constructor() { window.fixtureSocket = this; this.readyState = 1; }
          send(m) {
            const cmd=JSON.parse(m);
            window.sentBrowserCommand(m);
            if(cmd.op==='navigate')this.url=cmd.url;
            setTimeout(()=>this.onmessage({data:JSON.stringify({type:'ok',id:cmd.id,epoch:cmd.epoch,
              tab:cmd.tab,document:cmd.document,mode:'HUMAN',url:this.url||'about:blank'})}),0);
          }
          close() { this.readyState = 3; }
        };
      });
      await page.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.pathname === '/home/') return route.fulfill({contentType: 'text/html', body: home});
        if (url.pathname.endsWith('/direct-browser.js')) return route.fulfill({contentType: 'text/javascript',body: script});
        if (url.pathname.endsWith('/home-browser/status')) return route.fulfill({json:{ok:true,browser_engine:'chromium',mode:'HUMAN'}});
        return route.fulfill({contentType:'text/html',body:''});
      });
      const target = 'https://example.org/conference?a=b';
      await page.goto('http://luch.test/home/?' + new URLSearchParams({lang:locale,url:target}) + '#browser');
      await page.evaluate(lang => {
        window.LUCHDirectBrowser.sync(false, lang, 'browser', null);
        if (window.fixtureSocket) throw new Error('Unauthenticated session acquired the personal transport');
        window.LUCHDirectBrowser.sync(true, lang, 'browser', 'fixture-user');
      }, locale);
      await page.waitForFunction(() => !!window.fixtureSocket?.onmessage);
      const event = 'luch-frame';
      await page.evaluate(async ({frameFirst,event}) => {
        const common = {tab:'T',document:'D',epoch:2};
        const state = {...common,type:'state', url:'about:blank',mode:'HUMAN',tabs:[{id:'T',active:true}]};
        const channel = window.fixtureSocket;
        const image = document.createElement('canvas');
        image.width=320;image.height=480;
        const jpeg = new Uint8Array(await (await new Promise(r => image.toBlob(r,'image/jpeg'))).arrayBuffer());
        const header = new TextEncoder().encode(JSON.stringify({...common,width:320,height:480,seq:1}));
        const data = new Uint8Array(4+header.length+jpeg.length);
        new DataView(data.buffer).setUint32(0,header.length);
        data.set(header,4);data.set(jpeg,4+header.length);
        const frame = async () => {
          const received = new Promise(resolve => document.getElementById('db-frame').addEventListener(event,resolve,{once:true}));
          channel.onmessage({data:data.buffer});await received;
        };
        if (frameFirst) {await frame(); channel.onmessage({data:JSON.stringify(state)});}
        else {channel.onmessage({data:JSON.stringify(state)});await frame();}
        channel.onmessage({data:JSON.stringify(state)});await frame();
        let control = document.getElementById('db-address');
        for (let parent = control; parent; parent = parent.parentElement) parent.hidden = false;
      }, {frameFirst,event});
      await page.waitForFunction(() => !new URL(location.href).searchParams.has('url'));
      assert.deepEqual(messages.filter(m => m.op === 'navigate').map(m=>m.url), [target]);
      assert.equal(messages.some(m=>m.op==='tab.new'),false);
      const box = page.locator('#db-address');
      await box.fill('bybit.com');await box.press('Enter');
      await page.waitForFunction(() => window.fixtureSocket.url==='https://bybit.com/');
      assert.equal(messages.filter(m=>m.op==='navigate').at(-1).url,'https://bybit.com/');
      await box.fill(locale==='ru'?'Алтай & горы':'mountains & rivers');await box.press('Enter');
      await page.waitForURL('**/search/?*');
      const next=new URL(page.url());
      assert.equal(next.searchParams.get('q'),locale==='ru'?'Алтай & горы':'mountains & rivers');
      assert.equal(next.searchParams.get('lang'),locale);
      assert.equal(page.context().pages().length,1);
      await page.close();
    };
    await test(false,'ru');
    await test(true,'en');
    console.log('PASS: URL consumed once after state/frame in both orders, no extra tab, address navigates, RU/EN plain query opens Search.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error);process.exitCode=1; });
