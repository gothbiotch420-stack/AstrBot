/* Redirect checkout for one-time PayPal/Venmo purchases. No card data or SDK. */
(function (root) {
  'use strict';
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  class PayPalCheckout {
    constructor(options) {
      Object.assign(this, options);
      this.config = {enabled: false, funding_sources: []};
      this.busy = false;
      this.elements.pay.onclick = () => this.start().catch(e => this.message(e.message));
      this.elements.complete.onclick = () => this.complete().catch(e => this.message(e.message));
      this.elements.resume.onclick = () => this.resume().catch(e => this.message(e.message));
      this.elements.method.onchange = () => this.render();
    }
    key(user) { return 'kishinPayPalPending:' + user; }
    pending() {
      const account = this.getAccount();
      if (!account.user || !account.token) return null;
      try {
        const p = JSON.parse(this.storage.getItem(this.key(account.user)));
        if (p?.user === account.user && typeof p.request_id === 'string' && uuid.test(p.request_id) &&
            ['paypal', 'venmo'].includes(p.funding_source)) return p;
      } catch (_) {}
      // Preserve old uncertain intents until the server verifies their owner.
      const legacy = this.storage.getItem('kishinLiveRequest');
      return typeof legacy === 'string' && uuid.test(legacy) ? {user: account.user, request_id: legacy, legacy: true} : null;
    }
    message(text) { this.elements.status.textContent = text; }
    update(config) { this.config = config || {enabled: false, funding_sources: []}; this.render(); }
    render() {
      const pending = this.pending();
      const signedIn = !!this.getAccount().token;
      const allowed = this.config.funding_sources || [];
      this.elements.root.hidden = !signedIn || (!this.config.enabled && !pending);
      for (const option of this.elements.method.options) option.disabled = !allowed.includes(option.value);
      if (!pending && !allowed.includes(this.elements.method.value)) this.elements.method.value = 'paypal';
      this.elements.method.disabled = this.busy || !!pending || !this.config.enabled;
      this.elements.pay.hidden = !this.config.enabled;
      this.elements.pay.textContent = this.elements.method.value === 'venmo' ? 'Continue with Venmo' : 'Continue with PayPal';
      this.elements.pay.disabled = this.busy || !signedIn || !!pending || this.squarePending() || !this.config.enabled;
      this.elements.complete.hidden = !pending;
      this.elements.complete.disabled = this.busy || !signedIn;
      this.elements.complete.textContent = this.config.enabled ? 'Complete approved payment' : 'Check existing payment';
      this.elements.resume.hidden = !pending;
      this.elements.resume.disabled = this.busy || !signedIn || this.squarePending();
      this.elements.package.disabled = this.busy || !!pending || this.squarePending();
    }
    async start() {
      if (this.busy) return;
      const account = this.getAccount();
      const credits = Number(this.getPackage()), funding = this.elements.method.value;
      if (!account.token || !account.user) throw Error('Sign in first.');
      if (!this.config.enabled || !(this.config.funding_sources || []).includes(funding)) throw Error('This payment method is unavailable.');
      if (![25,75,200,500].includes(credits)) throw Error('Choose a valid package.');
      if (this.pending() || this.squarePending()) throw Error('Resolve the existing payment or wallet preparation first.');
      if (!this.hasConsent()) throw Error('Review the package and final-sale policy first.');
      const pending = {user: account.user, request_id: this.uuid(), credits, funding_source: funding};
      this.storage.setItem(this.key(account.user), JSON.stringify(pending));
      this.busy = true; this.render();
      try {
        const response = await this.api('live_checkout_create', {request_id: pending.request_id, credits,
          funding_source: funding, final_sale_ack: true, policy_version: '2026-12-11-final-sale'});
        const url = new URL(response.url);
        if (response.order !== pending.request_id || url.protocol !== 'https:' || url.hostname !== 'www.paypal.com' ||
            url.username || url.password || (url.port && url.port !== '443')) throw Error('Payment approval link could not be verified.');
        if (this.getAccount().user !== account.user || !this.getAccount().token) throw Error('Account changed. Sign back in to check this payment.');
        this.navigate(url.href);
      } catch (error) {
        throw Error('Purchase preparation is not verified. Resolve this pending payment before starting another. ' + error.message);
      } finally { this.busy = false; this.render(); }
    }
    async resume() {
      if (this.busy) return;
      const account = this.getAccount(), pending = this.pending();
      if (!account.token || !pending) throw Error('No pending payment for this account.');
      if (this.squarePending()) throw Error('Resolve the existing wallet preparation first.');
      this.busy = true; this.render();
      try {
        const result = await this.api('live_checkout_resume', {request_id: pending.request_id});
        if (result.order !== pending.request_id) throw Error('Payment verification is pending.');
        if (this.getAccount().user !== account.user || !this.getAccount().token)
          throw Error('Account changed. Sign back in to check this payment.');
        if (result.state === 'approval') {
          if (!this.config.enabled || !this.hasConsent()) throw Error('Review the package and final-sale policy before resuming approval.');
          const url = new URL(result.url);
          if (url.protocol !== 'https:' || url.hostname !== 'www.paypal.com' || url.username || url.password ||
              (url.port && url.port !== '443')) throw Error('Payment approval link could not be verified.');
          this.navigate(url.href);
        } else if (result.state === 'voided' && result.safe_to_retry === true) {
          if ('live_balance' in result) throw Error('Payment verification is pending.');
          this.storage.removeItem(this.key(account.user));
          if (pending.legacy) this.storage.removeItem('kishinLiveRequest');
          this.message('The previous payment was voided without a capture. You can choose a new purchase.');
        } else if (result.state === 'completed' && Number.isInteger(result.live_balance) && result.live_balance >= 0) {
          this.storage.removeItem(this.key(account.user));
          if (pending.legacy) this.storage.removeItem('kishinLiveRequest');
          this.message('Payment verified. Purchased credits: ' + result.live_balance);
          await this.onSettled();
        } else if (result.state === 'approved') {
          this.message('Approval verified. Select Complete approved payment to finish this purchase.');
        } else if (result.state === 'paused') {
          this.message('This purchase is paused. Its pending payment is preserved.');
        } else if (result.state === 'unresolved') {
          this.message('The payment outcome is not yet verified. Contact support before trying another purchase.');
        } else throw Error('Payment verification is pending.');
      } finally { this.busy = false; this.render(); }
    }
    async complete() {
      if (this.busy) return;
      const account = this.getAccount(), pending = this.pending();
      if (!account.token || !pending) throw Error('No pending payment for this account.');
      this.busy = true; this.render();
      try {
        const result = await this.api('live_checkout_capture', {request_id: pending.request_id});
        if (result.order !== pending.request_id || !Number.isInteger(result.live_balance) || result.live_balance < 0)
          throw Error('Payment verification is pending.');
        this.storage.removeItem(this.key(account.user));
        if (pending.legacy) this.storage.removeItem('kishinLiveRequest');
        if (this.getAccount().user === account.user) {
          this.message('Payment verified. Purchased credits: ' + result.live_balance);
          await this.onSettled();
        }
      } finally { this.busy = false; this.render(); }
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = PayPalCheckout;
  else root.KishinPayPalCheckout = PayPalCheckout;
})(typeof window !== 'undefined' ? window : this);
