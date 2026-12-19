import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
const require = createRequire(import.meta.url);
const Privacy = require('../customer-privacy.js');
const user='11111111-1111-4111-8111-111111111111';
const request='22222222-2222-4222-8222-222222222222';

function fixture() {
  const f={account:{user,token:'synthetic-session'}, calls:[], blobs:[], links:[], attached:[], revoked:[], timers:[], confirm:'DELETE MY ACCOUNT'};
  f.export={format:'KISHIN AI customer export v1', account:{id:user,email:'fixture@example.invalid'},
    messages:[{user_id:user,content:'fictional export 🖤'}], memories:[], paypal_refund_receipts:[], square_refund_receipts:[]};
  const api=async(action,data)=>{
    f.calls.push({action,data});
    if(f.reply) return f.reply(action,data);
    return action==='export_customer' ? f.export : {id:request,status:'pending'};
  };
  f.elements={export:{disabled:false},deletion:{disabled:false},status:{textContent:''}};
  const document={body:{append:link=>f.attached.push(link)},createElement:()=>{
    const link={click(){assert(f.attached.includes(link));if(f.failClick)throw Error('download blocked');f.links.push({href:link.href,download:link.download});},remove(){f.attached=f.attached.filter(x=>x!==link);}};
    return link;
  }};
  f.privacy=new Privacy({api,getAccount:()=>f.account,Blob,
    URL:{createObjectURL:blob=>{f.blobs.push(blob);return 'blob:fixture';},revokeObjectURL:url=>f.revoked.push(url)},
    document,defer:(fn,ms)=>f.timers.push({fn,ms}),confirmDeletion:()=>f.confirm,elements:f.elements});
  return f;
}

test('export file bytes retain the verified customer JSON and use a download attachment',async()=>{
  const f=fixture();await f.privacy.exportData();
  assert.equal(f.blobs[0].type,'application/json');
  assert.deepEqual(JSON.parse(await f.blobs[0].text()),f.export);
  assert.deepEqual(f.links,[{href:'blob:fixture',download:'kishin-ai-customer-export.json'}]);
  assert.equal(f.attached.length,0);assert.equal(f.revoked.length,0);
  assert.equal(f.timers.length,1);assert.equal(f.timers[0].ms,30000);
  f.timers[0].fn();assert.deepEqual(f.revoked,['blob:fixture']);
  assert.match(f.elements.status.textContent,/download was requested/);
  assert.equal(f.elements.export.disabled,false);
  assert.deepEqual(f.calls,[{action:'export_customer',data:undefined}]);
});

test('the customer page schedules export cleanup with the browser timer receiver', async () => {
  const html = readFileSync(new URL('../customer-preview.html', import.meta.url), 'utf8');
  const setup = html.slice(
    html.indexOf('const customerPrivacy='),
    html.indexOf("$('exportCustomer').onclick"),
  );
  const f = fixture();
  const window = {
    KishinCustomerPrivacy: Privacy,
    setTimeout(fn, ms) {
      if (this !== window) throw new TypeError('Illegal invocation');
      f.timers.push({fn, ms});
    },
  };
  const fields = {
    exportCustomer: f.elements.export, requestDeletion: f.elements.deletion,
    privacyStatus: f.elements.status,
  };
  const privacy = runInNewContext(setup + '\ncustomerPrivacy;', {
    ...f.privacy, window, token: f.account.token, user: f.account.user,
    setTimeout: window.setTimeout, $: id => fields[id],
  });
  await privacy.exportData();
  assert.match(f.elements.status.textContent, /download was requested/);
  assert.equal(f.timers.length, 1);
  f.timers[0].fn();
  assert.deepEqual(f.revoked, ['blob:fixture']);
});

test('foreign or malformed export cannot create a file',async()=>{
  for(const kind of ['foreign','format','missing']) {
    const f=fixture();if(kind==='foreign')f.export.account.id=request;
    if(kind==='format')f.export.format='unknown';if(kind==='missing')delete f.export.account;
    await assert.rejects(f.privacy.exportData(),/identity/);
    assert.equal(f.blobs.length,0);assert.equal(f.links.length,0);
    assert.equal(f.elements.export.disabled,false);
  }
});

test('account or session change during export cannot download stale customer data',async()=>{
  for(const account of [{user:request,token:'other-session'},{user,token:'refreshed-session'},{user:null,token:''}]) {
    const f=fixture();let finish;f.reply=()=>new Promise(resolve=>{finish=()=>resolve(f.export);});
    const task=f.privacy.exportData();f.account=account;finish();
    await assert.rejects(task,/Session changed/);assert.equal(f.blobs.length,0);
  }
});

test('download errors release the temporary URL and restore controls',async()=>{
  const f=fixture();f.failClick=true;
  await assert.rejects(f.privacy.exportData(),/blocked/);
  assert.equal(f.attached.length,0);assert.deepEqual(f.revoked,['blob:fixture']);
  assert.equal(f.elements.export.disabled,false);assert.equal(f.timers.length,0);
  assert.equal(f.elements.status.textContent,'');
});

test('privacy operations require sign-in and do not submit duplicate requests',async()=>{
  const f=fixture();f.account={user:null,token:''};
  await assert.rejects(f.privacy.exportData(),/Sign in/);
  await assert.rejects(f.privacy.requestDeletion(),/Sign in/);assert.equal(f.calls.length,0);
  f.account={user,token:'synthetic-session'};let finish;
  f.reply=()=>new Promise(resolve=>{finish=()=>resolve(f.export);});
  const task=f.privacy.exportData();await f.privacy.exportData();await f.privacy.requestDeletion();
  assert.equal(f.calls.length,1);assert.equal(f.elements.deletion.disabled,true);finish();await task;
});

test('deletion requires typed confirmation and submits a request only',async()=>{
  const f=fixture();f.confirm='cancel';await f.privacy.requestDeletion();assert.equal(f.calls.length,0);
  f.confirm='DELETE MY ACCOUNT';await f.privacy.requestDeletion();
  assert.deepEqual(f.calls,[{action:'request_account_deletion',data:{confirm:'DELETE MY ACCOUNT'}}]);
  assert.match(f.elements.status.textContent,/pending review/);
  assert.match(f.elements.status.textContent,/No account has been deleted/);
});

test('stale deletion responses never display another account confirmation',async()=>{
  const f = fixture();
  let finish;
  const started = new Promise(resolve => {
    f.reply = () => new Promise(reply => {
      finish = () => reply({id: request, status: 'pending'});
      resolve();
    });
  });
  const task = f.privacy.requestDeletion();
  await started;
  f.account = {user: request, token: 'other-session'};
  finish();
  await assert.rejects(task,/Session changed/);assert.equal(f.elements.status.textContent,'');
  assert.equal(f.elements.deletion.disabled,false);
});

test('failed or malformed deletion confirmation does not claim success',async()=>{
  const f=fixture();f.reply=async()=>({id:'invalid'});
  await assert.rejects(f.privacy.requestDeletion(),/confirmation is unavailable/);
  assert.equal(f.elements.status.textContent,'');assert.equal(f.elements.deletion.disabled,false);
});

test('deletion waits for typed confirmation and rechecks the session before submitting', async () => {
  const f = fixture();
  let confirm;
  f.privacy.confirmDeletion = () => new Promise(resolve => { confirm = resolve; });
  const pending = f.privacy.requestDeletion();
  assert.deepEqual(f.calls, []);
  assert.equal(f.elements.deletion.disabled, true);
  f.account = {user: request, token: 'different-account'};
  confirm('DELETE MY ACCOUNT');
  await assert.rejects(pending, /Session changed/);
  assert.deepEqual(f.calls, []);
  assert.equal(f.elements.deletion.disabled, false);
});
