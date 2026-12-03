import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { setImmediate } from 'node:timers/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../extension/panel-chat.js', import.meta.url), 'utf8');

class Element {
  children = [];

  append(...children) {
    for (const child of children) child.parent = this;
    this.children.push(...children);
  }

  after(...children) {
    for (const child of children) child.parent = this.parent;
    this.parent.children.splice(this.parent.children.indexOf(this) + 1, 0, ...children);
  }

  querySelectorAll(selector) {
    assert.equal(selector, '.bubble');
    return this.children.filter(child => child.className?.startsWith('bubble '));
  }

  remove() {
    this.parent.children = this.parent.children.filter(child => child !== this);
  }

  addEventListener() {}
}

function fixture({ paginated = false, hasHistoryButton = true, oldChatError = false, artifactReadback = false } = {}) {
  const elements = new Map();
  const storage = { luch_agent_session: 'account-a-session' };
  const calls = [];
  const historyRequests = [];
  const chatRequests = [];
  const artifactRequests = [];
  const downloads = [];
  const blobs = new Map();
  const pendingRequests = new Map();
  const windowListeners = new Map();
  let olderResponse = 'normal';
  let pendingEncode;
  let uuid = 0;
  const element = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  if (hasHistoryButton) element('messages').append(element('history-older'));
  const context = vm.createContext({
    chrome: {
      storage: { local: {
        get: async keys => Object.fromEntries(keys.map(key => [key, storage[key]])),
        set: async values => Object.assign(storage, values),
        remove: async keys => {
          for (const key of [keys].flat()) delete storage[key];
        },
      } },
      tabs: { create: async () => ({}) },
    },
    document: {
      body: new Element(),
      getElementById: id => id === 'history-older' && !hasHistoryButton ? null : element(id),
      createElement: tag => {
        const node = new Element();
        if (tag === 'a') node.click = () => downloads.push({name: node.download, blob: blobs.get(node.href)});
        return node;
      },
      createTextNode: textContent => ({ textContent }),
      querySelectorAll: () => [],
    },
    location: { protocol: 'chrome-extension:' },
    localStorage: { getItem: () => null },
    crypto: { randomUUID: () => `00000000-0000-0000-0000-${String(++uuid).padStart(12, '0')}` },
    atob,
    Blob,
    URL: {
      createObjectURL(blob) { const url = `blob:fixture/${blobs.size}`; blobs.set(url,blob); return url; },
      revokeObjectURL(url) { blobs.delete(url); },
    },
    setTimeout,
    FileReader: class {
      readAsDataURL() {
        this.result = 'data:text/plain;base64,QQ==';
        (pendingEncode || Promise.resolve()).then(() => this.onload());
      }
    },
    window: { addEventListener(name, listener) { windowListeners.set(name, listener); } },
    fetch: async (url, options) => {
      const op = new URL(url).pathname.split('/agent/')[1];
      const token = options.headers.Authorization?.slice(7);
      calls.push({ op, token });
      const body = JSON.parse(options.body);
      if (op === 'history') historyRequests.push({ token, body });
      if (op === 'chat') chatRequests.push({ token, body });
      if (op === 'artifact') artifactRequests.push({ token, body });
      const pending = pendingRequests.get(`${token}:${op}`);
      if (pending) await pending;
      const account = token === 'account-a-session' ? 'A' : 'B';
      const replies = {
        status: { remaining: account === 'A' ? 2000000 : 1000000, artifact_readback: artifactReadback },
        history: { tasks: [{ question: `Question ${account}`, answer: `Saved answer ${account}` }] },
        chat: { state: 'COMPLETED', remaining: account === 'A' ? 2000000 : 1000000 },
        artifact: { artifact: {jobId: body.jobId, name: `${account}.bin`, size: 1,
          base64: Buffer.from(account).toString('base64')} },
        logout: { signed_in: false },
        'auth/start': { claim: 'fixture-claim', authorization_url: 'https://example.test/authorize' },
        'auth/finish': { session: 'account-b-session' },
      };
      assert.ok(Object.hasOwn(replies, op), `Unexpected operation ${op}`);
      if (op === 'chat' && account === 'A' && oldChatError) {
        return { ok: false, json: async () => ({ ok: false, error: 'sign_in_required' }) };
      }
      if (op === 'history' && paginated && body.limit === 40) {
        if (body.cursor) {
          assert.equal(body.cursor, `cursor-${account}`);
          if (olderResponse === 'invalid') {
            return { ok: false, json: async () => ({ ok: false, error: 'history_cursor_invalid' }) };
          }
          if (olderResponse !== 'legacy') replies.history = {
            tasks: [{ question: `Older question ${account}`, answer: `Older answer ${account}` }], next_cursor: null,
          };
        } else replies.history.next_cursor = `cursor-${account}`;
      }
      return { ok: true, json: async () => ({ ok: true, ...replies[op] }) };
    },
  });
  vm.runInContext(source, context);
  const history = () => element('messages').querySelectorAll('.bubble').map(bubble => bubble.children[1].textContent);
  const delayAccount = (account, op) => {
    const { promise, resolve } = Promise.withResolvers();
    pendingRequests.set(`account-${account.toLowerCase()}-session:${op}`, promise);
    return resolve;
  };
  return {
    calls,
    element,
    history,
    historyRequests,
    chatRequests,
    artifactRequests,
    downloads,
    storedSession: () => storage.luch_agent_session,
    setOlderResponse: response => { olderResponse = response; },
    focus: () => windowListeners.get('focus')(),
    reload: () => vm.runInContext('reload()', context),
    submit(text) {
      element('message').value = text;
      return element('composer').onsubmit({ preventDefault() {} });
    },
    attach(name) {
      element('file').onchange({ target: { files: [{ name, size: 1 }] } });
    },
    download(jobId) {
      element('artifact-id').value = jobId;
      return element('artifact-form').onsubmit({ preventDefault() {} });
    },
    delayAccount,
    delayOldAccount: op => delayAccount('A', op),
    delayEncode() {
      const { promise, resolve } = Promise.withResolvers();
      pendingEncode = promise;
      return resolve;
    },
    async waitForAccount(account) {
      for (let attempt = 0; attempt < 20; attempt++) {
        if (history().includes(`Saved answer ${account}`)) return;
        await setImmediate();
      }
      assert.fail(`Account ${account} history did not finish loading`);
    },
  };
}

test('opening and reopening the panel only read status and the original saved answer', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  await panel.reload();
  assert.deepEqual(panel.history(), ['Question A', 'Saved answer A']);
  assert.match(panel.element('balance').textContent, /\$2\.00$/);
  assert.equal(panel.element('history-older').hidden, true);
  assert.deepEqual(panel.calls, ['status', 'history', 'status', 'history'].map(op => ({ op, token: 'account-a-session' })));
});

test('one explicit page reads and prepends older history without another status or chat call', async () => {
  const panel = fixture({ paginated: true });
  await panel.waitForAccount('A');
  const action = panel.element('history-older');
  assert.equal(action.hidden, false);
  assert.equal(action.textContent, 'Load older messages');
  assert.equal(panel.historyRequests.length, 1);
  await action.onclick();
  assert.equal(action.hidden, true);
  assert.deepEqual(panel.historyRequests, [
    { token: 'account-a-session', body: { limit: 40, memory_source_eligibility: true } },
    { token: 'account-a-session', body: { limit: 40, cursor: 'cursor-A', memory_source_eligibility: true } },
  ]);
  assert.deepEqual(panel.calls.map(call => call.op), ['status', 'history', 'history']);
  assert.deepEqual(panel.history(), ['Older question A', 'Older answer A', 'Question A', 'Saved answer A']);
  panel.focus();
  await setImmediate();
  assert.equal(panel.calls.length, 3);
  assert.deepEqual(panel.history(), ['Older question A', 'Older answer A', 'Question A', 'Saved answer A']);
});

test('one pending page cannot be duplicated or reach a different account after sign out', async () => {
  const panel = fixture({ paginated: true });
  await panel.waitForAccount('A');
  const release = panel.delayOldAccount('history');
  const action = panel.element('history-older');
  const oldPage = action.onclick();
  assert.equal(action.disabled, true);
  await action.onclick();
  assert.equal(panel.historyRequests.length, 2);
  await panel.element('sign-out').onclick();
  assert.equal(action.hidden, true);
  assert.deepEqual(panel.history(), []);
  await panel.element('sign-in').onclick();
  await panel.waitForAccount('B');
  release();
  await oldPage;
  assert.deepEqual(panel.history(), ['Question B', 'Saved answer B']);
  assert.equal(action.hidden, false);
  await action.onclick();
  assert.deepEqual(panel.historyRequests.at(-1), { token: 'account-b-session', body: { limit: 40, cursor: 'cursor-B', memory_source_eligibility: true } });
  assert.deepEqual(panel.history(), ['Older question B', 'Older answer B', 'Question B', 'Saved answer B']);
});

test('an expired cursor keeps visible history until one explicit first-page refresh', async () => {
  const panel = fixture({ paginated: true });
  await panel.waitForAccount('A');
  panel.setOlderResponse('invalid');
  const action = panel.element('history-older');
  await action.onclick();
  assert.equal(action.textContent, 'Refresh history');
  assert.equal(panel.historyRequests.length, 2);
  assert.deepEqual(panel.history(), ['Question A', 'Saved answer A']);
  await action.onclick();
  assert.deepEqual(panel.historyRequests.at(-1), { token: 'account-a-session', body: { limit: 40, memory_source_eligibility: true } });
  assert.deepEqual(panel.calls.map(call => call.op), ['status', 'history', 'history', 'history']);
  assert.equal(action.textContent, 'Load older messages');
});

test('an older server cannot prepend the default latest response as an older page', async () => {
  const panel = fixture({ paginated: true });
  await panel.waitForAccount('A');
  panel.setOlderResponse('legacy');
  const action = panel.element('history-older');
  await action.onclick();
  assert.equal(action.hidden, true);
  assert.deepEqual(panel.calls.map(call => call.op), ['status', 'history', 'history']);
  assert.deepEqual(panel.history(), ['Question A', 'Saved answer A']);
});

test('a cached panel document without a pagination button keeps the default request', async () => {
  const panel = fixture({ paginated: true, hasHistoryButton: false });
  await panel.waitForAccount('A');
  assert.deepEqual(panel.historyRequests, [{ token: 'account-a-session', body: { memory_source_eligibility: true } }]);
  assert.deepEqual(panel.history(), ['Question A', 'Saved answer A']);
});

test('an old history response cannot restore output or balance after another account signs in', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  const release = panel.delayOldAccount('history');
  const oldRead = panel.reload();
  await setImmediate();
  assert.deepEqual(panel.calls.at(-1), { op: 'history', token: 'account-a-session' });

  await panel.element('sign-out').onclick();
  assert.deepEqual(panel.history(), []);
  await panel.element('sign-in').onclick();
  await panel.waitForAccount('B');
  release();
  await oldRead;
  assert.deepEqual(panel.history(), ['Question B', 'Saved answer B']);
  assert.match(panel.element('balance').textContent, /\$1\.00$/);
});

test('an old status response cannot start a history request for the new session', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  const release = panel.delayOldAccount('status');
  const oldRead = panel.reload();
  assert.deepEqual(panel.calls.at(-1), { op: 'status', token: 'account-a-session' });

  await panel.element('sign-out').onclick();
  await panel.element('sign-in').onclick();
  await panel.waitForAccount('B');
  const count = panel.calls.length;
  release();
  await oldRead;
  assert.equal(panel.calls.length, count);
  assert.deepEqual(panel.history(), ['Question B', 'Saved answer B']);
  assert.match(panel.element('balance').textContent, /\$1\.00$/);
});

async function signInAsB(panel) {
  await panel.element('sign-out').onclick();
  await panel.element('sign-in').onclick();
  await panel.waitForAccount('B');
}

const nativeFileJob = '00000000-0000-4000-8000-000000000099';

test('one explicit artifact read downloads the exact saved bytes with no chat call', async () => {
  const panel = fixture({artifactReadback: true});
  await panel.waitForAccount('A');
  assert.equal(panel.element('artifact-readback').hidden, false);
  assert.deepEqual(panel.calls.map(call => call.op), ['status', 'history']);
  await panel.download('carrier-not-a-native-id');
  assert.equal(panel.artifactRequests.length, 0);
  await panel.download(nativeFileJob);
  assert.deepEqual(panel.artifactRequests, [{token: 'account-a-session', body: {jobId: nativeFileJob}}]);
  assert.equal(panel.downloads.length, 1);
  assert.equal(panel.downloads[0].name, 'A.bin');
  assert.equal(await panel.downloads[0].blob.text(), 'A');
  assert.equal(panel.chatRequests.length, 0);
});

test('a late artifact response from A cannot download after account B signs in', async () => {
  const panel = fixture({artifactReadback: true});
  await panel.waitForAccount('A');
  const release = panel.delayOldAccount('artifact');
  const read = panel.download(nativeFileJob);
  assert.equal(panel.element('artifact-download').disabled, true);
  await signInAsB(panel);
  release();
  await read;
  assert.equal(panel.downloads.length, 0);
  assert.equal(panel.element('artifact-id').value, '');
  assert.equal(panel.element('artifact-download').disabled, false);
  await panel.download(nativeFileJob);
  assert.equal(panel.downloads.length, 1);
  assert.equal(panel.downloads[0].name, 'B.bin');
  assert.equal(await panel.downloads[0].blob.text(), 'B');
  assert.equal(panel.storedSession(), 'account-b-session');
});

test('the artifact control is hidden when the current server omits the feature', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  assert.equal(panel.element('artifact-readback').hidden, true);
  await panel.download(nativeFileJob);
  assert.deepEqual(panel.artifactRequests, []);
});

for (const oldChatError of [false, true]) {
  test(`old chat ${oldChatError ? 'authentication error' : 'success'} cannot change account B`, async () => {
    const panel = fixture({ oldChatError });
    await panel.waitForAccount('A');
    const release = panel.delayOldAccount('chat');
    const send = panel.submit('Task A');
    assert.equal(panel.chatRequests[0].token, 'account-a-session');
    await signInAsB(panel);
    const count = panel.calls.length;
    release();
    await send;
    assert.match(panel.element('balance').textContent, /\$1\.00$/);
    assert.equal(panel.storedSession(), 'account-b-session');
    assert.deepEqual(panel.history(), ['Question B', 'Saved answer B']);
    assert.equal(panel.calls.length, count);
    assert.equal(panel.chatRequests.length, 1);
  });
}

test('an attachment encoded after switching accounts is never submitted with the new session', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  panel.attach('Private A.txt');
  const release = panel.delayEncode();
  const send = panel.submit('Task A with attachment');
  await signInAsB(panel);
  panel.element('message').value = 'Draft B';
  panel.attach('Attachment B.txt');
  release();
  await send;
  assert.deepEqual(panel.chatRequests, []);
  assert.equal(panel.element('message').value, 'Draft B');
  assert.equal(panel.element('attachment-name').textContent, 'Attachment B.txt');
  assert.equal(panel.element('attachment-chip').hidden, false);
  assert.deepEqual(panel.history(), ['Question B', 'Saved answer B']);
});

test('account B can submit while A is pending and A cannot unlock the active send', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  const releaseA = panel.delayOldAccount('chat');
  const sendA = panel.submit('Task A');
  await signInAsB(panel);
  const releaseB = panel.delayAccount('B', 'chat');
  const sendB = panel.submit('Task B');
  assert.deepEqual(panel.chatRequests.map(({ token, body }) => [token, body.text]), [
    ['account-a-session', 'Task A'], ['account-b-session', 'Task B'],
  ]);
  releaseA();
  await sendA;
  assert.equal(panel.element('send').disabled, true);
  assert.match(panel.element('balance').textContent, /\$1\.00$/);
  releaseB();
  await sendB;
  assert.equal(panel.element('send').disabled, false);
  assert.equal(panel.storedSession(), 'account-b-session');
});

test('an account change during post-chat refresh discards the old remaining balance', async () => {
  const panel = fixture();
  await panel.waitForAccount('A');
  const release = panel.delayOldAccount('status');
  const send = panel.submit('Task A');
  await setImmediate();
  assert.deepEqual(panel.calls.at(-1), { op: 'status', token: 'account-a-session' });
  await signInAsB(panel);
  release();
  await send;
  assert.match(panel.element('balance').textContent, /\$1\.00$/);
  assert.deepEqual(panel.history(), ['Question B', 'Saved answer B']);
});
