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

  querySelectorAll() {
    return [...this.children];
  }

  remove() {
    this.parent.children = this.parent.children.filter(child => child !== this);
  }

  addEventListener() {}
}

function fixture() {
  const elements = new Map();
  const storage = { luch_agent_session: 'account-a-session' };
  const calls = [];
  let pendingRead;
  const element = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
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
      getElementById: element,
      createElement: () => new Element(),
      createTextNode: textContent => ({ textContent }),
      querySelectorAll: () => [],
    },
    location: { protocol: 'chrome-extension:' },
    localStorage: { getItem: () => null },
    window: { addEventListener() {} },
    fetch: async (url, options) => {
      const op = new URL(url).pathname.split('/agent/')[1];
      const token = options.headers.Authorization?.slice(7);
      calls.push({ op, token });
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
      return { ok: true, json: async () => ({ ok: true, ...replies[op] }) };
    },
  });
  vm.runInContext(source, context);
  const history = () => element('messages').children.map(bubble => bubble.children[1].textContent);
  return {
    calls,
    element,
    history,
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
  assert.deepEqual(panel.calls, ['status', 'history', 'status', 'history'].map(op => ({ op, token: 'account-a-session' })));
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
