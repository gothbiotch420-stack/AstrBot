import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const html = readFileSync(new URL('../customer-preview.html', import.meta.url), 'utf8');
const actions = html.slice(html.indexOf('function run(fn)'), html.indexOf("async function refresh()"))
  + html.slice(html.indexOf('function storedChatReceipt()'), html.indexOf("$('memoryOn').onchange="));
const restore = html.slice(html.indexOf('async function restoreCustomer('), html.indexOf('restoreCustomer(true);'));

function fixture(session) {
  const fields = new Map();
  const storage = new Map();
  const tabs = [];
  const requests = [];
  const refreshed = [];
  const notices = [];
  let channel;
  const context = {
    sessionStorage: {
      getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
      removeItem: key => storage.delete(key),
    },
    BroadcastChannel: class {
      constructor() { channel = this; }
      postMessage(message) { notices.push(message); }
    },
    $: name => {
      if (name === 'walletStack') return null;
      if (!fields.has(name)) {
        fields.set(name, {
          value: 'old draft', textContent: 'old account details', checked: true, hidden: false,
          children: ['old account content'], replaceChildren() { this.children = []; },
        });
      }
      return fields.get(name);
    },
    token: 'old-token', user: 'old-user', busy: false,
    location: {pathname: '/'}, livePayPalCheckout: null, liveSquareWallet: null,
    conversation: 'old-conversation', pendingChat: {id: 'old-request'}, chatHistory: ['old chat'],
    showStatus() {}, tab: id => tabs.push(id),
    refresh: () => refreshed.push({token: context.token, user: context.user, draft: context.$('msg').value}),
    api: async action => {
      requests.push(action);
      if (action === 'logout') throw Error('Fixture connection lost');
      return session;
    },
  };
  runInNewContext(actions + restore, context);
  return {context, tabs, requests, refreshed, notices, channel};
}

function assertCleared(context) {
  for (const name of ['chat', 'conversations', 'memories']) assert.equal(context.$(name).children.length, 0);
  for (const name of ['msg', 'memoryText']) assert.equal(context.$(name).value, '');
  for (const name of ['privacyStatus', 'liveStatus']) assert.equal(context.$(name).textContent, '');
  assert.equal(context.pendingChat, null);
  assert.equal(context.conversation, null);
  assert.equal(context.chatHistory.length, 0);
  assert.equal(context.$('finalSaleConsent').checked, false);
  assert.equal(context.$('liveCheckout').hidden, true);
}

test('a restored different customer starts with a clean view before loading account data', async () => {
  const {context, tabs, refreshed} = fixture({token: 'new-token', user: 'new-user'});
  await context.restoreCustomer();
  assertCleared(context);
  assert.deepEqual(refreshed, [{token: 'new-token', user: 'new-user', draft: ''}]);
  assert.deepEqual(tabs, ['chatPanel']);
});

test('a restored customer with a prepared Square payment opens credits', async () => {
  const {context, tabs} = fixture({token: 'fresh-token', user: 'old-user'});
  let present = 0;
  context.liveSquareWallet = {async update() {}, presentPending() { present++; return true; }};
  await context.restoreCustomer(true);
  assert.equal(present, 1);
  assert.deepEqual(tabs, ['creditsPanel']);
});

test('refreshing the same customer preserves an interrupted chat retry and draft', async () => {
  const {context, tabs, refreshed} = fixture({token: 'fresh-token', user: 'old-user'});
  const pending = context.pendingChat;
  await context.restoreCustomer();
  assert.equal(context.pendingChat, pending);
  assert.equal(context.conversation, 'old-conversation');
  assert.equal(context.$('chat').children.length, 1);
  assert.deepEqual(refreshed, [{token: 'fresh-token', user: 'old-user', draft: 'old draft'}]);
  assert.equal(tabs.length, 0);
});

test('session refresh waits for an active customer action and clears expired data afterward', async () => {
  const {context, requests, tabs} = fixture({token: null});
  context.busy = true;
  await context.restoreCustomer();
  assert.equal(requests.length, 0);
  assert.equal(context.token, 'old-token');
  context.busy = false;
  await context.restoreCustomer();
  assertCleared(context);
  assert.equal(context.token, '');
  assert.equal(context.user, null);
  assert.equal(context.busy, false);
  assert.equal(context.$('who').textContent, 'Session expired. Sign in again.');
  assert.deepEqual(tabs, ['profilePanel']);
});

test('sign-out clears private drafts even when the remote request fails', async () => {
  const {context, requests} = fixture(null);
  await context.$('logout').onclick();
  assertCleared(context);
  assert.deepEqual(requests, ['logout']);
  assert.equal(context.user, null);
  assert.equal(context.token, '');
});

test('a delayed balance and history response cannot repopulate a cleared customer view', async () => {
  const {context} = fixture(null);
  let respond;
  context.api = action => {
    assert.equal(action, 'state');
    return new Promise(resolve => { respond = resolve; });
  };
  const refreshSource = html.slice(html.indexOf('async function refresh()'), html.indexOf('function storedChatReceipt()'));
  runInNewContext(refreshSource, context);
  const pending = context.refresh();
  await context.changeCustomerSession({token: 'new-token', user: 'new-user'});
  respond({balance: 59, conversations: [{title: 'old conversation'}], memories: []});
  await pending;
  assertCleared(context);
  assert.equal(context.$('creditLabel').textContent, 'Loading credits…');
});

test('capacity status reports a known wait and clears stale notices on recovery', async () => {
  const {context} = fixture(null);
  const state = {balance: 5, conversations: [], memories: []};
  context.api = async action => action === 'state' ? state : {enabled: false};
  const refreshSource = html.slice(html.indexOf('async function refresh()'), html.indexOf('function storedChatReceipt()'));
  runInNewContext(refreshSource, context);
  const note = context.$('capacityNotice');
  for(const [wait, estimate] of [[45, '1 minute'], [91, '2 minutes'], [3601, '2 hours']]){
    state.availability = {available: false, retry_after_seconds: wait};
    await context.refresh();
    assert.equal(note.hidden, false);
    assert.match(note.textContent, new RegExp(estimate));
  }
  state.availability.retry_after_seconds = null;
  await context.refresh();
  assert.equal(note.hidden, false);
  assert.doesNotMatch(note.textContent, /estimated/);
  state.availability = {available: true, retry_after_seconds: 0};
  await context.refresh();
  assert.equal(note.hidden, true);
  assert.equal(note.textContent, '');
});

test('another tab’s sign-in notice triggers a cookie-based account check', async () => {
  const {context, channel, requests, notices} = fixture({token: 'new-token', user: 'new-user'});
  channel.onmessage({data: {user: 'ignored', token: 'ignored'}});
  assert.equal(requests.length, 0);
  channel.onmessage({data: 'changed'});
  assert.deepEqual(requests, ['restore_session']);
  await new Promise(resolve => setImmediate(resolve));
  assertCleared(context);
  assert.equal(context.user, 'new-user');
  assert.deepEqual(notices, []);
});

test('multiple notices received during an action trigger one session check when it finishes', async () => {
  const {context, channel, requests} = fixture({token: null});
  let finish;
  const action = context.run(() => new Promise(resolve => { finish = resolve; }))();
  channel.onmessage({data: 'changed'});
  channel.onmessage({data: 'changed'});
  assert.equal(requests.length, 0);
  finish();
  await action;
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(requests, ['restore_session']);
  assertCleared(context);
});

test('successful sign-in and sign-out publish only an account-free notice', async () => {
  const {context, notices} = fixture({token: 'new-token', user: 'new-user'});
  context.api = async () => ({token: 'new-token', user: 'new-user'});
  await context.$('login').onclick();
  await context.$('logout').onclick();
  assert.deepEqual(notices, ['changed', 'changed']);
});

test('authentication requests share one cross-tab lock while ordinary requests proceed', async () => {
  const authSource = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  const lockNames = [];
  const requests = [];
  let release;
  let queued = Promise.resolve();
  const context = {
    token: 'synthetic-token', AbortSignal,
    navigator: {locks: {
      request(name, callback) {
        lockNames.push(name);
        const task = queued.then(callback);
        queued = task;
        return task;
      },
    }},
    async fetch(path, options) {
      const {action} = JSON.parse(options.body);
      assert.equal(path, '/preview-api');
      requests.push(action);
      if (action === 'restore_session') await new Promise(resolve => { release = resolve; });
      return {ok: true, json: () => ({ok: true})};
    },
  };
  runInNewContext(authSource, context);
  const refresh = context.api('restore_session');
  const login = context.api('login');
  await context.api('state');
  assert.deepEqual(lockNames, ['kishin-customer-auth', 'kishin-customer-auth']);
  assert.deepEqual(requests, ['state', 'restore_session']);
  release();
  await Promise.all([refresh, login]);
  assert.deepEqual(requests, ['state', 'restore_session', 'login']);
});

test('the API translates a gateway HTML error without exposing parser details', async () => {
  const source = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  const context = {
    token: 'synthetic-token',
    fetch: async () => ({
      ok: false, status: 502,
      json: () => { throw new SyntaxError('Unexpected token < followed by gateway HTML'); },
    }),
  };
  runInNewContext(source, context);
  await assert.rejects(context.api('state'), {
    message: 'KISHIN AI is temporarily unavailable. Please try again shortly.',
  });
  context.fetch = async () => ({
    ok: false, status: 402, json: () => ({error: 'No credits remaining'}),
  });
  await assert.rejects(context.api('chat'), {message: 'No credits remaining'});
});

test('confirmed closure clears the active account without waiting for the periodic refresh', async () => {
  const {context, tabs} = fixture(null);
  const source = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  context.fetch = async () => ({
    ok: false,
    status: 403,
    json: async () => ({code: 'customer_account_closing', error: 'Account closure in progress or completed'}),
  });
  runInNewContext(source, context);
  await assert.rejects(context.api('state'), /Account closure/);
  assertCleared(context);
  assert.equal(context.token, '');
  assert.deepEqual(tabs, ['profilePanel']);
});

test('a closure rejection for an earlier session leaves the current account alone', async () => {
  const {context, tabs} = fixture(null);
  const source = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  let respond;
  context.fetch = () => new Promise(resolve => { respond = resolve; });
  runInNewContext(source, context);
  const request = context.api('state');
  context.token = 'new-token';
  context.user = 'new-user';
  respond({
    ok: false,
    status: 403,
    json: async () => ({code: 'customer_account_closing', error: 'Account closure in progress or completed'}),
  });
  await assert.rejects(request, /Account closure/);
  assert.equal(context.token, 'new-token');
  assert.equal(context.user, 'new-user');
  assert.deepEqual(tabs, []);
});

test('an expired request checks the cookie once and clears the account if refresh is rejected', async () => {
  const {context, tabs} = fixture(null);
  context.navigator = {};
  context.AbortSignal = AbortSignal;
  const source = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  const requested = [];
  context.fetch = async (_path, options) => {
    const {action} = JSON.parse(options.body);
    requested.push(action);
    return action === 'restore_session'
      ? {ok: true, json: async () => ({token: null})}
      : {ok: false, status: 401, json: async () => ({code: 'customer_session_expired', error: 'Session expired.'})};
  };
  runInNewContext(source, context);
  await assert.rejects(context.api('state'), /Session expired/);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(requested, ['state', 'restore_session']);
  assertCleared(context);
  assert.deepEqual(tabs, ['profilePanel']);
});

test('a chat timeout unlocks Send and retries the same draft with the original request ID', async () => {
  const {context} = fixture(null);
  const apiSource = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  const submitSource = html.slice(html.indexOf("$('form').onsubmit="), html.indexOf('async function paymentRefresh'));
  const sent = [];
  let uuids = 0;
  let status = '';
  context.crypto = {randomUUID: () => 'fixture-request-' + ++uuids};
  context.showStatus = message => { status = message; };
  context.add = () => {};
  context.AbortSignal = {timeout(ms) {
    assert.equal(ms, 120000);
    return {aborted: false};
  }};
  context.fetch = async (path, options) => {
    assert.equal(path, '/preview-api');
    sent.push(JSON.parse(options.body));
    if (sent.length === 1) {
      options.signal.aborted = true;
      throw Error('fixture timeout');
    }
    return {ok: true, json: async () => ({id: 'old-conversation', reply: 'saved reply'})};
  };
  context.pendingChat = null;
  context.$('msg').value = 'fictional interrupted chat';
  runInNewContext(apiSource + submitSource, context);
  await context.$('form').onsubmit({preventDefault() {}});
  assert.match(status, /resend the same message/);
  assert.equal(context.$('send').disabled, false);
  assert.equal(context.$('msg').value, 'fictional interrupted chat');
  context.refresh = async () => { throw Error('Fixture account request interrupted'); };
  await context.$('form').onsubmit({preventDefault() {}});
  assert.equal(sent.length, 2);
  assert.deepEqual(sent[0], sent[1]);
  assert.equal(uuids, 1);
  assert.equal(context.$('msg').value, '');
  assert.equal(context.pendingChat, null);
  assert.equal(context.$('send').disabled, false);
  assert.match(status, /Reply saved\. Account details could not refresh/);
});

test('ambiguous gateway replies offer saved-reply recovery while app capacity errors keep their details', async () => {
  const {context} = fixture(null);
  const apiSource = html.slice(html.indexOf('async function api('), html.indexOf('function run(fn)'));
  runInNewContext(apiSource, context);
  for (const status of [502, 503, 504]) {
    context.fetch = async () => ({
      ok: false,
      status,
      async json() { throw new Error('Fixture HTML gateway response'); },
    });
    await assert.rejects(context.api('chat'), /Check saved reply/);
  }
  for (const status of [502, 504]) {
    context.fetch = async () => ({ok: false, status, json: async () => ({error: 'Fixture gateway error'})});
    await assert.rejects(context.api('chat'), /Check saved reply/);
  }
  context.fetch = async () => ({
    ok: false,
    status: 503,
    json: async () => ({error: 'AI capacity is temporarily full. No credits were charged.'}),
  });
  await assert.rejects(context.api('chat'), /No credits were charged/);
});

test('a reloaded customer can check a saved reply without resending or storing the message', async () => {
  const {context} = fixture(null);
  const receipt = JSON.stringify({user: 'old-user', id: 'fixture-request'});
  context.sessionStorage.setItem('kishin-chat-receipt', receipt);
  const calls = [];
  const rendered = [];
  let status = '';
  context.showStatus = value => { status = value; };
  context.add = (role, content) => rendered.push([role, content]);
  let saved = false;
  context.api = async (action, payload) => {
    calls.push([action, JSON.parse(JSON.stringify(payload))]);
    if (action === 'recover_chat') return {id: saved ? 'saved-conversation' : null};
    if (action === 'load') return {messages: [{role: 'assistant', content: 'fictional saved response'}]};
    throw Error('Unexpected action');
  };
  await context.changeCustomerSession({user: 'old-user', token: 'fresh-token'});
  assert.equal(context.$('checkSavedReply').hidden, false);
  await context.$('checkSavedReply').onclick();
  assert.match(status, /No saved reply was found yet/);
  assert.equal(context.sessionStorage.getItem('kishin-chat-receipt'), receipt);
  saved = true;
  context.refresh = async () => { throw Error('Fixture account request interrupted'); };
  await context.$('checkSavedReply').onclick();
  assert.deepEqual(calls, [
    ['recover_chat', {request_id: 'fixture-request'}],
    ['recover_chat', {request_id: 'fixture-request'}],
    ['load', {id: 'saved-conversation'}],
  ]);
  assert.deepEqual(rendered, [['assistant', 'fictional saved response']]);
  assert.equal(context.conversation, 'saved-conversation');
  assert.equal(context.sessionStorage.getItem('kishin-chat-receipt'), null);
  assert.equal(context.$('checkSavedReply').hidden, true);
  assert.match(status, /Saved conversation recovered\. Account details could not refresh/);
});

test('switching customers discards the previous account’s saved-reply marker', async () => {
  const {context} = fixture(null);
  context.sessionStorage.setItem('kishin-chat-receipt', JSON.stringify({
    user: 'old-user', id: 'fixture-request',
  }));
  await context.changeCustomerSession({user: 'new-user', token: 'new-token'});
  assert.equal(context.sessionStorage.getItem('kishin-chat-receipt'), null);
  assert.equal(context.$('checkSavedReply').hidden, true);
});
