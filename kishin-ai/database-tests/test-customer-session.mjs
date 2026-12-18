import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const html = readFileSync(new URL('../customer-preview.html', import.meta.url), 'utf8');
const actions = html.slice(html.indexOf('function run(fn)'), html.indexOf("async function refresh()"))
  + html.slice(html.indexOf('function clear(){'), html.indexOf("$('memoryOn').onchange="));
const restore = html.slice(html.indexOf('async function restoreCustomer('), html.indexOf('restoreCustomer(true);'));

function fixture(session) {
  const fields = new Map();
  const tabs = [];
  const requests = [];
  const refreshed = [];
  const context = {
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
  return {context, tabs, requests, refreshed};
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
  const refreshSource = html.slice(html.indexOf('async function refresh()'), html.indexOf('function clear(){'));
  runInNewContext(refreshSource, context);
  const pending = context.refresh();
  await context.changeCustomerSession({token: 'new-token', user: 'new-user'});
  respond({balance: 59, conversations: [{title: 'old conversation'}], memories: []});
  await pending;
  assertCleared(context);
  assert.equal(context.$('creditLabel').textContent, 'Loading credits…');
});
