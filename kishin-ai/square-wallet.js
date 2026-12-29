/* Production wallet controls. Payment tokens remain transient and are never stored. */
(function (root) {
  'use strict';
  const prices = Object.freeze({25: '4.99', 75: '9.99', 200: '19.99', 500: '39.99'});
  class SquareWallet {
    constructor(options) {
      Object.assign(this, options);
      this.config = {enabled: false};
      this.epoch = 0;
      this.busy = false;
      this.posting = false;
      this.cash = null;
      this.apple = null;
      this.payments = null;
      this.elements.load.onclick = () => this.load().catch(error => this.message(error.message));
      this.elements.recover.onclick = () => this.recover().catch(error => this.message(error.message));
      this.elements.cancel.onclick = () => this.cancel().catch(error => this.message(error.message));
    }
    key(user) { return 'kishinSquarePending:' + user; }
    pending(user = this.getAccount().user) {
      if (!user) return null;
      try {
        const value = JSON.parse(this.storage.getItem(this.key(user)));
        return value && value.user === user && prices[value.credits] && typeof value.request_id === 'string' &&
          /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value.request_id) &&
          ['prepared', 'submitted'].includes(value.phase) ? value : null;
      } catch (_) { return null; }
    }
    message(value) { this.elements.status.textContent = value; }
    render() {
      const account = this.getAccount();
      const pending = this.pending();
      this.elements.root.hidden = !account.token || (!this.config.enabled && !pending);
      this.elements.load.disabled = this.busy || !this.config.enabled || pending?.phase === 'submitted';
      this.elements.recover.hidden = pending?.phase !== 'submitted';
      this.elements.recover.disabled = this.busy;
      this.elements.cancel.hidden = pending?.phase !== 'prepared';
      this.elements.cancel.disabled = this.busy;
      this.elements.apple.hidden = !(this.config.wallet_methods || []).includes('apple_pay');
      this.elements.cash.hidden = !(this.config.wallet_methods || []).includes('cash_app');
      this.elements.apple.disabled = this.elements.apple.hidden || this.busy || !this.apple || !this.config.enabled || pending?.phase === 'submitted';
      this.elements.cash.inert = this.elements.cash.hidden || this.busy || !this.config.enabled || pending?.phase === 'submitted';
      const locked = this.busy || !this.config.enabled || pending?.phase === 'submitted';
      this.elements.cardArea.hidden = !this.card || !this.config.wallet_methods?.includes('card');
      const amount = prices[this.getPackage()];
      this.elements.cardPay.textContent = amount ? 'Pay $' + amount : 'Choose a package';
      this.elements.cardPay.disabled = !amount || locked || this.elements.cardArea.hidden;
      this.elements.google.hidden = !this.google || !this.config.wallet_methods?.includes('google_pay');
      this.elements.google.inert = locked || this.elements.google.hidden;
      this.elements.package.disabled = this.busy || !!pending || !!this.storage.getItem('kishinPayPalPending:' + account.user) || !!this.storage.getItem('kishinLiveRequest');
    }
    presentPending() {
      const pending = this.pending();
      if (!pending) return false;
      this.elements.package.value = String(pending.credits);
      this.message(pending.phase === 'submitted'
        ? 'Check your existing payment before starting another purchase.'
        : this.config.enabled
          ? 'Review the policy again and load payment methods to continue your prepared payment.'
          : 'Your prepared payment is saved. Checkout is currently unavailable.');
      this.render();
      return true;
    }
    async update(config) {
      const account = this.getAccount();
      if (this.widgetUser && this.widgetUser !== account.user) await this.reset();
      this.config = config || {enabled: false};
      if (!this.config.enabled && !this.busy) await this.reset();
      this.render();
    }
    guard(context, requireConsent = true) {
      const account = this.getAccount();
      if (!account.token || account.user !== context.user || context.epoch !== this.epoch)
        throw Error('Account changed. Reload payment methods.');
      if (!this.config.enabled || Number(this.getPackage()) !== context.credits)
        throw Error('Package or availability changed. Reload payment methods.');
      if (this.config.pilot_order_id && (this.config.pilot_credits !== context.credits ||
          (context.request_id && context.request_id !== this.config.pilot_order_id)))
        throw Error('Select the 25-credit package for this private checkout test.');
      if (requireConsent && !this.hasConsent()) throw Error('Review the package and final-sale policy first.');
      if (context.request_id && this.pending(context.user)?.phase === 'submitted')
        throw Error('Check the existing payment first.');
      if (context.request_id && this.pending(context.user)?.request_id !== context.request_id)
        throw Error('Payment preparation changed. Reload payment methods.');
      if (this.storage.getItem('kishinPayPalPending:' + context.user) || this.storage.getItem('kishinLiveRequest')) throw Error('Resolve the existing PayPal payment first.');
    }
    async reset() {
      this.epoch++;
      for (const wallet of [this.cash, this.apple, this.card, this.google]) {
        if (wallet) { try { await wallet.destroy(); } catch (_) {} }
      }
      this.cash = this.apple = this.card = this.google = this.payments = null;
      this.elements.cardPay.onclick = this.elements.google.onclick = null;
      this.elements.cardFields.replaceChildren();
      this.elements.google.replaceChildren();
      this.widgetUser = null;
      this.elements.apple.onclick = null;
      this.elements.cash.replaceChildren();
      this.render();
    }
    async tokenizeMethod(context, method) {
      if (this.busy) return;
      try {
        this.guard(context);
        if (!this.config.wallet_methods?.includes(method)) throw Error('Payment method unavailable.');
        this.busy = true;
        this.activeMethod = method;
        this.render();
        const result = method === 'card'
          ? await this.card.tokenize({amount: prices[context.credits], currencyCode: 'USD', intent: 'CHARGE',
              customerInitiated: true, sellerKeyedIn: false, billingContact: {}})
          : await this.google.tokenize();
        if (result?.status !== 'OK') {
          this.message(method === 'card' ? 'Check your card details. No payment was submitted.' : 'Google Pay was not completed.');
          return;
        }
        await this.submit(result, context, method);
      } catch (_) {
        this.message(this.pending(context.user)?.phase === 'submitted'
          ? 'Check your existing payment before trying again.'
          : 'Check your account, payment details and final-sale acknowledgment. No payment was submitted.');
      } finally { this.busy = false; this.activeMethod = null; this.render(); }
    }
    async load() {
      if (this.busy) return;
      const account = this.getAccount();
      const credits = Number(this.getPackage());
      if (!account.token || !account.user) throw Error('Sign in first.');
      if (!prices[credits]) throw Error('Choose a valid package.');
      if (!this.hasConsent()) throw Error('Review the package and final-sale policy first.');
      if (this.pending()?.phase === 'submitted') throw Error('Check the existing payment before starting another.');
      const prepared = this.pending(account.user);
      const returnOrder = this.returnOrder?.();
      if (returnOrder && (prepared?.phase !== 'prepared' || prepared.request_id !== returnOrder))
        throw Error('Return to the original checkout tab and account to continue this Cash App payment.');
      if (prepared && prepared.credits !== credits)
        throw Error('Resume the prepared package or cancel it before choosing another.');
      this.busy = true;
      this.render();
      let callbackDuringLoad = null;
      let loading = true;
      let context;
      try {
        await this.reset();
        context = {user: account.user, credits, epoch: this.epoch};
        this.config = await this.api('live_square_status');
        this.guard(context);
        if (!this.config.application_id || this.config.application_id.startsWith('sandbox-') || !this.config.location_id ||
            !(this.config.wallet_methods || []).some(method => ['apple_pay', 'cash_app', 'card', 'google_pay'].includes(method)))
          throw Error('Payment methods are unavailable.');
        const previous = this.pending(context.user);
        context.request_id = this.config.pilot_order_id ||
          (previous?.phase === 'prepared' && previous.credits === credits ? previous.request_id : this.uuid());
        this.storage.setItem(this.key(context.user), JSON.stringify({...context, phase: 'prepared'}));
        const sdk = await this.loadSDK();
        this.guard(context);
        this.payments = sdk.payments(this.config.application_id, this.config.location_id);
        this.widgetUser = context.user;
        const request = () => this.payments.paymentRequest({countryCode: 'US', currencyCode: 'USD', requestBillingContact: true,
          total: {amount: prices[credits], label: 'KISHIN AI message credits'}});
        const notes = [];
        if (this.config.wallet_methods.includes('card')) try {
          const card = await this.payments.card();
          this.guard(context);
          this.elements.cardArea.hidden = false;
          await card.attach('#' + this.elements.cardFields.id);
          this.guard(context);
          this.card = card;
          this.elements.cardPay.onclick = () => this.tokenizeMethod(context, 'card');
        } catch (_) { notes.push('Card entry is unavailable.'); }
        if (this.config.wallet_methods.includes('google_pay')) try {
          const google = await this.payments.googlePay(request());
          this.guard(context);
          this.elements.google.hidden = false;
          await google.attach('#' + this.elements.google.id);
          this.guard(context);
          this.google = google;
          this.elements.google.onclick = () => this.tokenizeMethod(context, 'google_pay');
        } catch (_) { notes.push('Google Pay is unavailable on this device.'); }
        if (this.config.wallet_methods.includes('cash_app')) try {
          this.cash = await this.payments.cashAppPay(request(), {redirectURL: this.origin + '/?square_return=' + context.request_id, referenceId: context.request_id});
          this.guard(context);
          this.cash.addEventListener('ontokenization', event => {
            // Mobile redirect authorization can arrive during SDK initialization/attach.
            // Hold only the first result in memory until the current load is complete.
            if (loading) {
              if (!callbackDuringLoad) callbackDuringLoad = event.detail;
              return;
            }
            return this.submit(event.detail?.tokenResult, context, 'cash_app').catch(error => this.message(error.message));
          });
          await this.cash.attach('#' + this.elements.cash.id);
        } catch (_) { notes.push('Cash App Pay is unavailable on this device.'); }
        if (this.config.wallet_methods.includes('apple_pay')) try {
          this.apple = await this.payments.applePay(request());
          this.guard(context);
          this.elements.apple.onclick = async () => {
            if (this.busy) return;
            try {
              this.guard(context);
              this.busy = true;
              this.activeMethod = 'apple_pay';
              this.render();
              // Tokenize directly in the click handler before any awaited network work.
              const result = await this.apple.tokenize();
              await this.submit(result, context, 'apple_pay');
            } catch (error) { this.message(error.message); }
            finally { this.busy = false; this.activeMethod = null; this.render(); }
          };
        } catch (_) { notes.push('Apple Pay is unavailable on this device.'); }
        this.guard(context);
        this.message(notes.join(' ') || 'Choose your payment method.');
      } finally { loading = false; this.busy = false; this.render(); }
      if (callbackDuringLoad) {
        await this.submit(callbackDuringLoad.tokenResult, context, 'cash_app');
      }
    }
    async submit(result, context, method) {
      if (this.posting || (this.busy && this.activeMethod !== method)) return;
      this.guard(context);
      if (!(this.config.wallet_methods || []).includes(method)) throw Error('This payment method is unavailable.');
      if (this.pending(context.user)?.phase === 'submitted') throw Error('Check the existing payment first.');
      if (result?.status !== 'OK' || typeof result.token !== 'string' || !result.token || result.token.length > 4096)
        throw Error('Wallet authorization was not completed. No payment was submitted.');
      this.busy = this.posting = true;
      this.activeMethod = method;
      this.render();
      let submitted = false;
      try {
        let verification;
        if (method === 'apple_pay') {
          verification = await this.payments.verifyBuyer(result.token, {amount: prices[context.credits], currencyCode: 'USD',
            intent: 'CHARGE', billingContact: result.details?.billing || {}});
          if (typeof verification?.token !== 'string' || !verification.token || verification.token.length > 4096) throw Error('Buyer verification was not completed.');
        }
        this.guard(context);
        if (!(this.config.wallet_methods || []).includes(method)) throw Error('This payment method is unavailable.');
        this.storage.setItem(this.key(context.user), JSON.stringify({user: context.user, credits: context.credits,
          request_id: context.request_id, phase: 'submitted'}));
        submitted = true;
        const response = await this.api('live_square_pay', {request_id: context.request_id, credits: context.credits,
          source: result.token, wallet_method: method, verification_token: verification?.token, final_sale_ack: true, policy_version: '2026-12-11-final-sale'});
        const declined = response.retry_allowed === true && response.payment_status === 'failed';
        if (response.order === context.request_id && (response.capacity_full === true || declined)) {
          this.storage.removeItem(this.key(context.user));
          if (this.getAccount().user === context.user && context.epoch === this.epoch) {
            await this.reset();
            this.clearReturn?.();
            this.message(declined ? 'Square declined this payment. No credits were purchased. Please try another payment method.' : 'Credit sales are temporarily paused. No charge was made. Check for unused credits or pending payments, or try again later.');
          }
          return;
        }
        if (response.order !== context.request_id || !Number.isInteger(response.live_balance) || response.live_balance < 0) throw Error('Payment verification is pending.');
        this.storage.removeItem(this.key(context.user));
        if (this.getAccount().user === context.user && context.epoch === this.epoch) {
          await this.reset();
          this.message((response.refund_reconciled ? 'Refund verified. Remaining purchased credits: ' : 'Payment verified. Purchased credits: ') + response.live_balance);
          await this.onSettled();
        }
      } catch (error) {
        if (submitted) {
          this.message('Payment is not yet verified. Use Check payment before starting another purchase.');
          return;
        }
        throw error;
      } finally { this.busy = this.posting = false; this.activeMethod = null; this.render(); }
    }
    async recover() {
      if (this.busy) return;
      const account = this.getAccount();
      const pending = this.pending();
      if (!account.token || !pending || pending.phase !== 'submitted') throw Error('No submitted payment to check for this account.');
      this.busy = true;
      this.render();
      try {
        const response = await this.api('live_square_recover', {request_id: pending.request_id});
        if (response.order === pending.request_id && response.retry_allowed === true &&
            ['failed', 'canceled'].includes(response.payment_status)) {
          this.storage.removeItem(this.key(account.user));
          if (this.getAccount().user === account.user) {
            await this.reset();
            this.clearReturn?.();
            this.message('Payment was ' + response.payment_status + '. No credits were purchased. You can try again when checkout is available.');
          }
          return;
        }
        if (response.order !== pending.request_id || !Number.isInteger(response.live_balance) || response.live_balance < 0) throw Error('Payment verification is pending.');
        this.storage.removeItem(this.key(account.user));
        if (this.getAccount().user === account.user) {
          await this.reset();
          this.message((response.refund_reconciled ? 'Refund verified. Remaining purchased credits: ' : 'Payment verified. Purchased credits: ') + response.live_balance);
          await this.onSettled();
        }
      } finally { this.busy = false; this.render(); }
    }
    async cancel() {
      if (this.busy || this.pending()?.phase !== 'prepared') return;
      const user = this.getAccount().user;
      await this.reset();
      this.storage.removeItem(this.key(user));
      this.clearReturn?.();
      this.message('Payment preparation cancelled. No payment was submitted.');
      this.render();
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = SquareWallet;
  else root.KishinSquareWallet = SquareWallet;
})(typeof window !== 'undefined' ? window : this);
