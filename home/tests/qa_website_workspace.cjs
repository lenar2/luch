const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { chromium, webkit } = require('playwright');

// Exercises both signed-in HTML builds against the same controlled account and routes.
// This server is reachable only from the test machine. It makes no production requests.
const baseline = process.env.LUCH_HOME_BASELINE;
const output = process.env.LUCH_HOME_EVIDENCE;
const frontend = process.env.LUCH_HOME_FRONTEND || path.resolve(__dirname, '../frontend');
const githubAppPanel = process.env.LUCH_HOME_GITHUB_APP_PANEL;
const voiceAsset = process.env.LUCH_HOME_VOICE_ASSET;
const r4Only = process.argv.includes('--r4');
const r5Only = process.argv.includes('--r5');
const r6Only = process.argv.includes('--r6');
const allCases = !r4Only && !r5Only && !r6Only;
if (!baseline || !output) throw new Error('Set LUCH_HOME_BASELINE and LUCH_HOME_EVIDENCE.');
if (r6Only && !voiceAsset) throw new Error('Set LUCH_HOME_VOICE_ASSET to the composed Home voice script.');
fs.mkdirSync(output, { recursive: true });

const jobId = 'c0a80100-0000-4000-8000-000000000001';
const readyId = 'c0a80100-0000-4000-8000-000000000002';
const waitingId = 'c0a80100-0000-4000-8000-000000000003';
const artifact = process.env.LUCH_HOME_ARTIFACT;
const file = artifact ? fs.readFileSync(artifact) : Buffer.from('local fixture: verified attachment\n');
const fileName = artifact ? path.basename(artifact) : 'workspace-file.txt';
assert.match(fileName, /^[a-z0-9._-]+$/i);
const rows = [
  { id: waitingId, intent: 'Prepare a checklist:\nSort the paperwork\nContact the venue', created: 1796780170, state: 'WAITING_INPUT', result: 'Which venue is confirmed?' },
  { id: readyId, intent: 'Travel checklist', created: 1796780140, state: 'VERIFIED', result: '1. Bring your passport.\n2. Save your ticket offline.' },
  ...Array.from({ length: 10 }, (_, n) => ({
    id: `c0a80100-0000-4000-8000-${String(n + 11).padStart(12, '0')}`,
    intent: `Checklist for project ${n + 1}`, created: 1796780000 - n, state: 'VERIFIED', result: `Project ${n + 1} result`,
  })),
];
let build = 'candidate';
let account, tasks, calls, delay, rejectFirstResponse, historyUnavailable, pagedHistory, historyRequests, chats;
let chatRequests, chatResultRequests, chatRevoked, chatListGate, chatSendGate, loseChatReceipt, chatWaits;
let detailGate, exactHistoryStatus, grantTarget, grantState, detailFaultAfterGrant;
let coreCatalogue, fileListStatus, fileReadStatus, fileGate, coreAccount, creditReply, creditGate;
let githubApp, agentEnabled;
function deferred(){
  let release;
  const wait=new Promise(resolve=>{release=resolve;});
  return {wait,release};
}
function reset() {
  account = 'a';
  tasks = structuredClone(rows);
  calls = [];
  delay = 0;
  rejectFirstResponse = false;
  historyUnavailable = false;
  pagedHistory = false; historyRequests = []; chats = [];
  chatRequests=[];chatResultRequests=[];chatRevoked=false;chatListGate=chatSendGate=null;loseChatReceipt=chatWaits=false;
  detailGate=null;exactHistoryStatus=detailFaultAfterGrant=0;grantTarget=waitingId;grantState='VERIFIED';
  coreCatalogue=fileGate=coreAccount=githubApp=null;fileListStatus=fileReadStatus=200;
  agentEnabled=false;
  creditReply={status:401,body:{ok:false,error:'personal_sign_in_required'}};creditGate=null;
}
reset();
const core = { session_ready: true, configured: true, linked: true, jobs: [], catalog: { observed_at: 1796780000,
  tools: [{ name: 'job_status', available: true }, { name: 'job_list', available: true }] } };
const oldNames = { 'index.html': 'home-signed-in.html', 'app.css': 'home.css', 'app.js': 'home.js' };
function serve(req, res, name) {
  const kind = { '.js': 'application/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.html': 'text/html' }[path.extname(name)];
  const candidate = path.join(frontend, name);
  let source = path.join(baseline, oldNames[name] || name);
  if(build==='candidate'){
    if(name in oldNames||name==='recovery-tasks.js')source=candidate;
    if(name==='core-settings-panel.js'&&githubAppPanel&&(!r5Only||githubApp))source=githubAppPanel;
    if(name==='luch-voice.js'&&voiceAsset)source=voiceAsset;
  }
  if (!kind || !fs.existsSync(source)) { res.writeHead(404).end(); return; }
  res.writeHead(200, { 'Content-Type': kind, 'Cache-Control': kind === 'text/html' ? 'no-store' : 'public,max-age=600',
    'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'" });
  res.end(fs.readFileSync(source));
}
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  const current = account;
  const json = (body, status = 200) => res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end(JSON.stringify(body));
  if (url.pathname === '/home/' && account === null) return serve(req, res, 'consent.html');
  if (url.pathname === '/home/') return serve(req, res, 'index.html');
  if (url.pathname.startsWith('/assets/')) return serve(req, res, path.basename(url.pathname));
  if (url.pathname === '/home/telegram/oauth/agent/personal/home-browser/credits') {
    calls.push([req.method,'credits']);
    const reply=creditReply;
    if(creditGate){const gate=creditGate;creditGate=null;gate.started.release();await gate.wait;}
    return json(reply.body,reply.status);
  }
  if (!url.pathname.startsWith('/home/api/')) return serve(req, res, path.basename(url.pathname));
  const route = url.pathname.slice('/home/api/'.length);
  calls.push([req.method, route]);
  let body = {};
  if (req.method === 'POST') {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    body = JSON.parse(Buffer.concat(chunks).toString());
    if (req.headers['x-luch-csrf'] !== `csrf-${current}`) return json({ error: 'Session validation failed' }, 403);
  }
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  if (route === 'state') {
    await pause(delay);
    return json(current ? { authenticated: true, username: `workspace-${current}`, display_name: 'Your account', csrf: `csrf-${current}`, checks: [], activity: [] } : { authenticated: false });
  }
  if (route === 'core') {
    await pause(delay);
    const connection=coreAccount?{account:coreAccount,settings_stage:'LINKED',same_account:true}:undefined;
    return json({...core,session_ready:!chatRevoked,catalog:coreCatalogue||core.catalog,connection});
  }
  if (route === 'core/tasks/history') {
    await pause(delay);
    if (historyUnavailable) return json({ error: 'Temporarily unavailable' }, 503);
    const owned = current === 'a' ? tasks : [];
    const scope = `test-scope-${current}`;
    if (pagedHistory && body.view === 'workspace-task') {
      historyRequests.push(body);
      if(exactHistoryStatus){const status=exactHistoryStatus;exactHistoryStatus=0;return json({error:'Saved task unavailable'},status);}
      const task=structuredClone(owned.find(task=>task.id===body.id)||null);
      if(detailGate){const gate=detailGate;detailGate=null;await gate.wait;}
      return json({scope,task});
    }
    if (pagedHistory && body.view === 'workspace-history') {
      historyRequests.push(body);
      const q = body.q.toLowerCase();
      const list = owned.filter(task => (body.source === 'all' || (task.surface === 'extension' ? body.source === 'extension' : body.source === 'web')) &&
        (!q || `${task.intent}\n${task.result}`.toLowerCase().includes(q)))
        .sort((a,b)=>b.created-a.created || b.id.localeCompare(a.id));
      const start = body.cursor ? list.findIndex(task=>task.id===body.cursor.id)+1 : 0;
      const tasks = list.slice(start,start+12).map(({result,...task})=>task);
      const last = tasks.at(-1);
      return json({scope,tasks,next_cursor: list.length>start+12 ? {created:last.created,id:last.id} : null});
    }
    return json({ scope, available: true, tasks: owned.filter(task=>!task.surface||task.surface==='home').slice(0,20), workspace_history:pagedHistory });
  }
  if (route === 'core/tasks/submit') {
    assert.equal(body.scope, `test-scope-${current}`);
    if (!tasks.some(task => task.id === body.id)) tasks.unshift({ id: body.id, state: 'VERIFIED', intent: body.text, result: 'Saved checklist result', created: 1796780150 });
    if (rejectFirstResponse) { rejectFirstResponse = false; return json({error:'Receipt unavailable'}, 503); }
    return json({ ok: true, id: body.id, scope: body.scope }, 202);
  }
  if (route === 'core/native-jobs') {
    if(fileListStatus!==200)return json({error:'Recent jobs unavailable'},fileListStatus);
    return json({ jobs: [{ id: jobId, tool: 'files_read', state: 'DONE' }], canCancel: false });
  }
  if (route === `core/artifacts/${jobId}`) {
    if(fileReadStatus!==200)return json({error:'Verified artifact unavailable'},fileReadStatus);
    if(fileGate){const gate=fileGate;fileGate=null;gate.started.release();await gate.wait;}
    res.writeHead(200, { 'Content-Type': 'application/octet-stream', 'Content-Disposition': `attachment; filename="${fileName}"` });
    return res.end(file);
  }
  if (route === 'integrations/github/issues/connect') {
    assert.deepEqual(body,{repo:'fixture/consented',token:'fixture-scope-token'});
    tasks=tasks.map(task=>task.id===grantTarget?{...task,state:grantState,github_connection_required:false,
      result:grantState==='VERIFIED'?'https://github.com/fixture/consented/issues/1':''}:task);
    if(detailFaultAfterGrant){exactHistoryStatus=detailFaultAfterGrant;detailFaultAfterGrant=0;}
    return json({ok:true});
  }
  if(route==='integrations'&&githubApp){
    const connections=current==='a'?[{
      id:'fixture-github',account:'fixture-linked',status:'active',renewal:'automatic',expires_at:1800000000,
      mode:'github_app',selected_repositories:githubApp.chosen,selection_revision:githubApp.revision
    }]:[];
    return json({ok:true,inbox_state:'available',services:[{
      id:'github',name:'GitHub',category:'developer',description:{en:'Repository files',ru:'Файлы репозитория'},
      status:connections.length?'active':'ready',can_connect:!connections.length,origin:'https://github.com',path:'/login/oauth/authorize',
      github_app_ready:true,install_url:'https://github.com/apps/luch-one/installations/new',connections
    }]});
  }
  if(route==='integrations/github/app/inventory'&&githubApp){
    assert.equal(body.connection_id,'fixture-github');
    githubApp.inventory.push({installation:body.installation_id,page:body.page});
    const result={ok:true,connection_id:'fixture-github',selection_revision:githubApp.revision,next_page:body.page===1?2:null};
    if(body.installation_id===null)result.installations=[{installation_id:1,account:'fixture-organization'}];
    else result.repositories=body.page===1?githubApp.repos.slice(0,2):githubApp.repos.slice(2);
    return json(result);
  }
  if(route==='integrations/github/app/select'&&githubApp){
    const fixture=githubApp;
    fixture.saves.push(body);
    const gate=fixture.gate;
    if(gate){fixture.gate=null;gate.started.release();await gate.wait;}
    if(fixture.fails)return json({error:'provider_operation_unavailable'},503);
    assert.equal(body.expected_revision,fixture.revision);
    fixture.chosen=fixture.repos.filter(repo=>body.repositories.some(r=>r.repo_id===repo.repo_id));
    fixture.revision++;
    return json({ok:true,connection_id:'fixture-github',selection_revision:fixture.revision});
  }
  if (route === 'integrations') return json({ ok: true, inbox_state: 'available', services: [
    {id:'github',name:'GitHub',category:'developer',description:{en:'Repository files and issues',ru:'Файлы репозитория и задачи'},status:'authorized',can_connect:false,origin:'https://github.com',path:'/'},
    {id:'avito',name:'Avito',category:'marketplace',description:{en:'Listings and messages',ru:'Объявления и сообщения'},status:'unconfigured',can_connect:false,origin:'https://www.avito.ru',path:'/'},
  ] });
  if (route.endsWith('/grants')) return json({ grants: [] });
  if (route === 'agent') return json({ jobs: [], authorized: agentEnabled, configured: agentEnabled });
  if (route === 'core/chats') return chatRevoked ? json({error:'Core connection revoked'},403) : json({jobs:current==='a'?chats:[]});
  if (route === 'core/chats/options') {
    if(chatRevoked)return json({error:'Core connection revoked'},403);
    if(body.deviceId&&chatListGate){const gate=chatListGate;chatListGate=null;await gate.wait;}
    return json(body.deviceId ? {ready:true,threads:[{provider:'chatgpt',thread:'Release'}]} :
      {devices:[{id:'device-one',name:'Device one'},{id:'device-two',name:'Device two'}]});
  }
  if (route === 'core/chats/send') {
    if(chatRevoked)return json({error:'Core connection revoked'},403);
    chatRequests.push(body);
    const pending=loseChatReceipt||chatWaits;
    const job={id:body.id,device:body.deviceId,provider:body.provider,thread:body.thread,message:body.message,
      state:pending?'pending':'done',job_id:pending?jobId:null,reply:pending?'':'Exact fixture reply',created:1796780175};
    chats.push(job);
    if(chatSendGate){const gate=chatSendGate;chatSendGate=null;await gate.wait;}
    if(loseChatReceipt){loseChatReceipt=false;return json({error:'Receipt unavailable'},503);}
    return json({ok:true,job});
  }
  if (route === 'core/chats/result') {
    chatResultRequests.push(body.id);
    if(chatRevoked)return json({error:'Core connection revoked'},403);
    const job=current==='a'?chats.find(chat=>chat.id===body.id):null;
    if(!job)return json({error:'Message not found.'},404);
    if(chatWaits)return json({ok:true,job});
    job.state='done';job.reply='Verified chat receipt';
    return json({ok:true,job});
  }
  if (route === 'logout') { account = null; return json({ ok: true }); }
  return json({ ok: true, enabled: false });
});

const samples = [], scenarios = [], catalogWitness = [];
const millis = n => Math.round(n * 10) / 10;
async function pageFor(browser, width, locale = 'en') {
  const context = await browser.newContext({ viewport: { width, height: width < 761 ? 844 : 900 }, locale: `${locale}-${locale === 'en' ? 'US' : 'RU'}`, acceptDownloads: true });
  await context.addInitScript(() => {
    window.fixtureVitals = { lcp: null, shift: 0 };
    try {
      new PerformanceObserver(list => { for (const entry of list.getEntries()) window.fixtureVitals.lcp = entry.startTime; }).observe({ type: 'largest-contentful-paint', buffered: true });
      new PerformanceObserver(list => { for (const entry of list.getEntries()) if (!entry.hadRecentInput) window.fixtureVitals.shift += entry.value; }).observe({ type: 'layout-shift', buffered: true });
    } catch {}
  });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.stack || error.message));
  return { context, page, errors };
}
function visible(page, selector) { return page.locator(selector).waitFor({ state: 'visible', timeout: 5000 }); }
async function clean(run) { assert.deepEqual(run.errors, []); await run.context.close(); }

async function benchmark(browser, baseUrl) {
  for (const width of [390, 1280]) {
    for (let i = 0; i < 6; i++) {
      for (const version of i % 2 ? ['candidate', 'baseline'] : ['baseline', 'candidate']) {
        build = version;
        reset();
        delay = 80;
        const run = await pageFor(browser, width);
        const { page } = run;
        for (const pass of ['cold','repeat']) {
          calls.length = 0;
          const began = performance.now();
          await page.goto(baseUrl + '/home/', { waitUntil: 'commit' });
          await visible(page, '#workspace');
          const shell = millis(performance.now()-began);
          const canCompose = version === 'candidate';
          if (!canCompose) {
            if (width <= 760) await page.locator('#workspace-menu-button').click();
            await page.locator('#side-nav [data-go="assistants"]').click();
          }
          await visible(page, '#core-task-lines');
          await page.locator('#core-task-lines').fill('Prepare a checklist:\nPack\nCheck tickets');
          await page.waitForFunction(() => !document.getElementById('core-task-submit').disabled);
          const ready = millis(performance.now()-began);
          const metrics = await page.evaluate(() => ({...window.fixtureVitals, resources:performance.getEntriesByType('resource').length}));
          samples.push({ version, width, pass, sample:i, shell, ready, ...metrics, api: calls.map(call => call[1]) });
          if (i === 0 && pass === 'cold') {
            await page.locator('#core-task-lines').fill('');
            await page.screenshot({path: path.join(output, `comparison-${version}-${width}.png`)});
          }
        }
        await clean(run);
      }
    }
  }
}

async function layouts(browser, baseUrl, engine) {
  build = 'candidate';
  for (const width of [320,390,768,1280]) {
    for (const locale of ['en','ru']) {
      reset();
      const run = await pageFor(browser,width,locale);
      const { page } = run;
      await page.goto(`${baseUrl}/home/?lang=${locale}`);
      await visible(page,'#core-task-lines');
      assert.equal(await page.locator('html').getAttribute('lang'),locale);
      const styles = await page.evaluate(() => ({
        width: document.documentElement.scrollWidth, viewport: innerWidth,
        ink: getComputedStyle(document.body).color, fill: getComputedStyle(document.querySelector('#core-task-submit')).backgroundColor,
        button: document.querySelector('#core-task-submit').getBoundingClientRect().height,
      }));
      assert.equal(styles.width, styles.viewport);
      assert.equal(styles.ink,'rgb(11, 41, 48)');
      assert.equal(styles.fill,'rgb(20, 60, 67)');
      assert.ok(styles.button >= 44);
      await page.locator('#core-task-lines').fill('Draft in this tab');
      const sidebar = page.locator('#workspace-menu-button');
      await sidebar.click();
      if (width <= 760) {
        await visible(page,'#workspace-history');
        assert.equal(await page.locator('.canvas').evaluate(node => node.inert),true);
        await page.locator('#workspace-sidebar-close').focus();
        await page.keyboard.press('Shift+Tab');
        assert.ok(await page.locator('#workspace-sidebar').evaluate(node => node.contains(document.activeElement)));
        if (locale === 'en') await page.screenshot({path:path.join(output,`drawer-${engine}-${width}.png`)});
        await page.keyboard.press('Escape');
        assert.equal(await sidebar.evaluate(node=>document.activeElement===node),true);
        await sidebar.click();
        await page.locator('#workspace-account-mobile').click();
        assert.equal(await page.locator('#workspace-account-card h2').evaluate(node=>document.activeElement===node),true);
      } else {
        assert.equal(await sidebar.getAttribute('aria-expanded'),'false');
        assert.equal(await page.locator('#workspace-history').isVisible(),false);
        await sidebar.click();
        await visible(page,'#workspace-history');
      }
      assert.equal(await page.locator('#core-task-lines').inputValue(),'Draft in this tab');
      await page.reload();
      await page.waitForFunction(() => document.getElementById('core-task-lines').value === 'Draft in this tab');
      await page.locator('#core-task-lines').fill('');
      await page.screenshot({path:path.join(output,`home-${engine}-${locale}-${width}.png`)});
      await clean(run);
      scenarios.push(`${engine} ${locale} ${width}px layout, drawer, keyboard and draft reload`);
    }
  }
}

async function tasksAndFiles(browser,baseUrl) {
  reset();
  const run = await pageFor(browser, 1280);
  const { page } = run;
  const writes = () => calls.filter(([,route])=>route==='core/tasks/submit').length;
  await page.goto(baseUrl+'/home/');
  const search = page.locator('#workspace-search');
  await visible(page, `a[href="#task=${waitingId}"]`);
  assert.match(await page.locator(`a[href="#task=${waitingId}"]`).innerText(),/Needs attention/);
  assert.equal(await page.locator('#workspace-history-list a').count(),6);
  await page.locator('#workspace-history-more').click();
  assert.equal(await page.locator('#workspace-history-list a').count(),12);
  await search.fill('passport');
  assert.equal(await page.locator('#workspace-history-list a').count(),1);
  await page.locator(`a[href="#task=${readyId}"]`).click();
  await visible(page,'#workspace-open-task');
  assert.match(await page.locator('#core-task-list').innerText(),/Bring your passport/);
  assert.equal(await page.locator('#core-task-lines').isVisible(),false);
  await page.reload();
  await page.locator('#core-task-list').getByText(/Bring your passport/).waitFor();
  historyUnavailable=true;
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await visible(page,'#workspace-history-retry');
  assert.match(await page.locator('#core-task-list').innerText(),/Bring your passport/);
  historyUnavailable=false;
  await page.locator('#workspace-history-retry').click();
  await page.locator('#workspace-history-retry').waitFor({state:'hidden'});
  assert.equal(writes(),0);
  await page.locator('#workspace-new').click();
  await page.locator('#workspace-filters [data-source="telegram"]').click();
  assert.equal(await page.locator('#workspace-history-list a').count(),0);
  assert.equal(await page.locator('#workspace-history-surface').getAttribute('href'),'https://t.me/LuchAgentBot');
  await page.locator('#workspace-filters [data-source="all"]').click();
  scenarios.push('Read-only exact-task reopen, source separation, search and history expansion');

  await page.locator('#core-task-lines').fill('Prepare a checklist:\nPack\nCheck tickets');
  rejectFirstResponse = true;
  await page.locator('#core-task-submit').click();
  await visible(page,'#workspace-history-retry');
  await page.locator('#workspace-history-retry').click();
  await page.locator('#core-task-list').getByText('Saved checklist result').waitFor();
  assert.equal(writes(),1);
  scenarios.push('Lost submission response recovers the original saved task ID without another write');

  const uploaded = page.locator('#workspace-files-list [data-core-artifact-check]');
  await page.locator('[data-go="files"]').click();
  await uploaded.waitFor();
  const downloading = page.waitForEvent('download');
  await uploaded.click();
  const downloaded = await downloading;
  assert.equal(downloaded.suggestedFilename(),fileName);
  assert.deepEqual(fs.readFileSync(await downloaded.path()),file);
  assert.equal(writes(),1);
  scenarios.push('Files uses the existing artifact route and preserves every byte in the attachment');

  await page.locator('#workspace-new').click();
  await page.locator('#core-task-lines').fill('Account A draft');
  account = 'b';
  await page.reload();
  await page.getByText('No tasks yet.',{exact:true}).waitFor();
  assert.equal(await page.locator('#core-task-lines').inputValue(),'');
  await page.goto(`${baseUrl}/home/#task=${readyId}`);
  await page.getByText('This task is unavailable in your history.').waitFor();
  assert.equal(await page.getByText(/passport/).count(),0);
  assert.equal(writes(),1);
  scenarios.push('Account B sees neither account A draft nor result, even through the exact URL');
  await clean(run);
}

async function pagedTasks(browser,baseUrl) {
  reset(); pagedHistory = true;
  const oldest = 'c0a80100-0000-4000-8000-000000000033';
  const extension = 'c0a80100-0000-4000-8000-000000000034';
  for (let n=0;n<23;n++) tasks.push({id:`c0a80100-0000-4000-8000-${String(n+40).padStart(12,'0')}`,
    intent:`Older checklist ${n}`,created:1796600000-n,state:'VERIFIED',result:`Recovered result ${n}`});
  tasks.push({id:oldest,intent:'Oldest task with Cyrillic',created:1796500000,state:'VERIFIED',result:'АРХИВНЫЙ РЕЗУЛЬТАТ'});
  tasks.push({id:extension,intent:'Extension task',created:1796780200,state:'VERIFIED',surface:'extension',result:'Result from the exact extension task'});
  const run = await pageFor(browser,1280);
  const {page} = run;
  await page.goto(baseUrl+'/home/');
  await visible(page,`a[href="#task=${extension}"]`);
  for (let n=0;n<4;n++) await page.locator('#workspace-history-more').click();
  assert.ok(historyRequests.some(request=>request.cursor));
  const links = await page.locator('#workspace-history-list a').evaluateAll(nodes=>nodes.map(node=>node.getAttribute('href')));
  assert.equal(links.length,new Set(links).size);
  await page.locator('#workspace-search').fill('архивный результат');
  await visible(page,`a[href="#task=${oldest}"]`);
  await page.locator(`a[href="#task=${oldest}"]`).click();
  await page.getByText('АРХИВНЫЙ РЕЗУЛЬТАТ',{exact:true}).waitFor();
  assert.ok(historyRequests.some(request=>request.view==='workspace-task'&&request.id===oldest));
  await page.locator('#workspace-search').fill('');
  await page.locator('#workspace-filters [data-source="extension"]').click();
  await visible(page,`a[href="#task=${extension}"]`);
  assert.match(await page.locator('#workspace-history-list').innerText(),/Extension · Ready/);
  await page.locator(`a[href="#task=${extension}"]`).click();
  await page.getByText('Result from the exact extension task',{exact:true}).waitFor();
  await page.reload();
  await page.getByText('Result from the exact extension task',{exact:true}).waitFor();
  tasks = tasks.filter(task=>task.id!==extension);
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.getByText('This task is unavailable in your history.').waitFor();
  assert.equal(await page.getByText('Result from the exact extension task',{exact:true}).count(),0);
  assert.equal(calls.filter(([,route])=>route==='core/tasks/submit').length,0);
  scenarios.push('Server cursor pages, Cyrillic search past the legacy limit, exact Extension reopen and revocation');
  await clean(run);
}

async function connectedChats(browser,baseUrl) {
  reset();
  const first='ab000000000000000000000000000001';
  const latest='ab000000000000000000000000000002';
  const other='ab000000000000000000000000000003';
  chats=[
    {id:other,device:'device-two',provider:'chatgpt',thread:'Release',created:1796780160,state:'done',message:'Separate device question',reply:'Separate device answer'},
    {id:latest,device:'device-one',provider:'chatgpt',thread:'Release',created:1796780150,state:'done',message:'Release review',reply:'Release reviewed'},
    {id:first,device:'device-one',provider:'chatgpt',thread:'Release',created:1796780130,state:'done',message:'Release notes',reply:'Notes saved'},
  ];
  const run=await pageFor(browser,1280);
  const {page}=run;
  await page.goto(baseUrl+'/home/');
  await visible(page,'#workspace-conversations summary');
  assert.equal(calls.filter(([,route])=>route==='core/chats').length,0);
  await page.locator('#workspace-conversations summary').click();
  await visible(page,`a[href="#chat=${latest}"]`);
  assert.equal(await page.locator('#workspace-conversations-list a').count(),2);
  await page.locator(`a[href="#chat=${latest}"]`).click();
  await page.locator('#account-chat-history').getByText(/Notes saved/).waitFor();
  assert.equal(await page.locator('#account-chat-history').getByText(/Separate device answer/).count(),0);
  await page.getByRole('button',{name:'Use this conversation'}).click();
  await page.waitForFunction(()=>document.getElementById('account-chat-device').value==='device-one' && document.getElementById('account-chat-thread').value==='0');
  await page.locator('#account-chat-message').fill('Keep this draft in device one');
  await page.locator(`a[href="#chat=${other}"]`).click();
  await page.getByRole('button',{name:'Use this conversation'}).click();
  await page.waitForFunction(()=>document.getElementById('account-chat-device').value==='device-two' && document.getElementById('account-chat-thread').value==='0');
  assert.equal(await page.locator('#account-chat-message').inputValue(),'');
  await page.locator(`a[href="#chat=${latest}"]`).click();
  await page.getByRole('button',{name:'Use this conversation'}).click();
  await page.waitForFunction(()=>document.getElementById('account-chat-message').value==='Keep this draft in device one');
  const link=page.url();
  await page.reload();
  await page.locator('#account-chat-history').getByText(/Release reviewed/).waitFor();
  assert.equal(page.url(),link);
  account='b';await page.reload();
  await page.locator('#account-chat-history').getByText(/saved conversation is unavailable/).waitFor();
  assert.equal(await page.locator('#account-chat-history').getByText(/Release reviewed/).count(),0);
  assert.equal(calls.filter(([,route])=>route==='core/chats/send').length,0);
  scenarios.push('Connected conversations group by exact device/provider/thread, reopen without sending, retain in-tab drafts and reject cross-account links');
  await clean(run);
}

const routeA='ab000000000000000000000000000011';
const routeB='ab000000000000000000000000000012';
const missingRoute='ab000000000000000000000000000013';
const seedRoutes=()=>[
  {id:routeA,device:'device-one',provider:'chatgpt',thread:'Release',created:1796780130,state:'done',message:'Device one conversation',reply:'Device one saved reply'},
  {id:routeB,device:'device-two',provider:'chatgpt',thread:'Release',created:1796780140,state:'done',message:'Device two conversation',reply:'Device two saved reply'},
];
async function openSavedRoute(page,id){
  if(await page.locator('#workspace-sidebar-close').count() && !await page.locator('#workspace-conversations').isVisible()){
    await page.locator('#workspace-menu-button').click();
  }
  const details=page.locator('#workspace-conversations');
  if(!await details.evaluate(node=>node.open))await details.locator('summary').click();
  await details.locator(`a[href="#chat=${id}"]`).click();
}
async function tryStaleChatSend(page){
  await page.evaluate(()=>{
    const button=document.getElementById('account-chat-send');
    button.disabled=false;button.click();
  });
}
async function resolvedChat(page,locale,device){
  await page.getByRole('button',{name:locale==='ru'?'Продолжить в этом чате':'Use this conversation',exact:true}).click();
  await page.waitForFunction(value=>document.getElementById('account-chat-device').value===value &&
    !document.getElementById('account-chat-message').disabled, device);
}
async function savedConversationDestination(browser,baseUrl){
  for(const [width,locale] of [[390,'en'],[390,'ru'],[1280,'en'],[1280,'ru']]){
    reset();chats=seedRoutes();
    const run=await pageFor(browser,width,locale);
    const {page}=run, input=page.locator('#account-chat-message'), send=page.locator('#account-chat-send');
    await page.goto(`${baseUrl}/home/?lang=${locale}`);
    await openSavedRoute(page,routeA);
    await resolvedChat(page,locale,'device-one');
    await input.fill('Draft for device one');
    await openSavedRoute(page,routeB);
    await page.locator('#account-chat-history').getByText('Device two saved reply').waitFor();
    assert.equal(await page.locator('#account-chat-history').getByText('Device one saved reply').count(),0);
    assert.equal(await input.isVisible(),false);
    assert.equal(await input.inputValue(),'');
    assert.equal(await send.isDisabled(),true);
    await tryStaleChatSend(page);
    assert.equal(chatRequests.length,0);
    await page.goBack();
    await page.waitForFunction(()=>document.getElementById('account-chat-message').value==='Draft for device one');
    assert.equal(await input.isEnabled(),true);
    await page.goForward();
    await page.waitForFunction(()=>document.getElementById('account-chat-message').disabled);
    assert.equal(await input.inputValue(),'');
    await resolvedChat(page,locale,'device-two');
    await input.fill('Reply to device two only');
    const accepted=page.waitForRequest(request=>request.url().endsWith('/core/chats/send'));
    const gate=chatSendGate=deferred();
    await send.evaluate(button=>{button.click();button.click();});
    await accepted;
    await openSavedRoute(page,routeA);
    assert.equal(await input.isVisible(),false);
    gate.release();
    await resolvedChat(page,locale,'device-one');
    assert.equal(await input.inputValue(),'Draft for device one');
    assert.equal(chatRequests.length,1);
    const {id,...destination}=chatRequests[0];
    assert.match(id,/^[a-f0-9]{32}$/);
    assert.deepEqual(destination,{deviceId:'device-two',provider:'chatgpt',thread:'Release',message:'Reply to device two only'});
    // Change the URL and attempt a stale click in the same browser turn.
    await page.evaluate(missing=>{
      location.hash='chat='+missing;
      const button=document.getElementById('account-chat-send');button.disabled=false;button.click();
    },missingRoute);
    await page.locator('#account-chat-history').getByText(locale==='ru'?'Этот сохранённый чат недоступен.':'This saved conversation is unavailable.').waitFor();
    await tryStaleChatSend(page);
    assert.equal(await input.inputValue(),'');
    assert.equal(chatRequests.length,1);
    await page.goBack();
    await page.waitForFunction(()=>document.getElementById('account-chat-message').value==='Draft for device one');
    account='b';await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
    await page.locator('#account-chat-history').getByText(locale==='ru'?'Этот сохранённый чат недоступен.':'This saved conversation is unavailable.').waitFor();
    await tryStaleChatSend(page);
    assert.equal(await input.inputValue(),'');
    assert.equal(chatRequests.length,1);
    scenarios.push(`${locale} ${width}px saved conversation binds the exact device, preserves drafts, fences stale sends, history navigation and account changes`);
    await clean(run);
  }
}
async function savedConversationRevoke(browser,baseUrl){
  reset();chats=seedRoutes();
  const run=await pageFor(browser,390,'ru');
  const {page}=run;
  await page.goto(`${baseUrl}/home/?lang=ru#chat=${routeA}`);
  await resolvedChat(page,'ru','device-one');
  await page.locator('#account-chat-message').fill('Draft before access was revoked');
  await openSavedRoute(page,routeB);
  const gate=chatListGate=deferred();
  const threads=page.waitForRequest(request=>request.url().endsWith('/core/chats/options')&&request.postDataJSON()?.deviceId==='device-two');
  await page.getByRole('button',{name:'Продолжить в этом чате',exact:true}).click();
  const response=(await threads).response();
  chatRevoked=true;
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.locator('#account-chat-connect').waitFor();
  gate.release();
  await (await response).finished();
  await tryStaleChatSend(page);
  assert.equal(await page.locator('#account-chat-message').inputValue(),'');
  assert.equal(await page.locator('#account-chat-history').getByText(/saved reply/).count(),0);
  assert.equal(chatRequests.length,0);
  scenarios.push('ru 390px revoke clears the drafts and invalidates a delayed device response');
  await clean(run);
}
async function ambiguousChatReceipt(browser,baseUrl){
  reset();chats=seedRoutes();loseChatReceipt=true;
  const run=await pageFor(browser,1280);
  const {page}=run;
  await page.goto(`${baseUrl}/home/#chat=${routeB}`);
  await resolvedChat(page,'en','device-two');
  await page.locator('#account-chat-message').fill('Check the original receipt');
  await page.locator('#account-chat-send').click();
  await page.getByRole('button',{name:'Read result',exact:true}).click();
  await page.locator('#account-chat-history').getByText('Verified chat receipt').waitFor();
  assert.equal(chatRequests.length,1);
  assert.deepEqual(chatResultRequests,[chatRequests[0].id]);
  assert.equal(await page.locator('#account-chat-message').inputValue(),'');
  scenarios.push('en 1280px uncertain chat admission recovers the original message ID without issuing another send');
  await clean(run);
}

async function holdConversationHistory(page,{holdState=false,empty=false}={}){
  const ready=deferred(), released=deferred(), finished=deferred();
  await page.route(/\/home\/api\/core\/chats$/,async route=>{
    const response=await route.fetch();
    const payload=await response.json();
    if(holdState){
      await page.route(/\/home\/api\/state$/,async check=>{
        const state=await check.fetch();
        ready.release();
        await released.wait;
        await check.fulfill({response:state});
        finished.release();
      },{times:1});
    }else{
      ready.release();
      await released.wait;
    }
    await route.fulfill({response,json:empty?{jobs:[]}:payload});
    if(!holdState)finished.release();
  },{times:1});
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await ready.wait;
  return async()=>{
    released.release();await finished.wait;
  };
}
async function watchConversation(page){
  await page.evaluate(()=>{
    const history=document.getElementById('account-chat-history');
    window.fixtureConversation=[];
    new MutationObserver(()=>window.fixtureConversation.push(history.textContent)).observe(history,{childList:true,subtree:true});
  });
}
async function releaseConversationHistory(page,release,expected){
  const before=await page.evaluate(()=>window.fixtureConversation.length);
  await release();
  await page.waitForFunction(length=>window.fixtureConversation.length>length,before,{timeout:5000});
  const snapshots=await page.evaluate(length=>window.fixtureConversation.slice(length),before);
  for(const snapshot of snapshots)assert.match(snapshot,expected);
}
async function delayedConversationReceipts(browser,baseUrl){
  for(const [width,locale] of [[390,'en'],[390,'ru'],[1280,'en'],[1280,'ru']]){
    reset();chats=seedRoutes();chatWaits=true;
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#chat=${routeA}`);
    await resolvedChat(page,locale,'device-one');
    const missing=await holdConversationHistory(page,{holdState:width===390,empty:true});
    await page.locator('#account-chat-message').fill('Keep the acknowledged message');
    await page.locator('#account-chat-send').click();
    const history=page.locator('#account-chat-history');
    await history.getByText('Keep the acknowledged message',{exact:false}).waitFor();
    await watchConversation(page);
    const historyReads=calls.filter(([,route])=>route==='core/chats').length;
    const refresh=page.waitForResponse(async response=>response.url().endsWith('/core/chats')&&response.ok()&&
      (await response.json()).jobs.some(job=>job.id===chatRequests[0].id));
    await releaseConversationHistory(page,missing,/Keep the acknowledged message/);
    await refresh;
    assert.equal(calls.filter(([,route])=>route==='core/chats').length,historyReads+1);
    await history.getByRole('button',{name:locale==='ru'?'Получить ответ':'Read result',exact:true}).waitFor();
    const pending=await holdConversationHistory(page,{holdState:width===1280});
    chatWaits=false;
    await history.getByRole('button',{name:locale==='ru'?'Получить ответ':'Read result',exact:true}).click();
    await history.getByText('Verified chat receipt',{exact:true}).waitFor();
    await watchConversation(page);
    await releaseConversationHistory(page,pending,/Verified chat receipt/);
    assert.equal(await history.getByRole('button',{name:locale==='ru'?'Получить ответ':'Read result',exact:true}).count(),0);
    if(width===1280&&locale==='en'){
      await page.reload();
      await history.getByText('Verified chat receipt',{exact:true}).waitFor();
    }
    assert.equal(chatRequests.length,1);
    assert.ok(chatResultRequests.length>=1);
    assert.deepEqual([...new Set(chatResultRequests)],[chatRequests[0].id]);
    scenarios.push(`${locale} ${width}px an acknowledged ID survives an empty snapshot and its completed reply survives delayed pending history`);
    await clean(run);
  }
}

async function boundedConversationReads(browser,baseUrl){
  reset();chats=seedRoutes();chatWaits=true;
  const run=await pageFor(browser,1280);
  const {page}=run;
  await page.clock.install();
  await page.goto(`${baseUrl}/home/#chat=${routeA}`);
  await resolvedChat(page,'en','device-one');
  await page.locator('#account-chat-message').fill('Still waiting for the original reply');
  await page.locator('#account-chat-send').click();
  const history=page.locator('#account-chat-history');
  await history.getByText('Still waiting for the original reply',{exact:false}).waitFor();
  for(let i=0;i<6;i++){
    const receipt=page.waitForResponse(response=>response.url().endsWith('/core/chats/result')&&response.ok());
    await page.clock.fastForward(i===0?1100:3200);
    await receipt;
    await history.getByRole('button',{name:'Read result',exact:true}).waitFor();
  }
  await page.clock.fastForward(25000);
  assert.equal(chatResultRequests.length,6);
  chatWaits=false;
  await history.getByRole('button',{name:'Read result',exact:true}).click();
  await history.getByText('Verified chat receipt',{exact:true}).waitFor();
  assert.equal(chatResultRequests.length,7);
  assert.deepEqual([...new Set(chatResultRequests)],[chatRequests[0].id]);
  assert.equal(chatRequests.length,1);
  scenarios.push('Automatic exact chat reads stop after six attempts and manual recovery checks the same ID');
  await clean(run);
}

async function delayedConversationAuthorization(browser,baseUrl){
  for(const [width,locale,revoke] of [[390,'ru',true],[1280,'en',false]]){
    reset();chats=seedRoutes();loseChatReceipt=true;
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#chat=${routeA}`);
    await resolvedChat(page,locale,'device-one');
    const missing=await holdConversationHistory(page,{empty:true});
    await page.locator('#account-chat-message').fill('Unconfirmed private message');
    await page.locator('#account-chat-send').click();
    const history=page.locator('#account-chat-history');
    await history.getByText('Unconfirmed private message',{exact:false}).waitFor();
    await watchConversation(page);
    await releaseConversationHistory(page,missing,/Unconfirmed private message/);
    const pending=await holdConversationHistory(page,{holdState:revoke});
    if(revoke){
      chatRevoked=true;
      await history.getByRole('button',{name:'Получить ответ',exact:true}).click();
      await page.locator('#account-chat-connect').waitFor();
    }else{
      account='b';
      await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
      await history.getByText('This saved conversation is unavailable.').waitFor();
    }
    await pending();
    assert.equal(await history.getByText('Unconfirmed private message',{exact:false}).count(),0);
    assert.equal(chatRequests.length,1);
    scenarios.push(`${locale} ${width}px uncertain receipt survives delayed history, then disappears on ${revoke?'revocation':'account change'}`);
    await clean(run);
  }
}

const archiveTaskId='c0a80100-0000-4000-8000-000000000077';
function seedArchivedGrant(){
  pagedHistory=true;grantTarget=archiveTaskId;
  tasks=tasks.map(task=>({...task,state:'VERIFIED'}));
  tasks.push({id:archiveTaskId,intent:'Create an issue for archived conversation',workflow_kind:'github_issue',github_repo:'fixture/consented',
    github_connection_required:true,created:1796500000,state:'WAITING_INPUT',surface:'extension',result:'An existing repository is required'});
}
async function startArchivedGrant(page){
  await page.locator('#core-task-list').getByRole('button',{name:/Connect GitHub Issues|Подключить GitHub Issues/}).click();
  const form=page.locator('#workspace-task-action form');
  await form.locator('input').fill('fixture-scope-token');
  await form.locator('button[type="submit"]').click();
}
function verifyArchivedTask(){
  tasks=tasks.map(task=>task.id===archiveTaskId?{...task,state:'VERIFIED',result:'https://github.com/fixture/consented/issues/1'}:task);
}
async function archivedTaskContinuation(browser,baseUrl){
  for(const [width,locale,progresses,transient] of [[390,'en',true,false],[390,'ru',false,true],[1280,'en',false,false],[1280,'ru',true,true]]){
    reset();seedArchivedGrant();
    grantState=progresses?'PENDING':'VERIFIED';
    if(transient)detailFaultAfterGrant=503;
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.clock.install();
    await page.goto(`${baseUrl}/home/?lang=${locale}#task=${archiveTaskId}`);
    await startArchivedGrant(page);
    if(transient){
      const retry=page.locator('#core-task-list').getByRole('button',{name:/Check saved result|Проверить сохранённый результат/});
      await retry.waitFor();
      assert.equal(await page.locator('#core-task-list').getByRole('button',{name:/Connect GitHub Issues|Подключить GitHub Issues/}).count(),0);
      await retry.click();
    }
    if(progresses){
      await page.locator('#core-task-list strong').filter({hasText:locale==='ru'?'Выполняется':'In progress'}).waitFor();
      verifyArchivedTask();
      await page.clock.fastForward(4100);
    }
    await page.locator('#core-task-list a[href="https://github.com/fixture/consented/issues/1"]').waitFor();
    assert.ok(page.url().endsWith(`#task=${archiveTaskId}`));
    const reads=historyRequests.filter(request=>request.view==='workspace-task');
    assert.ok(reads.length>1&&reads.every(request=>request.id===archiveTaskId));
    assert.equal(calls.filter(([,route])=>route==='integrations/github/issues/connect').length,1);
    assert.equal(calls.filter(([,route])=>route==='core/tasks/submit').length,0);
    await page.clock.fastForward(12000);
    assert.equal(historyRequests.filter(request=>request.view==='workspace-task').length,reads.length);
    scenarios.push(`${locale} ${width}px older task preserves ID through ${progresses?'pending to ':''}verified${transient?' and exact retry':''}, with polling stopped after completion`);
    await clean(run);
  }
}
async function archivedTaskObsoleteRead(browser,baseUrl){
  reset();seedArchivedGrant();
  const run=await pageFor(browser,1280);
  const {page}=run;
  await page.goto(`${baseUrl}/home/#task=${archiveTaskId}`);
  await page.locator('#core-task-list').getByText('An existing repository is required').waitFor();
  const gate=detailGate=deferred();
  const requested=page.waitForRequest(request=>request.url().endsWith('/core/tasks/history')&&request.postDataJSON()?.id===archiveTaskId);
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  const stale=(await requested).response();
  await startArchivedGrant(page);
  await page.locator('#core-task-list a[href="https://github.com/fixture/consented/issues/1"]').waitFor();
  gate.release();await (await stale).finished();
  assert.equal(await page.locator('#core-task-list').getByRole('button',{name:/Connect GitHub/}).count(),0);
  exactHistoryStatus=403;
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.locator('#core-task-list').getByText('Could not refresh this task.').waitFor();
  assert.equal(await page.locator('#core-task-list a[href*="/issues/"]').count(),0);
  assert.equal(calls.filter(([,route])=>route==='core/tasks/submit').length,0);
  scenarios.push('en 1280px confirmed grant supersedes a stale detail response and revocation removes the exact result');
  await clean(run);
}

async function archivedTaskAccountSwitch(browser,baseUrl){
  reset();seedArchivedGrant();
  const run=await pageFor(browser,390,'ru');
  const {page}=run;
  const gate=detailGate=deferred();
  const first=page.waitForRequest(request=>request.url().endsWith('/core/tasks/history')&&request.postDataJSON()?.id===archiveTaskId);
  await page.goto(`${baseUrl}/home/?lang=ru#task=${archiveTaskId}`);
  const response=(await first).response();
  account='b';await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.locator('#core-task-list').getByText('Эта задача недоступна в вашей истории.').waitFor();
  gate.release();await (await response).finished();
  assert.equal(await page.locator('#core-task-list').getByText('An existing repository is required').count(),0);
  assert.equal(await page.locator('#workspace-task-action form').count(),0);
  assert.equal(calls.filter(([,route])=>route==='integrations/github/issues/connect'||route==='core/tasks/submit').length,0);
  scenarios.push('ru 390px an in-flight archived result cannot reappear after changing accounts');
  await clean(run);
}

async function grantContinuation(browser,baseUrl) {
  for(const [width,locale] of [[390,'ru'],[1280,'en']]){
    reset();
    tasks[0]={...tasks[0],intent:'Create a GitHub issue in fixture/consented',workflow_kind:'github_issue',github_repo:'fixture/consented',github_connection_required:true};
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#task=${waitingId}`);
    const connect=page.locator('#core-task-list button');
    const action=page.locator('#workspace-task-action');
    await connect.click();
    const field=action.locator('input[type="password"]');
    await field.waitFor();
    assert.equal(await field.evaluate(node=>document.activeElement===node),true);
    await field.fill('unsent token for this task');
    await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
    assert.equal(await field.inputValue(),'unsent token for this task');
    const cancel=action.getByRole('button',{name:locale==='ru'?'Отмена':'Cancel',exact:true});
    await cancel.click();
    assert.equal(await field.count(),0);
    await connect.click();
    assert.equal(await field.inputValue(),'');
    await field.fill('unsent token for this task');
    await page.evaluate(id=>{location.hash='task='+id;},readyId);
    await page.locator('#core-task-list').getByText(/Bring your passport/).waitFor();
    assert.equal(await field.count(),0);
    await page.evaluate(id=>{location.hash='task='+id;},waitingId);
    await connect.click();
    await field.fill('unsent token for this task');
    account='b';await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
    await action.locator('form').waitFor({state:'detached'});
    assert.equal(calls.filter(([,route])=>route==='integrations/github/issues/connect').length,0);
    account='a';await page.reload();
    await connect.click();
    await field.fill('fixture-scope-token');
    await action.locator('button[type="submit"]').click();
    await page.locator('#core-task-list a[href="https://github.com/fixture/consented/issues/1"]').waitFor();
    assert.ok(page.url().endsWith(`#task=${waitingId}`));
    assert.equal(calls.filter(([,route])=>route==='integrations/github/issues/connect').length,1);
    assert.equal(calls.filter(([,route])=>route==='core/tasks/submit').length,0);
    scenarios.push(`${locale} ${width}px visible GitHub continuation, scope cleanup, and authorized fixture resumes the same task`);
    await clean(run);
  }
}

function routeScript(source,marker){
  const start=source.indexOf(marker);
  assert.ok(start>=0,marker);
  return source.slice(start).match(/"""\s*\n([\s\S]*?)\n\s*"""/)[1];
}
async function nativeNavigation(browser,baseUrl){
  const input=process.env.LUCH_IOS_ROUTE_SOURCE;
  if(!input)return;
  const source=fs.readFileSync(input,'utf8');
  const home=routeScript(source,'        return """\n        (() => {\n          const visible')
    .replaceAll('\\(section.rawValue)','overview').replace('\\(guestSignIn)','').replace('\\(focusID)','').replaceAll('\\(fallbackID)','');
  const accountScript=routeScript(source,'static let accountOverviewScript');
  const artifactScript=routeScript(source,'static func artifactAction(').replace('\\(id.uuidString.lowercased())',jobId);
  for(const [width,locale] of [[390,'en'],[390,'ru'],[768,'en'],[768,'ru']]){
    reset();
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#permissions`);
    await visible(page,'[data-page="permissions"]');
    assert.equal(await page.evaluate(home),'ready');
    await page.locator('#core-task-lines').fill('Keep the draft through native navigation');
    await page.evaluate(id=>{location.hash='task='+id;},readyId);
    await visible(page,'#workspace-open-task');
    assert.equal(await page.evaluate(home),'ready');
    assert.equal(await page.locator('#core-task-lines').inputValue(),'Keep the draft through native navigation');
    await page.evaluate(()=>{location.hash='browser';});
    await visible(page,'[data-page="browser"]');
    assert.equal(await page.evaluate(accountScript),'account');
    assert.match(await page.locator('#workspace-account-card [data-credit-balance]').innerText(),/unavailable|недоступен|Подключите/);
    await page.evaluate(id=>{location.hash='task='+id;},readyId);
    await page.locator('#core-task-list').getByText(/Bring your passport/).waitFor();
    const download=page.waitForEvent('download');
    assert.equal(await page.evaluate(artifactScript),true);
    assert.deepEqual(fs.readFileSync(await (await download).path()),file);
    assert.equal(calls.filter(([,route])=>route==='core/tasks/submit'||route==='login/google').length,0);
    scenarios.push(`${locale} ${width}px exact PR37 Home, account and artifact scripts in Chromium`);
    await clean(run);
  }
}

async function integrationSearch(browser,baseUrl){
  reset();
  const run=await pageFor(browser,390,'ru');
  const {page}=run;
  await page.goto(`${baseUrl}/home/?lang=ru#permissions`);
  await page.locator('#setup-open-services').click();
  const dialog=page.locator('.integrations-dialog[open]');
  const search=dialog.locator('input[type="search"]');
  assert.equal(await search.evaluate(node=>document.activeElement===node),true);
  await search.fill('ФАЙЛЫ РЕПОЗИТОРИЯ');
  await dialog.getByRole('button',{name:/GitHub/}).waitFor();
  assert.equal(await dialog.getByRole('button',{name:/Avito/}).count(),0);
  await dialog.getByRole('button',{name:/GitHub/}).click();
  await dialog.getByRole('heading',{name:'GitHub'}).waitFor();
  assert.match(await dialog.innerText(),/доступ ещё не активирован/);
  assert.equal(calls.filter(([method,route])=>method==='POST' && (route.startsWith('integrations')||route.includes('login'))).length,0);
  scenarios.push('Connected-app search opens on the existing directory and preserves the provider’s exact authorization state');
  await clean(run);
}

async function appExamples(browser,baseUrl){
  for(const [width,locale] of [[390,'ru'],[1280,'en']]){
    reset();
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#permissions`);
    const dialog=page.locator('.integrations-dialog[open]');
    await page.locator('.workspace-app-examples summary').press('Enter');
    assert.equal(await page.locator('.workspace-app-examples[open]').count(),1);
    for(const [id,title,state] of [
      ['github','GitHub',/access not yet active|доступ ещё не активирован/],
      ['getcourse','GetCourse',/CORE functions|Функции CORE/],
      ['telegram','Telegram',/LUCH Agent on Telegram|LUCH Agent в Telegram/]
    ]){
      const before=calls.filter(([,route])=>route==='integrations').length;
      const started=Date.now();
      await page.locator(`[data-service-id="${id}"]`).press('Enter');
      await dialog.getByRole('heading',{name:title,exact:true}).waitFor();
      assert.match(await dialog.locator('.integration-detail .integration-state').first().innerText(),state);
      assert.equal(calls.filter(([,route])=>route==='integrations').length-before,1);
      if(id==='telegram')assert.equal(await dialog.getByRole('link',{name:/Open LUCH Agent|Открыть LUCH Agent/}).getAttribute('href'),'https://t.me/LuchAgentBot');
      catalogWitness.push({locale,width,service:id,activationSteps:1,directoryReads:1,fixtureWallMs:Date.now()-started});
      if(r5Only&&locale==='ru'&&id==='getcourse')await page.screenshot({path:path.join(output,'app-shortcut-ru-390.png')});
      await dialog.locator('.integration-close').click();
      await dialog.waitFor({state:'hidden'});
    }
    const input=page.locator('#setup-service-query');
    await input.fill('Mail.ru');
    await input.press('Enter');
    await dialog.getByText(locale==='ru'?'Ничего не найдено.':'No matches.').waitFor();
    assert.equal(calls.filter(([method])=>method==='POST').filter(([,route])=>route.startsWith('integrations')||route.includes('login')||route.endsWith('/submit')).length,0);
    scenarios.push(`${locale} ${width}px keyboard shortcuts open actual app status in one action and an unavailable provider stays absent`);
    await clean(run);
  }
}

async function filesWithOldCatalogue(browser,baseUrl){
  for(const [width,locale,listStatus] of [[390,'ru',503],[1280,'en',200]]){
    reset();
    coreCatalogue={...core.catalog,tools:[{name:'device_list',available:true}]};
    fileListStatus=listStatus;
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#files`);
    const lookup=page.locator('#workspace-file-lookup'), refresh=page.locator('#workspace-files-refresh');
    await lookup.locator('summary').waitFor();
    const download=page.waitForEvent('download');
    if(listStatus===200)await page.locator('#workspace-files-list [data-core-artifact-check]').click();
    else{
      await page.locator('#workspace-files-status').filter({hasText:/Можно проверить файл/}).waitFor();
      await lookup.locator('summary').click();
      await page.screenshot({path:path.join(output,'files-lookup-ru-390.png'),fullPage:true});
      await lookup.locator('#home-core-artifact-id').fill(jobId);
      await lookup.locator('#home-core-artifact-download').click();
    }
    assert.deepEqual(fs.readFileSync(await (await download).path()),file);
    fileListStatus=403;
    await refresh.click();
    await lookup.waitFor({state:'hidden'});
    assert.match(await page.locator('#workspace-files-status').innerText(),/could not be verified|Не удалось подтвердить/);
    assert.equal(await page.locator('#workspace-files-list').isVisible(),false);
    assert.equal(calls.filter(([,route])=>route==='core/native-jobs').length,2);
    scenarios.push(`${locale} ${width}px linked Files works with an old tool catalogue and clears on explicit denial`);
    await clean(run);
  }
}

async function fileCoreAccountChange(browser,baseUrl){
  for(const [width,locale,changes] of [[390,'ru',true],[1280,'en',false]]){
    reset();coreAccount='fixture-core-a';
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#files`);
    const check=page.locator('#workspace-files-list [data-core-artifact-check]');
    await check.waitFor();
    const downloads=[];
    page.on('download',download=>downloads.push(download));
    const gate=fileGate={...deferred(),started:deferred()};
    await check.click();await gate.started.wait;
    if(changes)coreAccount='fixture-core-b';
    const recheck=page.waitForResponse(response=>response.url().endsWith('/api/core')&&response.ok());
    await page.evaluate(()=>document.getElementById('core-settings-panel').dispatchEvent(new Event('luch-connection-change')));
    await recheck;
    if(changes){
      await page.waitForFunction(()=>document.querySelector('[data-connection-account]').textContent==='fixture-core-b');
      gate.release();
      await check.waitFor();
      assert.equal(downloads.length,0);
    }else{
      const completed=page.waitForEvent('download');
      gate.release();assert.deepEqual(fs.readFileSync(await (await completed).path()),file);
    }
    if(changes){
      const completed=page.waitForEvent('download');
      await check.click();
      assert.deepEqual(fs.readFileSync(await (await completed).path()),file);
      assert.equal(downloads.length,1);
    }
    scenarios.push(`${locale} ${width}px an in-flight file download ${changes?'is retired on a Core account change in the same Home login':'completes across a same-account status refresh'}`);
    await clean(run);
  }
}

async function accountCreditStatus(browser,baseUrl){
  reset();
  const run=await pageFor(browser,390,'ru');
  const {page}=run;
  await page.goto(`${baseUrl}/home/?lang=ru#permissions`);
  const credits=page.locator('[data-page="permissions"] [data-credit-balance]');
  const refresh=page.locator('[data-page="permissions"] [data-credit-refresh]');
  const agentLink=page.locator('[data-page="permissions"] [data-credit-agent]');
  await credits.filter({hasText:/Баланс недоступен в Home/}).waitFor();
  assert.equal(await credits.getAttribute('data-credit-status'),'personal_sign_in_required');
  assert.equal(await agentLink.getAttribute('href'),'/home/telegram/oauth/agent/app/?lang=ru');
  assert.equal(await agentLink.isVisible(),true);
  creditReply={status:200,body:{ok:true,spent_microusd:2876544,remaining_microusd:123456,allowance_microusd:3000000,microusd_per_credit:10000,checkout_status:'unavailable'}};
  await refresh.click();
  await credits.filter({hasText:/12,3456 \/ 300/}).waitFor();
  assert.equal(await credits.getAttribute('data-credit-status'),'available');
  assert.equal(await agentLink.isVisible(),false);
  creditReply={status:503,body:{ok:false}};
  await refresh.click();
  await credits.filter({hasText:/Не удалось обновить баланс/}).waitFor();
  assert.match(await credits.innerText(),/12,3456 \/ 300.*Проверено:/);
  assert.equal(await credits.getAttribute('data-credit-status'),'http_503');
  creditReply={status:200,body:{ok:true,spent_microusd:1,remaining_microusd:2999999,allowance_microusd:3000000,microusd_per_credit:10000}};
  const gate=creditGate={...deferred(),started:deferred()};
  await refresh.click();await gate.started.wait;
  account='b';
  creditReply={status:403,body:{ok:false,error:'account_mismatch'}};
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await credits.filter({hasText:/нужен один аккаунт LUCH/}).waitFor();
  assert.equal(await credits.getAttribute('data-credit-status'),'account_mismatch');
  const old=page.waitForResponse(response=>response.url().endsWith('/home-browser/credits')&&response.status()===200);
  gate.release();await old;
  assert.doesNotMatch(await credits.innerText(),/12,3456|299,9999/);
  assert.equal(await agentLink.isVisible(),true);
  assert.deepEqual([...new Set(calls.filter(([,route])=>route==='credits').map(([method])=>method))],['POST']);
  scenarios.push('Home credits show the verified amount, retain checked time on transient failure, and clear after an account switch');
  await clean(run);
}

async function exactResult404(browser,baseUrl){
  for(const [width,locale,kind] of [[1280,'en','transport'],[390,'ru','scoped'],[390,'ru','unknown']]){
    reset();chats=seedRoutes();chatWaits=kind!=='unknown';loseChatReceipt=kind==='unknown';
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.clock.install();
    await page.goto(`${baseUrl}/home/?lang=${locale}#chat=${routeA}`);
    await resolvedChat(page,locale,'device-one');
    const history=page.locator('#account-chat-history');
    const notice=page.locator('#account-chat-state');
    const recover=history.getByRole('button',{name:locale==='ru'?'Получить ответ':'Read result',exact:true});
    const resultPath=/\/home\/api\/core\/chats\/result$/;
    const reads=[];
    page.on('request',request=>{if(resultPath.test(request.url()))reads.push(request.postDataJSON().id);});
    let proxy404=kind==='transport';
    if(proxy404)await page.route(resultPath,route=>proxy404
      ?route.fulfill({status:404,contentType:'text/html',body:'<p>Route unavailable</p>'}):route.continue());
    if(kind==='unknown')await page.route(/\/home\/api\/core\/chats$/,route=>route.fulfill({json:{jobs:seedRoutes()}}),{times:1});
    await page.locator('#account-chat-message').fill('Keep the original message');
    await page.locator('#account-chat-send').click();
    await history.getByText('Keep the original message',{exact:false}).waitFor();
    const id=chatRequests[0].id;
    if(kind==='transport'){
      for(let index=0;index<6;index++){
        const reply=page.waitForResponse(response=>resultPath.test(response.url())&&response.status()===404);
        await page.clock.fastForward(index===0?1100:3200);
        await reply;
        await notice.filter({hasText:'Could not read the saved reply.'}).waitFor();
        await history.getByText('Keep the original message',{exact:false}).waitFor();
      }
      await page.clock.fastForward(25000);
      assert.deepEqual(reads,Array(6).fill(id));
      proxy404=false;chatWaits=false;
      await recover.click();
      await history.getByText('Verified chat receipt',{exact:true}).waitFor();
      assert.deepEqual(reads,Array(7).fill(id));
    }else{
      chats=chats.filter(job=>job.id!==id);
      await recover.click();
      await notice.filter({hasText:'Это сохранённое сообщение недоступно.'}).waitFor();
      await page.clock.fastForward(8000);
      assert.equal(await history.getByText('Keep the original message',{exact:false}).count(),kind==='unknown'?1:0);
      assert.equal(await history.getByText('Device one saved reply',{exact:true}).count(),1);
      assert.deepEqual(reads,[id]);
    }
    assert.equal(chatRequests.length,1);
    scenarios.push(`${locale} ${width}px result 404 (${kind}) separates a gateway miss from an account-scoped absence without resending`);
    await clean(run);
  }
}

async function linkedFileLookup(browser,baseUrl){
  for(const [width,locale,allowed] of [[1280,'en',true],[390,'ru',false]]){
    reset();fileListStatus=503;fileReadStatus=allowed?200:403;
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#files=${jobId.toUpperCase()}`);
    const form=page.locator('#workspace-file-lookup #home-core-artifact');
    const id=form.locator('input');
    await id.waitFor();
    assert.equal(await id.inputValue(),jobId);
    assert.equal(calls.filter(([,route])=>route==='core/native-jobs'||route.startsWith('core/artifacts/')).length,0);
    if(allowed){
      const received=page.waitForEvent('download');
      await form.locator('button[type="submit"]').click();
      assert.deepEqual(fs.readFileSync(await (await received).path()),file);
      await page.evaluate(()=>{location.hash='files=invalid-file-id';});
      await page.waitForFunction(()=>document.querySelector('#home-core-artifact-id').value==='');
    }else{
      const downloads=[];
      page.on('download',download=>downloads.push(download));
      await form.locator('button[type="submit"]').click();
      await form.waitFor({state:'hidden'});
      assert.equal(downloads.length,0);
    }
    assert.deepEqual(calls.filter(([,route])=>route.startsWith('core/artifacts/')),[['GET',`core/artifacts/${jobId}`]]);
    scenarios.push(`${locale} ${width}px exact file URL opens the original lookup, requires an explicit download and ${allowed?'verifies the returned bytes':'honors current access denial'}`);
    await clean(run);
  }
}

async function creditsOnRestoredPage(browser,baseUrl){
  reset();
  const run=await pageFor(browser,390,'ru');
  const {page}=run;
  await page.goto(`${baseUrl}/home/?lang=ru#permissions`);
  const balance=page.locator('[data-page="permissions"] [data-credit-balance]');
  await balance.and(page.locator('[data-credit-status="personal_sign_in_required"]')).waitFor();
  creditReply={status:200,body:{ok:true,spent_microusd:2800000,remaining_microusd:200000,allowance_microusd:3000000,microusd_per_credit:10000}};
  const returned=()=>page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
  await returned();
  await balance.filter({hasText:'20 / 300'}).waitFor();
  account='b';
  creditReply={status:403,body:{ok:false,error:'account_mismatch'}};
  await returned();
  await balance.and(page.locator('[data-credit-status="account_mismatch"]')).waitFor();
  assert.doesNotMatch(await balance.innerText(),/20 \/ 300/);
  assert.equal(calls.filter(([,route])=>route==='credits').length,3);
  assert.equal(calls.filter(([,route])=>route.startsWith('login')).length,0);
  scenarios.push('Restoring Home from the Web Agent checks credits again and clears the previous account amount');
  await clean(run);
}

function seedGithubApp(){
  const repos=['alpha','beta','gamma'].map((name,index)=>({repo:`fixture/${name}`,repo_id:index+1,installation_id:1,private:false}));
  githubApp={repos,chosen:[repos[0]],revision:1,inventory:[],saves:[],gate:null,fails:false};
}

async function githubAppJourney(browser,baseUrl){
  for(const [width,locale,linked] of [[390,'ru',true],[1280,'en',true],[390,'ru',false]]){
    reset();seedGithubApp();
    if(!linked)account='b';
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    await page.goto(`${baseUrl}/home/?lang=${locale}#permissions`);
    await page.locator('#setup-open-services').click();
    const dialog=page.locator('.integrations-dialog[open]');
    await dialog.getByRole('button',{name:/GitHub/}).click();
    await dialog.getByRole('heading',{name:'GitHub',exact:true}).waitFor();
    if(!linked){
      await dialog.getByRole('button',{name:'Подключить GitHub',exact:true}).waitFor();
      assert.equal(await dialog.getByText(/fixture\//).count(),0);
      assert.equal(await dialog.getByRole('link',{name:'Выбрать доступ в GitHub'}).getAttribute('href'),
        'https://github.com/apps/luch-one/installations/new');
      assert.equal(calls.filter(([method])=>method==='POST').filter(([,route])=>route.startsWith('integrations')||route.includes('login')).length,0);
      scenarios.push('RU phone independent-account fixture shows GitHub App access entry without an invented grant or task');
      await clean(run);
      continue;
    }

    await dialog.getByRole('button',{name:/Select repositories in LUCH|Выбрать репозитории в LUCH/}).click();
    await dialog.getByRole('button',{name:'fixture-organization',exact:true}).click();
    const alpha=dialog.getByRole('checkbox',{name:'fixture/alpha',exact:true});
    const beta=dialog.getByRole('checkbox',{name:'fixture/beta',exact:true});
    await alpha.uncheck();await beta.check();
    const save=dialog.getByRole('button',{name:/Save selection|Сохранить выбор/});
    const back=dialog.getByRole('button',{name:/Accounts and organizations|Аккаунты и организации/});
    const next=dialog.getByRole('button',{name:/^Next$|^Далее$/});
    const gate=githubApp.gate={...deferred(),started:deferred()};
    githubApp.fails=true;
    await save.click();await gate.started.wait;
    for(const control of [alpha,beta,back,next,save])assert.equal(await control.isDisabled(),true);
    for(const control of [alpha,beta,back,next,save])await control.evaluate(node=>node.click());
    assert.equal(await beta.isChecked(),true);
    assert.deepEqual(githubApp.inventory,[{installation:null,page:1},{installation:1,page:1}]);
    assert.equal(githubApp.saves.length,1);
    gate.release();
    await dialog.getByText(/Could not save your selection|Не удалось сохранить выбор/, {exact:false}).waitFor();
    assert.equal(await beta.isChecked(),true);
    assert.deepEqual(githubApp.chosen.map(repo=>repo.repo),['fixture/alpha']);
    await next.click();
    await dialog.getByRole('checkbox',{name:'fixture/gamma'}).waitFor();
    assert.deepEqual(githubApp.inventory.at(-1),{installation:1,page:2});
    githubApp.fails=false;
    await save.click();
    await dialog.getByText(locale==='ru'?/Пример запроса:.*fixture\/beta/:/Example request:.*fixture\/beta/).waitFor();
    assert.deepEqual(githubApp.saves.map(x=>x.repositories),Array(2).fill([{installation_id:1,repo_id:2}]));
    assert.equal(await dialog.getByRole('link',{name:/Open Telegram|Открыть Telegram/}).getAttribute('href'),'https://t.me/LuchAgentBot');
    assert.equal(calls.filter(([,route])=>route.includes('login')||route.startsWith('inbox/')||route.endsWith('/submit')).length,0);
    if(locale==='ru')await page.screenshot({path:path.join(output,'github-selected-ru-390.png')});
    scenarios.push(`${locale} ${width}px pending GitHub save holds controls, preserves the draft on rejection and shows the verified selection for Telegram`);
    await clean(run);
  }
}

async function fileLinkReconnect(browser,baseUrl){
  for(const [width,locale] of [[1280,'en'],[390,'ru']]){
    reset();coreAccount='fixture-core-a';
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    const exact=`/home/api/core/artifacts/${jobId}`;
    const reads=()=>calls.filter(([,route])=>route.startsWith('core/artifacts/'));
    const downloads=[];
    page.on('download',download=>downloads.push(download));
    await page.goto(`${baseUrl}/home/?lang=${locale}#files=${jobId}`);
    const form=page.locator('#workspace-file-lookup #home-core-artifact');
    const input=form.locator('input');
    const submit=form.locator('button[type="submit"]');
    const offered=()=>page.waitForFunction(id=>{
      const input=document.getElementById('home-core-artifact-id');
      return input.value===id && !input.form.hidden && !input.form.querySelector('button').disabled;
    },jobId);
    const refresh=async()=>{
      const result=page.waitForResponse(response=>response.url().endsWith('/api/core')&&response.ok());
      await page.locator('#core-settings-panel').dispatchEvent('luch-connection-change');
      await result;
    };
    await offered();
    assert.equal(reads().length,0);

    fileReadStatus=403;
    await submit.click();
    await form.waitFor({state:'hidden'});
    assert.equal(await input.inputValue(),'');
    assert.equal(reads().length,1);
    await refresh();
    await offered();
    assert.equal(reads().length,1);

    const gate=fileGate={...deferred(),started:deferred()};
    fileReadStatus=200;
    await submit.click();await gate.started.wait;
    const cancelled=page.waitForEvent('requestfailed',{predicate:request=>request.url().endsWith(exact)});
    coreAccount='fixture-core-b';fileReadStatus=403;
    await refresh();
    await cancelled;
    gate.release();
    await offered();
    assert.equal(downloads.length,0);
    assert.equal(reads().length,2);
    assert.ok(page.url().endsWith(`#files=${jobId}`));

    await submit.click();
    await form.waitFor({state:'hidden'});
    assert.equal(downloads.length,0);
    assert.equal(reads().length,3);

    coreAccount='fixture-core-a';fileReadStatus=200;
    await refresh();
    await offered();
    assert.equal(reads().length,3);
    const accepted=page.waitForEvent('download');
    await submit.click();
    assert.deepEqual(fs.readFileSync(await (await accepted).path()),file);
    assert.deepEqual(reads(),Array(4).fill(['GET',`core/artifacts/${jobId}`]));
    assert.equal(calls.filter(([,route])=>route==='core/native-jobs'||route.startsWith('login')).length,0);
    scenarios.push(`${locale} ${width}px the same Files URL recovers after denial and account change, aborts the old download, and reads only on explicit action`);
    await clean(run);
  }
}

async function voiceAcrossHomeNavigation(browser,baseUrl){
  for(const [width,locale] of [[1280,'en'],[390,'ru']]){
    reset();chats=seedRoutes();
    const run=await pageFor(browser,width,locale);
    const {page,context}=run;
    await context.addInitScript(()=>{
      window.fixtureVoice=[];
      window.webkit={messageHandlers:{luchVoice:{postMessage:value=>window.fixtureVoice.push(value)}}};
    });
    await page.goto(`${baseUrl}/home/?lang=${locale}#chat=${routeA}`);
    await resolvedChat(page,locale,'device-one');
    const input=page.locator('#account-chat-message');
    const record=page.locator('#account-chat-message-voice');
    await input.fill('Original draft');
    await record.click();
    const original=await page.evaluate(()=>window.fixtureVoice[0]);
    assert.equal(original.action,'start');assert.equal(original.lang,locale==='ru'?'ru-RU':'en-US');
    await page.evaluate(id=>{location.hash='files='+id},jobId);
    await page.locator('#workspace-file-lookup #home-core-artifact').waitFor();
    await page.waitForFunction(()=>window.fixtureVoice.some(x=>x.action==='cancel'));
    await page.evaluate(id=>{location.hash='chat='+id},routeA);
    await input.waitFor();
    await page.evaluate(id=>window.LUCHVoice.receive(id,'result','Stale speech'),original.id);
    assert.equal(await input.inputValue(),'Original draft');
    assert.equal(await record.getAttribute('aria-pressed'),'false');
    await record.click();
    const fresh=await page.evaluate(()=>window.fixtureVoice.at(-1));
    await page.evaluate(id=>{
      document.getElementById('account-chat-message').setSelectionRange(14,14);
      window.LUCHVoice.receive(id,'result','fresh speech');
    },fresh.id);
    assert.equal(await input.inputValue(),'Original draft fresh speech');
    assert.deepEqual(await page.evaluate(()=>window.fixtureVoice.map(x=>[x.action,x.id])),
      [['start',original.id],['cancel',original.id],['start',fresh.id]]);
    assert.equal(calls.filter(([,route])=>route.startsWith('core/artifacts/')||route.endsWith('/send')).length,0);
    scenarios.push(`${locale} ${width}px the owner voice delta composes with the real Home Files route and preserves the editable chat draft`);
    await clean(run);
  }
}

async function githubAppShortcut(browser,baseUrl){
  reset();seedGithubApp();
  const run=await pageFor(browser,1280);
  const {page}=run;
  await page.goto(`${baseUrl}/home/#permissions`);
  await page.locator('.workspace-app-examples summary').press('Enter');
  await page.locator('[data-service-id="github"]').press('Enter');
  const dialog=page.locator('.integrations-dialog[open]');
  await dialog.getByRole('heading',{name:'GitHub repositories',exact:true}).waitFor();
  await dialog.getByText(/Example request:.*fixture\/alpha/).waitFor();
  assert.equal(await dialog.getByRole('link',{name:'Open Telegram'}).getAttribute('href'),'https://t.me/LuchAgentBot');
  assert.equal(calls.filter(([,route])=>route==='integrations').length,1);
  assert.equal(calls.filter(([,route])=>route.startsWith('login')||route.startsWith('inbox/')||route.startsWith('integrations/github/')).length,0);
  scenarios.push('The GitHub shortcut is compatible with the exact PR35 owner overlay and displays its saved-repository example');
  await clean(run);
}

async function creditsRetryAndZero(browser,baseUrl){
  reset();coreAccount='fixture-core-a';
  creditReply={status:503,body:{error:'credits_unavailable'}};
  const gate=creditGate={...deferred(),started:deferred()};
  const run=await pageFor(browser,1280);
  const {page}=run;
  const area=page.locator('[data-page="permissions"]');
  const balance=area.locator('[data-credit-balance]');
  const creditCalls=()=>calls.filter(([,route])=>route==='credits');
  await page.goto(baseUrl+'/home/?lang=en#permissions');
  await gate.started.wait;
  assert.equal(await balance.getAttribute('data-credit-status'),'checking');
  creditReply={status:200,body:{ok:true,microusd_per_credit:10000,spent_microusd:3000000,
    allowance_microusd:3000000,remaining_microusd:0,checkout_status:'unavailable'}};
  gate.release();
  await area.locator('[data-credit-status="available"]').waitFor();
  assert.match(await balance.innerText(),/LUCH Credits remaining: 0 \/ 300/);
  assert.deepEqual(creditCalls(),[['POST','credits'],['POST','credits']]);

  creditReply={status:401,body:{error:'personal_sign_in_required'}};
  await area.locator('[data-credit-refresh]').click();
  await area.locator('[data-credit-status="personal_sign_in_required"]').waitFor();
  assert.match(await balance.innerText(),/Balance unavailable in Home/);
  assert.doesNotMatch(await balance.innerText(),/0 \/ 300/);
  await area.locator('[data-credit-agent]').waitFor();
  await page.waitForTimeout(425);
  assert.equal(creditCalls().length,3);
  assert.equal(calls.filter(([,route])=>route.startsWith('login')||route.endsWith('/submit')).length,0);
  scenarios.push('en 1280px one same-account credit retry recovers an exact zero, and an authorization failure clears the amount without retrying');
  await clean(run);
}

async function creditsRetryAccountFence(browser,baseUrl){
  reset();coreAccount='fixture-core-a';
  creditReply={status:503,body:{error:'credits_unavailable'}};
  const gate=creditGate={...deferred(),started:deferred()};
  const run=await pageFor(browser,390,'ru');
  const {page}=run;
  await page.goto(baseUrl+'/home/?lang=ru#permissions');
  await gate.started.wait;
  const failed=page.waitForResponse(response=>response.url().endsWith('/credits')&&response.status()===503);
  gate.release();
  await failed;
  coreAccount='fixture-core-b';
  creditReply={status:200,body:{ok:true,microusd_per_credit:10000,spent_microusd:2258399,
    allowance_microusd:3000000,remaining_microusd:741601}};
  await page.locator('#core-settings-panel').dispatchEvent('luch-connection-change');
  const balance=page.locator('[data-page="permissions"] [data-credit-status="available"]');
  await balance.waitFor();
  assert.match(await balance.innerText(),/74,1601 \/ 300/);
  await page.waitForTimeout(425);
  assert.equal(calls.filter(([,route])=>route==='credits').length,2);
  scenarios.push('ru 390px changing the linked Core account retires the obsolete credit retry and formats the verified current balance');
  await clean(run);
}

async function discoverOriginalFile(browser,baseUrl){
  for(const [width,locale] of [[1280,'en'],[390,'ru']]){
    reset();fileListStatus=503;
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    const lookup=page.locator('#workspace-file-lookup');
    const status=page.locator('#workspace-files-status');
    const list=page.locator('#workspace-files-list');
    const artifactReads=()=>calls.filter(([,route])=>route.startsWith('core/artifacts/'));
    await page.goto(baseUrl+'/home/?lang='+locale+'#files');
    await status.getByText(locale==='ru'?/по известному ID/:/check a known task ID/).waitFor();
    assert.equal(await lookup.getAttribute('open'),'');
    assert.equal(await lookup.locator('#home-core-artifact-id').inputValue(),'');
    assert.equal(artifactReads().length,0);

    fileListStatus=200;
    await page.locator('#workspace-files-refresh').click();
    const exact=list.getByRole('link',{name:(locale==='ru'?'Открыть задачу с файлом ':'Open file task ')+jobId});
    await exact.waitFor();
    assert.equal(await exact.getAttribute('href'),'#files='+jobId);
    await exact.click();
    await page.waitForURL(url=>url.hash==='#files='+jobId);
    const input=lookup.locator('#home-core-artifact-id');
    await page.waitForFunction(id=>document.getElementById('home-core-artifact-id').value===id,jobId);
    assert.equal(await input.inputValue(),jobId);
    assert.equal(artifactReads().length,0);
    if(r6Only&&locale==='ru')await page.screenshot({path:path.join(output,'files-original-id-ru-390.png')});
    const downloaded=page.waitForEvent('download');
    await lookup.locator('#home-core-artifact-download').click();
    assert.deepEqual(fs.readFileSync(await (await downloaded).path()),file);
    assert.deepEqual(artifactReads(),[['GET','core/artifacts/'+jobId]]);

    fileListStatus=403;
    await page.locator('#workspace-files-refresh').click();
    await list.waitFor({state:'hidden'});
    await lookup.waitFor({state:'hidden'});
    assert.equal(await input.inputValue(),'');
    assert.equal(artifactReads().length,1);
    scenarios.push(locale+' '+width+'px Files recovers its authorized list, opens the original ID without a file fetch, and downloads only on explicit request');
    await clean(run);
  }
}

async function originalTaskPermalink(browser,baseUrl){
  for(const [width,locale,surface,label] of [[1280,'en','agent_web','Web Agent'],[390,'ru','extension','Расширение']]){
    reset();pagedHistory=true;
    tasks.unshift({id:jobId,intent:'Read the project brief',result:'Saved result from the original task',state:'VERIFIED',
      surface,created:1796780260});
    const run=await pageFor(browser,width,locale);
    const {page}=run;
    const permanent=baseUrl+'/home/?lang='+locale+'#task='+jobId;
    await page.goto(baseUrl+'/home/?lang='+locale+'&entry=history#task='+jobId);
    const detail=page.locator('#core-task-list');
    const link=detail.getByRole('link',{name:jobId,exact:true});
    await link.waitFor();
    assert.equal(await link.getAttribute('href'),permanent);
    assert.match(await page.locator('#workspace-result-meta').innerText(),new RegExp(label));
    assert.match(await detail.innerText(),/Saved result from the original task/);
    assert.ok(historyRequests.some(request=>request.view==='workspace-task'&&request.id===jobId));

    account='b';
    await page.goto(permanent);
    await detail.getByText(locale==='ru'?'Эта задача недоступна в вашей истории.':'This task is unavailable in your history.').waitFor();
    assert.equal(await link.count(),0);
    assert.doesNotMatch(await detail.innerText(),/Saved result from the original task/);
    assert.equal(calls.filter(([,route])=>route.endsWith('/submit')||route.endsWith('/send')).length,0);
    scenarios.push(locale+' '+width+'px the original '+surface+' history link keeps its ID and source and is unavailable to another account');
    await clean(run);
  }
}

async function voiceLabelsInHome(browser,baseUrl){
  for(const [width,locale] of [[1280,'en'],[390,'ru']]){
    reset();chats=seedRoutes();agentEnabled=true;
    const run=await pageFor(browser,width,locale);
    const {page,context}=run;
    await context.addInitScript(()=>{
      window.fixtureVoice=[];
      window.webkit={messageHandlers:{luchVoice:{postMessage:value=>window.fixtureVoice.push(value)}}};
    });
    const labels=locale==='ru'?['Записать голос','Остановить запись','Распознавание речи']:
      ['Record voice','Stop recording','Recognizing speech'];
    const tail=()=>page.evaluate(()=>window.fixtureVoice.at(-1));
    const confirmLabel=async(button,label)=>{
      assert.equal(await button.getAttribute('aria-label'),label);
      assert.equal(await button.getAttribute('title'),label);
    };
    const stop=async(button)=>{
      await confirmLabel(button,labels[0]);
      await button.click();
      const start=await tail();
      assert.equal(start.action,'start');
      assert.equal(start.lang,locale==='ru'?'ru-RU':'en-US');
      await confirmLabel(button,labels[1]);
      assert.equal(await page.getByRole('button',{name:labels[1],exact:true}).count(),1);
      await button.click();
      assert.deepEqual(await tail(),{action:'stop',id:start.id});
      await confirmLabel(button,labels[2]);
      assert.equal(await button.getAttribute('aria-disabled'),'true');
      return start.id;
    };

    await page.goto(baseUrl+'/home/?lang='+locale+'#chat='+routeA);
    await resolvedChat(page,locale,'device-one');
    const accountVoice=page.locator('#account-chat-message-voice');
    const accountInput=page.locator('#account-chat-message');
    await accountInput.fill('An existing draft');
    const first=await stop(accountVoice);
    await page.evaluate(id=>window.LUCHVoice.receive(id,'result','dictated text'),first);
    assert.equal(await accountInput.inputValue(),'An existing draft dictated text');
    await confirmLabel(accountVoice,labels[0]);
    assert.equal(await accountVoice.getAttribute('aria-disabled'),null);
    const cancelled=await stop(accountVoice);
    await page.evaluate(id=>{location.hash='files='+id},jobId);
    await page.waitForFunction(id=>window.fixtureVoice.some(x=>x.action==='cancel'&&x.id===id),cancelled);
    await page.evaluate(id=>{location.hash='chat='+id},routeA);
    await accountInput.waitFor();
    await page.evaluate(id=>window.LUCHVoice.receive(id,'result','obsolete speech'),cancelled);
    assert.equal(await accountInput.inputValue(),'An existing draft dictated text');
    await confirmLabel(accountVoice,labels[0]);

    await page.evaluate(()=>{location.hash='assistants'});
    const agentVoice=page.locator('#agent-input-voice');
    await agentVoice.waitFor();
    await page.waitForFunction(()=>!document.getElementById('agent-input-voice').disabled);
    const active=await stop(agentVoice);
    await page.evaluate(id=>window.LUCHVoice.receive(id,'error','Fixture recognition error'),active);
    await confirmLabel(agentVoice,labels[0]);
    assert.equal(await agentVoice.getAttribute('aria-disabled'),null);
    assert.equal(await agentVoice.getAttribute('aria-pressed'),'false');
    assert.equal(calls.filter(([,route])=>route.endsWith('/send')||route.startsWith('core/artifacts/')).length,0);
    scenarios.push(locale+' '+width+'px both Home composers expose the correct voice state and route changes cancel pending recognition');
    await clean(run);
  }
}

(async () => {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const baseUrl = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({executablePath:process.env.LUCH_CHROMIUM || '/usr/bin/chromium', args:['--no-sandbox']});
  try {
    if(allCases||r4Only){
      await exactResult404(browser,baseUrl);
      await linkedFileLookup(browser,baseUrl);
      await creditsOnRestoredPage(browser,baseUrl);
      if(githubAppPanel)await githubAppJourney(browser,baseUrl);
    }
    if(allCases||r5Only){
      await fileLinkReconnect(browser,baseUrl);
      await appExamples(browser,baseUrl);
      if(voiceAsset)await voiceAcrossHomeNavigation(browser,baseUrl);
      if(githubAppPanel&&r5Only)await githubAppShortcut(browser,baseUrl);
    }
    if(allCases||r6Only){
      await creditsRetryAndZero(browser,baseUrl);
      await creditsRetryAccountFence(browser,baseUrl);
      await discoverOriginalFile(browser,baseUrl);
      await originalTaskPermalink(browser,baseUrl);
      if(voiceAsset)await voiceLabelsInHome(browser,baseUrl);
    }
    if(allCases){
      await savedConversationDestination(browser,baseUrl);
      await savedConversationRevoke(browser,baseUrl);
      await ambiguousChatReceipt(browser,baseUrl);
      await delayedConversationReceipts(browser,baseUrl);
      await delayedConversationAuthorization(browser,baseUrl);
      await boundedConversationReads(browser,baseUrl);
      await archivedTaskContinuation(browser,baseUrl);
      await archivedTaskObsoleteRead(browser,baseUrl);
      await archivedTaskAccountSwitch(browser,baseUrl);
      await layouts(browser,baseUrl,'chromium');
      await tasksAndFiles(browser,baseUrl);
      await pagedTasks(browser,baseUrl);
      await connectedChats(browser,baseUrl);
      await grantContinuation(browser,baseUrl);
      await nativeNavigation(browser,baseUrl);
      await integrationSearch(browser,baseUrl);
      await filesWithOldCatalogue(browser,baseUrl);
      await fileCoreAccountChange(browser,baseUrl);
      await accountCreditStatus(browser,baseUrl);
      await benchmark(browser,baseUrl);
    }
  } finally { await browser.close(); }
  if (allCases && fs.existsSync(webkit.executablePath())) {
    const browser = await webkit.launch();
    try { await layouts(browser,baseUrl,'webkit'); } finally { await browser.close(); }
  }
  fs.writeFileSync(path.join(output,'home-workspace-qa.json'),JSON.stringify({scenarios,samples,catalogWitness},null,2)+'\n');
  console.log(`${scenarios.length} scenarios passed; ${samples.length} timing samples`);
})().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>server.close());
