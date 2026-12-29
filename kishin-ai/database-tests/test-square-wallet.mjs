import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {randomUUID} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {Script} from 'node:vm';
import test from 'node:test';
const require = createRequire(import.meta.url);
const SquareWallet = require('../square-wallet.js');

function fixture() {
  const context = {account: {token: 'fixture-session', user: 'customer-a'}, credits: 25, consent: true};
  const values = new Map();
  const storage = {getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key)};
  const elements = Object.fromEntries(['root','load','recover','cancel','apple','cash','cardArea','cardFields','cardPay','google','package','status'].map(key => [key, {id: 'fixture-' + key, hidden: false, disabled: false, textContent: '', replaceChildren() {}}]));
  const calls = [];
  const cash = {listener: null, addEventListener(name, callback) {assert.equal(name, 'ontokenization'); this.listener = callback;}, async attach() {}, async destroy() {}};
  const apple = {async tokenize() {calls.push({action: 'tokenize'}); return {status: 'OK', token: 'fixture-payment-token', details: {billing: {}}};}, async destroy() {}};
  const payments = {paymentRequest: details => details, async cashAppPay(request, options) {calls.push({action: 'cash-init', request, options}); return cash;}, async applePay() {return apple;}, async verifyBuyer() {calls.push({action: 'verify-buyer'}); return {token: 'fixture-verification-token'};}};
  const f = {context, values, storage, elements, calls, cash, apple, payments, sdkLoads: 0, settled: 0};
  const api = async (action, data) => {
    calls.push({action, data});
    if (action === 'live_square_status') return {enabled: true, application_id: 'sq0idp-fixture', location_id: 'LOCATION123', wallet_methods: f.methods || ['cash_app', 'apple_pay'], ...f.pilot};
    if (action === 'live_square_pay') {
      if (f.full) return {order: data.request_id, capacity_full: true};
      if (f.failPayment) throw Error('connection dropped');
      return {order: data.request_id, live_balance: 25};
    }
    if (action === 'live_square_recover') return f.recoveryResult || {order: data.request_id, live_balance: 25};
    throw Error('Unexpected API action');
  };
  f.wallet = new SquareWallet({api, storage, elements, getAccount: () => context.account, getPackage: () => context.credits,
    hasConsent: () => context.consent, uuid: randomUUID, origin: 'https://kishin-ai.onrender.com', returnOrder: () => f.returnOrder,
    onSettled: async () => {f.settled++;}, loadSDK: async () => {f.sdkLoads++; return {payments: () => payments};}});
  return f;
}

test('disabled checkout never loads the provider SDK', async () => {
  const f = fixture();
  await f.wallet.update({enabled: false});
  assert.equal(f.sdkLoads, 0);
  assert.equal(f.elements.root.hidden, true);
  assert.equal(f.elements.load.disabled, true);
});

test('policy acknowledgment is checked before loading or tokenizing', async () => {
  const f = fixture(); f.context.consent = false;
  await assert.rejects(f.wallet.load(), /policy/);
  assert.equal(f.calls.length, 0);
  assert.equal(f.sdkLoads, 0);
});

test('the private pilot uses one assigned request across browser preparations', async () => {
  const f = fixture();
  f.pilot = {pilot_order_id: randomUUID(), pilot_credits: 25};
  f.context.credits = 75;
  await assert.rejects(f.wallet.load(), /25-credit package/);
  assert.equal(f.sdkLoads, 0);
  f.context.credits = 25;
  await f.wallet.load();
  assert.equal(f.wallet.pending().request_id, f.pilot.pilot_order_id);
  await f.wallet.cancel();
  await f.wallet.load();
  assert.equal(f.wallet.pending().request_id, f.pilot.pilot_order_id);
  await f.elements.apple.onclick();
  assert.equal(f.calls.find(call => call.action === 'live_square_pay').data.request_id, f.pilot.pilot_order_id);
});

test('Apple Pay tokenizes before buyer verification and payment request', async () => {
  const f = fixture();
  await f.wallet.load();
  await f.elements.apple.onclick();
  const actions = f.calls.map(call => call.action);
  assert(actions.indexOf('tokenize') < actions.indexOf('verify-buyer'));
  assert(actions.indexOf('verify-buyer') < actions.indexOf('live_square_pay'));
  const request = f.calls.find(call => call.action === 'live_square_pay').data;
  assert.equal(request.source, 'fixture-payment-token');
  assert.equal(request.verification_token, 'fixture-verification-token');
  assert.equal(request.credits, 25);
  assert.equal(request.final_sale_ack, true);
  assert.equal(f.wallet.pending(), null);
  assert.equal(f.settled, 1);
});

test('Cash App Pay uses the prepared request UUID and stores no tokens', async () => {
  const f = fixture(); await f.wallet.load();
  const pending = f.wallet.pending();
  const init = f.calls.find(call => call.action === 'cash-init');
  assert.equal(init.options.referenceId, pending.request_id);
  assert.equal(init.request.total.amount, '4.99');
  f.failPayment = true;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-private-wallet-token'}}});
  assert.equal(f.wallet.pending().request_id, pending.request_id);
  assert.equal(f.wallet.pending().phase, 'submitted');
  assert(![...f.values.values()].join('').includes('fixture-private-wallet-token'));
  assert.match(f.elements.status.textContent, /Check payment/);
  assert.equal(f.elements.apple.disabled, true);
  assert.equal(f.settled, 0);
});

test('unverified payments survive reload and recover without another charge', async () => {
  const f = fixture(); await f.wallet.load(); f.failPayment = true;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  const before = f.calls.filter(call => call.action === 'live_square_pay').length;
  await assert.rejects(f.wallet.load(), /existing payment/);
  await f.wallet.recover();
  assert.equal(f.calls.filter(call => call.action === 'live_square_pay').length, before);
  assert.equal(f.wallet.pending(), null);
  assert.equal(f.settled, 1);
});

test('verified terminal recovery unlocks a fresh purchase without a charge', async () => {
  for (const status of ['failed', 'canceled']) {
    const f = fixture(); await f.wallet.load(); f.failPayment = true;
    await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
    const pending = f.wallet.pending();
    f.recoveryResult = {order: pending.request_id, payment_status: status, retry_allowed: true};
    const before = f.calls.filter(call => call.action === 'live_square_pay').length;
    await f.wallet.recover();
    assert.equal(f.wallet.pending(), null);
    assert.equal(f.settled, 0);
    assert.match(f.elements.status.textContent, /No credits were purchased/);
    await f.wallet.load();
    assert.notEqual(f.wallet.pending().request_id, pending.request_id);
    assert.equal(f.calls.filter(call => call.action === 'live_square_pay').length, before);
  }
});

test('refund recovery shows the remaining balance and retires old payment widgets', async () => {
  const f = fixture(); await f.wallet.load(); f.failPayment = true;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  f.recoveryResult = {order: f.wallet.pending().request_id, live_balance: 20, refund_reconciled: true};
  await f.wallet.recover();
  assert.match(f.elements.status.textContent, /Refund verified.*20/);
  assert.equal(f.wallet.pending(), null);
  assert.equal(f.elements.apple.disabled, true);
  assert.equal(f.wallet.cash, null);
  assert.equal(f.settled, 1);
});

test('a balance response for another order cannot clear refund recovery', async () => {
  const f = fixture(); await f.wallet.load(); f.failPayment = true;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  f.recoveryResult = {order: 'wrong-order', live_balance: 20, refund_reconciled: true};
  await assert.rejects(f.wallet.recover(), /verification is pending/);
  assert.equal(f.wallet.pending().phase, 'submitted');
  assert.equal(f.settled, 0);
});

test('incomplete or mismatched failure responses retain the pending payment', async () => {
  for (const result of [
    {payment_status: 'failed', retry_allowed: true},
    {order: 'wrong-order', payment_status: 'canceled', retry_allowed: true},
    {payment_status: 'pending', retry_allowed: true},
    {payment_status: 'failed', retry_allowed: false},
  ]) {
    const f = fixture(); await f.wallet.load(); f.failPayment = true;
    await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
    f.recoveryResult = result;
    await assert.rejects(f.wallet.recover(), /verification is pending/);
    assert.equal(f.wallet.pending().phase, 'submitted');
  }
});

test('package and account changes invalidate old wallet results', async () => {
  for (const change of ['account', 'package']) {
    const f = fixture(); await f.wallet.load();
    if (change === 'account') f.context.account = {token: 'other-session', user: 'customer-b'};
    else f.context.credits = 75;
    await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
    assert(!f.calls.some(call => call.action === 'live_square_pay'));
    assert.equal(f.settled, 0);
  }
});

test('cancelled wallet authorization cannot submit a payment', async () => {
  const f = fixture(); await f.wallet.load();
  await f.cash.listener({detail: {tokenResult: {status: 'CANCEL'}}});
  assert(!f.calls.some(call => call.action === 'live_square_pay'));
  assert.equal(f.wallet.pending().phase, 'prepared');
});

test('cancelling preparation invalidates delayed tokenization callbacks', async () => {
  const f = fixture(); await f.wallet.load(); const callback = f.cash.listener;
  await f.wallet.cancel();
  await callback({detail: {tokenResult: {status: 'OK', token: 'late-fixture-token'}}});
  assert.equal(f.wallet.pending(), null);
  assert(!f.calls.some(call => call.action === 'live_square_pay'));
});

test('pending payments are scoped to the signed-in account', async () => {
  const f = fixture(); await f.wallet.load(); f.failPayment = true;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  f.context.account = {token: 'other-session', user: 'customer-b'};
  assert.equal(f.wallet.pending(), null);
  await assert.rejects(f.wallet.recover(), /this account/);
  assert(!f.calls.some(call => call.action === 'live_square_recover'));
});

test('account changes during buyer verification prevent submission', async () => {
  const f = fixture(); await f.wallet.load();
  let finish;
  f.payments.verifyBuyer = () => new Promise(resolve => {finish = resolve;});
  const paying = f.elements.apple.onclick();
  await new Promise(resolve => setImmediate(resolve));
  f.context.account = {token: 'other-session', user: 'customer-b'};
  finish({token: 'fixture-verification-token'});
  await paying;
  assert(!f.calls.some(call => call.action === 'live_square_pay'));
  assert.equal(f.wallet.pending('customer-a').phase, 'prepared');
  assert.equal(f.settled, 0);
});

test('revoked policy consent prevents a prepared wallet from paying', async () => {
  const f = fixture(); await f.wallet.load(); f.context.consent = false;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  assert(!f.calls.some(call => call.action === 'live_square_pay'));
  assert.equal(f.wallet.pending().phase, 'prepared');
});

test('repeated wallet callbacks cannot start a second payment', async () => {
  const f = fixture(); await f.wallet.load(); const callback = f.cash.listener;
  await callback({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  await callback({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  assert.equal(f.calls.filter(call => call.action === 'live_square_pay').length, 1);
  assert.equal(f.settled, 1);
});

test('only individually enabled wallets initialize and revoked wallet callbacks cannot pay', async () => {
  const f = fixture(); f.methods = ['cash_app'];
  await f.wallet.load();
  assert.equal(f.wallet.apple, null);
  assert.equal(f.elements.apple.hidden, true);
  const callback = f.cash.listener;
  await f.wallet.update({enabled: true, wallet_methods: ['apple_pay']});
  await callback({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  assert.equal(f.calls.filter(call => call.action === 'live_square_pay').length, 0);
  const onlyApple = fixture(); onlyApple.methods = ['apple_pay'];
  await onlyApple.wallet.load();
  assert.equal(onlyApple.wallet.cash, null);
  assert.equal(onlyApple.elements.cash.hidden, true);
  await onlyApple.elements.apple.onclick();
  assert.equal(onlyApple.calls.find(call => call.action === 'live_square_pay').data.wallet_method, 'apple_pay');
});

test('mobile return restores the exact prepared package and processes a callback during attach once', async () => {
  const f = fixture();
  f.context.credits = 75;
  await f.wallet.load();
  const pending = f.wallet.pending();
  const redirect = f.calls.find(call => call.action === 'cash-init').options.redirectURL;
  assert.equal(new URL(redirect).searchParams.get('square_return'), pending.request_id);
  await f.wallet.reset();
  f.returnOrder = pending.request_id;
  f.context.credits = 25;
  assert.equal(f.wallet.presentPending(), true);
  assert.equal(f.elements.package.value, '75');
  assert.equal(f.elements.package.disabled, true);
  await assert.rejects(f.wallet.load(), /prepared package/);
  f.context.credits = Number(f.elements.package.value);
  f.context.consent = false;
  await assert.rejects(f.wallet.load(), /policy/);
  f.context.consent = true;
  f.cash.attach = async () => {
    const event = {detail: {tokenResult: {status: 'OK', token: 'mobile-fixture-token'}}};
    await f.cash.listener(event);
    await f.cash.listener(event);
  };
  await f.wallet.load();
  const payments = f.calls.filter(call => call.action === 'live_square_pay');
  assert.equal(payments.length, 1);
  assert.equal(payments[0].data.request_id, pending.request_id);
  assert.equal(payments[0].data.credits, 75);
  assert.equal(f.wallet.pending(), null);
  assert.equal(f.settled, 1);
  assert(![...f.values.values()].join('').includes('mobile-fixture-token'));
});

test('a mobile return without the matching account and request cannot start a new payment', async () => {
  const f = fixture(); await f.wallet.load();
  f.returnOrder = f.wallet.pending().request_id;
  f.context.account = {token: 'other-session', user: 'customer-b'};
  await assert.rejects(f.wallet.load(), /original checkout tab and account/);
  assert.equal(f.wallet.pending(), null);
  f.returnOrder = randomUUID();
  f.context.account = {token: 'fixture-session', user: 'customer-a'};
  await assert.rejects(f.wallet.load(), /original checkout tab and account/);
  assert(!f.calls.some(call => call.action === 'live_square_pay'));
});

test('account changes during a queued mobile return do not submit the token', async () => {
  const f = fixture(); await f.wallet.load();
  f.returnOrder = f.wallet.pending().request_id;
  f.cash.attach = async () => {
    await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'stale-mobile-token'}}});
    f.context.account = {token: 'other-session', user: 'customer-b'};
  };
  await assert.rejects(f.wallet.load(), /Account changed/);
  assert(!f.calls.some(call => call.action === 'live_square_pay'));
  assert.equal(f.wallet.pending('customer-a').phase, 'prepared');
});

test('customer page inline JavaScript compiles', async () => {
  const html = await readFile(new URL('../customer-preview.html', import.meta.url), 'utf8');
  for (const script of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)) new Script(script[1]);
  assert(html.includes('src="/square-wallet.js"'));
});

test('capacity refusal clears only the rejected purchase without reporting settlement', async () => {
  const f = fixture(); await f.wallet.load(); f.full = true;
  await f.cash.listener({detail: {tokenResult: {status: 'OK', token: 'fixture-token'}}});
  assert.ok(!f.wallet.pending());
  assert.match(f.elements.status.textContent, /No charge/);
  assert.equal(f.settled, 0);
});

for (const [method, api, button] of [['card','card','cardPay'],['google_pay','googlePay','google']]) {
  test(method+' sends one token and no raw billing or card information', async()=>{
    const f=fixture(); f.methods=[method];
    let details, attached, destroyed=false;
    f.payments[api]=async request=>{
      if(method==='google_pay')assert.equal(request.total.amount,'4.99');
      return {async attach(id){attached=id;},async destroy(){destroyed=true;},
        async tokenize(d){details=d;return {status:'OK',token:'transient',details:{billing:{name:'private'}}};}};
    };
    await f.wallet.load();
    assert.equal(attached, '#fixture-'+(method==='card'?'cardFields':'google'));
    const click=f.elements[button].onclick;
    await Promise.all([click(),click()]);
    if(method==='card')assert.deepEqual(details,{amount:'4.99',currencyCode:'USD',intent:'CHARGE',customerInitiated:true,sellerKeyedIn:false,billingContact:{}});
    const submissions=f.calls.filter(c=>c.action==='live_square_pay');
    assert.equal(submissions.length,1);
    assert.equal(submissions[0].data.wallet_method,method);
    assert.equal(submissions[0].data.source,'transient');
    assert.ok(!JSON.stringify(submissions).includes('private'));
    assert.equal(f.values.size,0);
    assert.ok(destroyed);
  });
  test(method+' rejects revoked consent and failed tokenization without submitting',async()=>{
    const f=fixture(); f.methods=[method];let count=0;
    f.payments[api]=async()=>({async attach(){},async tokenize(){count++;return {status:'ERROR'};}});
    await f.wallet.load();
    f.context.consent=false;await f.elements[button].onclick();assert.equal(count,0);
    f.context.consent=true;await f.elements[button].onclick();assert.equal(count,1);
    assert.equal(f.calls.filter(c=>c.action==='live_square_pay').length,0);
  });
}

for (const [credits,amount] of [[25,'4.99'],[75,'9.99'],[200,'19.99'],[500,'39.99']]) {
  test('display and payment requests agree for '+credits+' credits',async()=>{
    const f=fixture();
    f.context.credits=credits;
    f.methods=['card','apple_pay','google_pay','cash_app'];
    const totals=[];
    f.payments.paymentRequest=details=>{totals.push(details.total.amount);return details};
    f.payments.googlePay=async()=>({async attach(){},async destroy(){}});
    let cardAmount;
    f.payments.card=async()=>({async attach(){},async destroy(){},
      async tokenize(details){cardAmount=details.amount;return {status:'OK',token:'fixture-token'}}});
    await f.wallet.load();
    assert.equal(f.elements.cardPay.textContent,'Pay $'+amount);
    assert.deepEqual(totals,[amount,amount,amount]);
    await f.elements.cardPay.onclick();
    assert.equal(cardAmount,amount);
    assert.equal(f.calls.find(c=>c.action==='live_square_pay').data.credits,credits);
  });
}

test('checkout, signup and policies agree on the one-time pack prices',async()=>{
  const pages=await Promise.all(['preview','join','policies'].map(name=>readFile(new URL('../customer-'+name+'.html',import.meta.url),'utf8')));
  const selector=pages[0].split('<select id="livePackage">')[1].split('</select>')[0];
  const {packs}=JSON.parse(await readFile(new URL('../payment-catalog.json',import.meta.url),'utf8'));
  assert.equal(selector.match(/<option/g).length,4);
  for(const {credits,amount_cents} of packs){
    const price='$'+(amount_cents/100).toFixed(2);
    assert.ok(selector.includes('<option value="'+credits+'">'+credits+' credits — '+price+'</option>'));
    for(const page of pages)assert.ok(page.includes(credits+' for '+price));
  }
});
