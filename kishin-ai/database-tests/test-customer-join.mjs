import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { Script } from 'node:vm';

const page = await readFile(new URL('../customer-join.html', import.meta.url), 'utf8');
const script = new Script(page.match(/<script>([\s\S]*?)<\/script>/)[1]);

function fixture(response, token = 'fixture-token') {
  const button = { disabled: false };
  const status = { textContent: '' };
  const requests = [];
  let resets = 0;
  let handler;
  const form = {
    hidden: false,
    querySelector: () => button,
    addEventListener(event, submit) {
      assert.equal(event, 'submit');
      handler = submit;
    },
  };
  const fields = new Map([
    ['name', 'Example customer'], ['email', 'buyer@example.invalid'],
    ['adult', 'on'], ['policy', 'on'], ['cf-turnstile-response', token],
  ]);
  script.runInNewContext({
    document: { getElementById: id => ({ signup: form, status })[id] },
    FormData: class { constructor() { return fields; } },
    window: { turnstile: { reset: () => { resets++; } } },
    async fetch(pathname, options) {
      requests.push([pathname, JSON.parse(options.body)]);
      return response;
    },
  });
  return {
    form, button, status, requests,
    get resets() { return resets; },
    submit: () => handler({ preventDefault() {} }),
  };
}

test('signup waits for verification without putting form fields in the URL', async () => {
  assert.match(page, /<form id="signup" method="post" action="\/preview-api">/);
  const f = fixture(undefined, '');
  await f.submit();
  assert.match(f.status.textContent, /Complete the signup verification/);
  assert.equal(f.requests.length, 0);
});

test('checkout closing during signup resets verification for a later retry', async () => {
  const f = fixture({ ok: false, json: async () => ({ error: 'Public signup is closed.' }) });
  await Promise.all([f.submit(), f.submit()]);
  assert.equal(f.requests.length, 1);
  assert.equal(f.requests[0][0], '/preview-api');
  assert.equal(f.requests[0][1].action, 'public_signup');
  assert.equal(f.status.textContent, 'Public signup is closed.');
  assert.equal(f.form.hidden, false);
  assert.equal(f.button.disabled, false);
  assert.equal(f.resets, 1);
});

test('successful signup shows generic confirmation', async () => {
  const f = fixture({ ok: true, json: async () => ({ ok: true }) });
  await f.submit();
  assert.equal(f.form.hidden, true);
  assert.match(f.status.textContent, /Check your inbox/);
  assert.equal(f.resets, 0);
});
