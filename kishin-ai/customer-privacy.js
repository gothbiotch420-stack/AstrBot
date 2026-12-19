/* Customer privacy actions. Requests never process an account deletion. */
(function (root) {
  'use strict';
  class CustomerPrivacy {
    constructor(options) { Object.assign(this, options); this.busy = false; }
    lock(value) {
      this.busy = value;
      this.elements.export.disabled = value;
      this.elements.deletion.disabled = value;
    }
    async exportData() {
      if (this.busy) return;
      const account = this.getAccount();
      if (!account.user || !account.token) throw Error('Sign in first.');
      this.lock(true);
      this.elements.status.textContent = '';
      try {
        const data = await this.api('export_customer');
        if (this.getAccount().user !== account.user || this.getAccount().token !== account.token)
          throw Error('Session changed. Sign in and request your export again.');
        if (data?.format !== 'KISHIN AI customer export v1' || data?.account?.id !== account.user)
          throw Error('Your export identity could not be verified. No file was downloaded.');
        const blob = new this.Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
        const url = this.URL.createObjectURL(blob);
        const link = this.document.createElement('a');
        try {
          link.href = url;
          link.download = 'kishin-ai-customer-export.json';
          link.hidden = true;
          this.document.body.append(link);
          link.click();
        } catch (error) {
          this.URL.revokeObjectURL(url);
          throw error;
        } finally { link.remove(); }
        this.defer(() => this.URL.revokeObjectURL(url), 30000);
        this.elements.status.textContent = 'Your export download was requested. Check your Downloads folder.';
      } finally { this.lock(false); }
    }
    async requestDeletion() {
      if (this.busy) return;
      const account = this.getAccount();
      if (!account.user || !account.token) throw Error('Sign in first.');
      this.lock(true);
      this.elements.status.textContent = '';
      try {
        if (await this.confirmDeletion() !== 'DELETE MY ACCOUNT') return;
        if (this.getAccount().user !== account.user || this.getAccount().token !== account.token)
          throw Error('Session changed. Sign in and request deletion again.');
        const result = await this.api('request_account_deletion', {confirm: 'DELETE MY ACCOUNT'});
        if (this.getAccount().user !== account.user || this.getAccount().token !== account.token)
          throw Error('Session changed. Check your deletion request after signing in again.');
        if (result?.status !== 'pending' || typeof result?.id !== 'string' || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(result.id))
          throw Error('Deletion request confirmation is unavailable. Check its status before retrying.');
        this.elements.status.textContent = 'Deletion request received: ' + result.id + ' (pending review). No account has been deleted.';
      } finally { this.lock(false); }
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = CustomerPrivacy;
  else root.KishinCustomerPrivacy = CustomerPrivacy;
})(typeof window !== 'undefined' ? window : this);
