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

function fixture({ paginated = false, hasHistoryButton = true } = {}) {
  const elements = new Map();
  const storage = { luch_agent_session: 'account-a-session' };
  const calls = [];
  const historyRequests = [];
  const windowListeners = new Map();
  let olderResponse = 'normal';
  let pendingRead;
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
      getElementById: id => id === 'history-older' && !hasHistoryButton ? null : element(id),
      createElement: () => new Element(),
      createTextNode: textContent => ({ textContent }),
      querySelectorAll: () => [],
    },
    location: { protocol: 'chrome-extension:' },
    localStorage: { getItem: () => null },
    window: { addEventListener(name, listener) { windowListeners.set(name, listener); } },
    fetch: async (url, options) => {
      const op = new URL(url).pathname.split('/agent/')[1];
      const token = options.headers.Authorization?.slice(7);
      calls.push({ op, token });
      const body = JSON.parse(options.body);
      if (op === 'history') historyRequests.push({ token, body });
      if (token === 'account-a-session' && pendingRead?.op === op) await pendingRead.release;
      const account = token === 'account-a-session' ? 'A' : 'B';
      const replies = {
        status: { remaining: account === 'A' ? 2000000 : 1000000 },
        history: { tasks: [{ question: `Question ${account}`, answer: `Saved answer ${account}` }] },
        logout: { signed_in: false },
        'auth/start': { claim: 'fixture-claim', authorization_url: 'https://example.test/authorize' },
        'auth/finish': { session: 'account-b-session' },
      };
      assert.ok(Object.hasOwn(replies, op), `Unexpected operation ${op}`);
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
  return {
    calls,
    element,
    history,
    historyRequests,
    setOlderResponse: response => { olderResponse = response; },
    focus: () => windowListeners.get('focus')(),
    reload: () => vm.runInContext('reload()', context),
    delayOldAccount(op) {
      const { promise: release, resolve } = Promise.withResolvers();
      pendingRead = { op, release };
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
    { token: 'account-a-session', body: { limit: 40 } },
    { token: 'account-a-session', body: { limit: 40, cursor: 'cursor-A' } },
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
  assert.deepEqual(panel.historyRequests.at(-1), { token: 'account-b-session', body: { limit: 40, cursor: 'cursor-B' } });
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
  assert.deepEqual(panel.historyRequests.at(-1), { token: 'account-a-session', body: { limit: 40 } });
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
  assert.deepEqual(panel.historyRequests, [{ token: 'account-a-session', body: {} }]);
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
