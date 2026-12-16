import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {randomUUID} from 'node:crypto';
import test from 'node:test';
const require = createRequire(import.meta.url);
const Checkout = require('../paypal-checkout.js');

function fixture() {
  const f = {account: {user: 'customer-a', token: 'fixture-session'}, credits: 25, consent: true, square: false,
    values: new Map(), calls: [], redirects: [], settled: 0};
  const storage = {getItem: k => f.values.get(k) ?? null, setItem: (k,v) => f.values.set(k,v), removeItem: k => f.values.delete(k)};
  f.elements = Object.fromEntries(['root','pay','complete','resume','method','package','status'].map(k => [k, {hidden: false, disabled: false, textContent: ''}]));
  f.elements.method.value = 'paypal'; f.elements.method.options = [{value:'paypal'},{value:'venmo'}];
  const api = async (action, data) => {
    f.calls.push({action, data});
    if (action === 'live_checkout_create') {
      if (f.failCreate) throw Error('timeout');
      if (f.createResponse) return f.createResponse(data);
      return {order: data.request_id, url: 'https://www.paypal.com/checkoutnow?token=ORDER123'};
    }
    if (action === 'live_checkout_resume') {
      if(f.failResume) throw Error('timeout');
      return typeof f.resumeResult === 'function' ? f.resumeResult(data) : f.resumeResult || {order:data.request_id,state:'unresolved'};
    }
    if (action === 'live_checkout_capture') return f.captureResult || {order: data.request_id, live_balance: 25};
    throw Error('Unexpected request');
  };
  f.checkout = new Checkout({api, storage, elements: f.elements, getAccount:()=>f.account, getPackage:()=>f.credits,
    hasConsent:()=>f.consent, squarePending:()=>f.square, uuid:randomUUID, navigate:url=>f.redirects.push(url),
    onSettled:async()=>{f.settled++;}});
  f.checkout.update({enabled: true, funding_sources:['paypal','venmo']});
  return f;
}

test('disabled checkout and missing consent never create an order', async () => {
  const f=fixture(); f.checkout.update({enabled:false, funding_sources:[]});
  await assert.rejects(f.checkout.start(), /unavailable/);
  f.checkout.update({enabled:true,funding_sources:['paypal']}); f.consent=false;
  await assert.rejects(f.checkout.start(), /policy/);
  assert.equal(f.calls.length,0);
});

test('Venmo is explicitly selected and request is saved before redirect', async () => {
  const f=fixture(); f.elements.method.value='venmo'; await f.checkout.start();
  assert.equal(f.calls[0].data.funding_source,'venmo');
  assert.equal(f.calls[0].data.final_sale_ack,true);
  assert.equal(f.checkout.pending().request_id,f.calls[0].data.request_id);
  assert.equal(f.redirects.length,1);
  assert.equal(f.elements.package.disabled,true);
});

test('unapproved Venmo and an existing Square preparation are blocked', async () => {
  const f=fixture(); f.checkout.update({enabled:true,funding_sources:['paypal']}); f.elements.method.value='venmo';
  await assert.rejects(f.checkout.start(), /unavailable/);
  f.elements.method.value='paypal'; f.square=true;
  await assert.rejects(f.checkout.start(), /existing/);
  assert.equal(f.calls.length,0);
});

test('creation timeouts preserve request and prevent another creation', async () => {
  const f=fixture(); f.failCreate=true;
  await assert.rejects(f.checkout.start(), /timeout/);
  assert(f.checkout.pending());
  await assert.rejects(f.checkout.start(), /existing/);
  assert.equal(f.calls.length,1);
  assert.equal(f.redirects.length,0);
});

test('saved requests are scoped to the authenticated account', async () => {
  const f=fixture(); f.failCreate=true;
  await assert.rejects(f.checkout.start()); const first=f.checkout.pending();
  f.account={user:'customer-b',token:'other-session'};
  assert.equal(f.checkout.pending(),null);
  await assert.rejects(f.checkout.complete(), /this account/);
  assert(f.values.get('kishinPayPalPending:'+first.user));
});

test('account change during creation cannot navigate using another account order', async () => {
  const f=fixture(); let finish;
  f.createResponse=data=>new Promise(resolve=>{finish=()=>resolve({order:data.request_id,url:'https://www.paypal.com/checkoutnow?token=ORDER123'});});
  const request=f.checkout.start();
  f.account={user:'customer-b',token:'other-session'}; finish();
  await assert.rejects(request,/Account changed/);
  assert.equal(f.redirects.length,0);
});

test('untrusted redirects never navigate and retain the pending intent', async () => {
  for(const url of ['https://www.paypal.com.evil.invalid/','javascript:alert(1)','https://user:password@www.paypal.com/']) {
    const f=fixture(); f.createResponse=data=>({order:data.request_id,url});
    await assert.rejects(f.checkout.start(),/could not be verified/);
    assert.equal(f.redirects.length,0); assert(f.checkout.pending());
  }
});

test('completion must match the saved order before clearing it', async () => {
  const f=fixture(); await f.checkout.start();
  f.captureResult={order:'wrong-order',live_balance:25};
  await assert.rejects(f.checkout.complete(),/verification is pending/);
  assert(f.checkout.pending()); assert.equal(f.settled,0);
  f.captureResult=null; await f.checkout.complete();
  assert.equal(f.checkout.pending(),null); assert.equal(f.settled,1);
});

test('legacy pending intent is preserved until server-verified completion', async () => {
  const f=fixture(), id=randomUUID(); f.values.set('kishinLiveRequest',id);
  f.checkout.update({enabled:false,funding_sources:[]});
  assert.equal(f.elements.complete.hidden,false);
  f.captureResult={order:'wrong-order',live_balance:25};
  await assert.rejects(f.checkout.complete()); assert.equal(f.values.get('kishinLiveRequest'),id);
  f.captureResult={order:id,live_balance:25}; await f.checkout.complete();
  assert.equal(f.values.has('kishinLiveRequest'),false);
  assert.equal(f.calls.filter(c=>c.action==='live_checkout_create').length,0);
});

test('resume reuses the saved intent and never creates or captures another order', async () => {
  const f=fixture(); f.failCreate=true; await assert.rejects(f.checkout.start());
  const id=f.checkout.pending().request_id;
  f.resumeResult={order:id,state:'approval',url:'https://www.paypal.com/checkoutnow?token=ORDER123'};
  await f.checkout.resume();
  assert.equal(f.redirects.length,1);
  assert.equal(f.checkout.pending().request_id,id);
  assert.equal(f.calls.filter(c=>c.action==='live_checkout_create').length,1);
  assert.equal(f.calls.filter(c=>c.action==='live_checkout_capture').length,0);
});

test('unknown, timed out, paused and mismatched recovery preserve the purchase', async () => {
  const f=fixture(); await f.checkout.start(); const id=f.checkout.pending().request_id;
  f.failResume=true; await assert.rejects(f.checkout.resume(),/timeout/); f.failResume=false;
  for(const result of [{order:id,state:'unresolved'},{order:id,state:'paused'},
    {order:'wrong',state:'voided',safe_to_retry:true},{order:id,state:'voided'},
    {order:id,state:'voided',safe_to_retry:true,live_balance:25}]) {
    f.resumeResult=result;
    try { await f.checkout.resume(); } catch (_) {}
    assert.equal(f.checkout.pending().request_id,id);
  }
});

test('verified voided recovery releases only its matching saved request', async () => {
  const f=fixture(); await f.checkout.start(); const id=f.checkout.pending().request_id;
  f.resumeResult={order:id,state:'voided',safe_to_retry:true}; await f.checkout.resume();
  assert.equal(f.checkout.pending(),null);
  assert.equal(f.settled,0);
  assert.equal(f.elements.pay.disabled,false);
  assert.equal(f.calls.filter(c=>c.action==='live_checkout_capture').length,0);
});

test('recovery never redirects without consent, availability and a trusted URL', async () => {
  for(const change of ['consent','paused','url']) {
    const f=fixture(); await f.checkout.start(); f.redirects=[];
    const id=f.checkout.pending().request_id;
    f.resumeResult={order:id,state:'approval',url:'https://www.paypal.com/checkoutnow?token=ORDER123'};
    if(change==='consent') f.consent=false;
    if(change==='paused') f.checkout.update({enabled:false,funding_sources:[]});
    if(change==='url') f.resumeResult.url='https://www.paypal.com.evil.invalid/';
    await assert.rejects(f.checkout.resume());
    assert.equal(f.redirects.length,0); assert(f.checkout.pending());
  }
});

test('account change during recovery retains the original account pending request', async () => {
  const f=fixture(); await f.checkout.start(); const pending=f.checkout.pending(); let finish;
  f.resumeResult=()=>new Promise(resolve=>{finish=()=>resolve({order:pending.request_id,state:'voided',safe_to_retry:true});});
  const action=f.checkout.resume(); f.account={user:'customer-b',token:'other-session'}; finish();
  await assert.rejects(action,/Account changed/);
  assert(f.values.has('kishinPayPalPending:'+pending.user));
  assert.equal(f.settled,0);
});

test('completed recovery verifies the balance while sales are paused', async () => {
  const f=fixture(); await f.checkout.start(); const id=f.checkout.pending().request_id;
  f.checkout.update({enabled:false,funding_sources:[]});
  f.resumeResult={order:id,state:'completed',live_balance:15}; await f.checkout.resume();
  assert.equal(f.checkout.pending(),null); assert.equal(f.settled,1);
  assert.equal(f.calls.filter(c=>c.action==='live_checkout_capture').length,0);
});
