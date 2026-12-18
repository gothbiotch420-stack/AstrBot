import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const html = readFileSync(new URL('../auth-callback.html', import.meta.url), 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];

function fixture(hash, respond) {
  const button = {disabled: false};
  const form = {hidden: true, querySelector: () => button};
  const fields = {
    reset: form, status: {}, heading: {},
    password: {value: 'fictional-password'},
    confirm: {value: 'fictional-password'},
  };
  const calls = [];
  const routes = [];
  const notices = [];
  const locks = [];
  runInNewContext(script, {
    URLSearchParams, AbortSignal,
    location: {hash, search: '', pathname: '/auth/callback'},
    history: {replaceState: (_state, _name, path) => routes.push(path)},
    document: {getElementById: id => fields[id]},
    navigator: {locks: {request: (name, fn) => { locks.push(name); return fn(); }}},
    BroadcastChannel: class {
      constructor(name) { this.name = name; }
      postMessage(message) { notices.push([this.name, message]); }
      close() {}
    },
    fetch: async (path, request) => {
      calls.push({path, ...JSON.parse(request.body)});
      return respond();
    },
  });
  return {button, form, fields, calls, routes, notices, locks, submit: () => form.onsubmit({preventDefault() {}})};
}

test('an invitation clears credentials from the URL, serializes updates and submits once', async () => {
  let finish;
  const f = fixture('#type=invite&access_token=fictional-token&refresh_token=ignored', () =>
    new Promise(resolve => { finish = resolve; })
  );
  assert.deepEqual(f.routes, ['/auth/callback']);
  assert.equal(f.fields.heading.textContent, 'Accept your invitation');
  assert.equal(f.button.textContent, 'Set password');
  assert.equal(f.form.hidden, false);
  const pending = f.submit();
  await f.submit();
  assert.equal(f.button.disabled, true);
  assert.deepEqual(f.calls, [{
    path: '/preview-api', action: 'reset_password', token: 'fictional-token', password: 'fictional-password',
  }]);
  assert.deepEqual(f.locks, ['kishin-customer-auth']);
  finish({ok: true, status: 200, json: () => ({ok: true, sessions_revoked: true})});
  await pending;
  assert.equal(f.form.hidden, true);
  assert.equal(f.fields.password.value, '');
  assert.deepEqual(f.notices, [['kishin-customer-session', 'changed']]);
});

test('a saved password with unconfirmed revocation is shown as saved', async () => {
  const f = fixture('#type=recovery&access_token=fictional-token', () =>
    ({ok: true, status: 200, json: () => ({ok: true, sessions_revoked: false})})
  );
  await f.submit();
  assert.match(f.fields.status.textContent, /^Password updated.*couldn’t confirm/);
  assert.equal(f.form.hidden, true);
  assert.equal(f.fields.confirm.value, '');
});

test('a rejected link clears the form and requests a fresh email', async () => {
  const f = fixture('#type=recovery&access_token=fixture-expired', () => ({ok: false, status: 401}));
  await f.submit();
  await f.submit();
  assert.equal(f.calls.length, 1);
  assert.match(f.fields.status.textContent, /expired or invalid/);
  assert.equal(f.form.hidden, true);
  assert.equal(f.fields.password.value, '');
  assert.deepEqual(f.notices, []);
});

test('an interrupted response does not claim that the password failed or succeeded', async () => {
  const f = fixture('#type=recovery&access_token=fixture-token', () => { throw Error('Network'); });
  await f.submit();
  assert.match(f.fields.status.textContent, /Couldn’t confirm.*Try signing in/);
  assert.equal(f.form.hidden, false);
  assert.equal(f.button.disabled, false);
  assert.deepEqual(f.notices, []);
});
