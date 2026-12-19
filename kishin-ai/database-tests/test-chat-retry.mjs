import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const html = readFileSync(new URL('../customer-preview.html', import.meta.url), 'utf8');
const handler = html.slice(html.indexOf("$('form').onsubmit="), html.indexOf('\nasync function paymentRefresh'));

test('an interrupted chat send reuses its request ID and renders the saved reply once', async () => {
  const fields = {form: {}, msg: {value: 'fictional draft'}, send: {disabled: false}};
  const requests = [];
  const rendered = [];
  const receipts = [];
  let serial = 0;
  const context = {
    $: name => fields[name], busy: false, token: 'fixture', pendingChat: null,
    conversation: null, user: 'fixture-customer', chatHistory: [],
    updateChatReceipt: receipt => receipts.push(receipt && {...receipt}),
    crypto: {randomUUID: () => `request-${++serial}`},
    showStatus() {}, refresh() {}, finishCustomerAction() { context.busy = false; }, add: (...args) => rendered.push(args),
    api: async (_action, payload) => {
      requests.push(payload);
      if (requests.length === 1) throw new Error('Fixture connection lost');
      return {id: 'fixture-conversation', reply: 'fictional reply'};
    },
  };
  runInNewContext(handler, context);
  const submit = () => fields.form.onsubmit({preventDefault() {}});
  await submit();
  assert.equal(fields.msg.value, 'fictional draft');
  assert.equal(rendered.length, 0);
  assert.deepEqual(receipts, [{user: 'fixture-customer', id: 'request-1'}]);
  await submit();
  assert.equal(requests[0].request_id, requests[1].request_id);
  assert.equal(receipts.at(-1), null);
  assert.deepEqual(rendered, [['user', 'fictional draft'], ['assistant', 'fictional reply']]);
  fields.msg.value = 'fictional draft';
  await submit();
  assert.notEqual(requests[1].request_id, requests[2].request_id);
});
