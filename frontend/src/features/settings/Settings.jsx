import ContextTabs from '../../components/ui/ContextTabs.jsx';
import { dialogs } from '../../components/ui/dialogs.js';
import { useState } from 'react';
import { DEFAULT_PRODUCT } from '../../lib/DEFAULT_PRODUCT.js';
import { useEffect } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
export function Settings({
  session,
  product,
  onProductChange
}) {
  const [settingsView, setSettingsView] = useState(session.role === 'admin' ? 'brand' : 'account');
  const [settings, setSettings] = useState({
    ...DEFAULT_PRODUCT,
    ...product
  });
  const [loading, setLoading] = useState(true);
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveSuccess, setSaveSuccess] = useState('');
  const [pw, setPw] = useState({
    current_password: '',
    new_password: '',
    confirm_password: ''
  });
  const [pwError, setPwError] = useState('');
  const [pwSuccess, setPwSuccess] = useState('');
  const [pwBusy, setPwBusy] = useState(false);
  const [serviceStatus, setServiceStatus] = useState(null);
  const [license, setLicense] = useState(null);
  const [licenseKey, setLicenseKey] = useState('');
  const [licenseBusy, setLicenseBusy] = useState(false);
  const [licenseMessage, setLicenseMessage] = useState('');
  const [licenseError, setLicenseError] = useState('');
  useEffect(() => {
    Promise.all([api('/settings'), api('/service-domains/status'), session.role === 'admin' ? api('/license') : Promise.resolve(null)]).then(([value, service, entitlement]) => {
      setSettings(current => ({
        ...current,
        ...value
      }));
      setServiceStatus(service);
      setLicense(entitlement);
    }).catch(error => setSaveError(error.message)).finally(() => setLoading(false));
  }, [session.role]);
  function changeSetting(event) {
    const {
      name,
      value,
      type,
      checked
    } = event.target;
    setSettings(current => ({
      ...current,
      [name]: type === 'checkbox' ? checked : value
    }));
  }
  async function savePanelSettings(event) {
    event.preventDefault();
    setSaveBusy(true);
    setSaveError('');
    setSaveSuccess('');
    try {
      const next = await api('/settings', {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify(settings)
      });
      setSettings(current => ({
        ...current,
        ...next
      }));
      onProductChange?.(next);
      const cloudflareFailures = asArray(next.cloudflare_sync).filter(item => item.status === 'failed');
      setSaveSuccess(next.mail_hostname_changed ? `Settings saved and ${next.mail_dns_updated || 0} generated mail DNS records updated${cloudflareFailures.length ? `; Cloudflare auto-sync needs attention for ${cloudflareFailures.length} zone${cloudflareFailures.length === 1 ? '' : 's'}` : ' and synchronized with connected Cloudflare zones'}. Check public readiness, then regenerate the mail certificate.` : `Customer-facing settings saved${cloudflareFailures.length ? '; a Cloudflare auto-sync retry is needed' : ''}. Check the public readiness tests before changing certificates.`);
      setServiceStatus(await api('/service-domains/status'));
    } catch (error) {
      setSaveError(error.message);
    } finally {
      setSaveBusy(false);
    }
  }
  async function changePassword(e) {
    e.preventDefault();
    setPwError('');
    setPwSuccess('');
    if (pw.new_password !== pw.confirm_password) {
      setPwError('Passwords do not match.');
      return;
    }
    if (pw.new_password.length < 12) {
      setPwError('Password must be at least 12 characters.');
      return;
    }
    setPwBusy(true);
    try {
      await api('/account/password', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          username: session.username,
          current_password: session.role === 'admin' ? '' : pw.current_password,
          password: pw.new_password,
          confirm_password: pw.confirm_password
        })
      });
      setPwSuccess('Password updated successfully.');
      setPw({
        current_password: '',
        new_password: '',
        confirm_password: ''
      });
    } catch (x) {
      setPwError(x.message);
    } finally {
      setPwBusy(false);
    }
  }
  async function activateLicense(event) {
    event.preventDefault();
    setLicenseBusy(true);
    setLicenseError('');
    setLicenseMessage('');
    try {
      const next = await api('/license/activate', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          license_key: licenseKey.trim()
        })
      });
      setLicense(next);
      setLicenseKey('');
      setLicenseMessage('MassPanel Unlimited is active on this server.');
    } catch (error) {
      setLicenseError(error.message);
    } finally {
      setLicenseBusy(false);
    }
  }
  async function refreshLicense() {
    setLicenseBusy(true);
    setLicenseError('');
    setLicenseMessage('');
    try {
      const next = await api('/license/refresh', {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      setLicense(next);
      setLicenseMessage('Licence status refreshed.');
    } catch (error) {
      setLicenseError(error.message);
    } finally {
      setLicenseBusy(false);
    }
  }
  async function removeLicense() {
    if (!(await dialogs.confirm('Remove MassPanel Unlimited from this server and return to the free Community edition? Websites, mail and the Server ID will not be changed.'))) return;
    setLicenseBusy(true);
    setLicenseError('');
    setLicenseMessage('');
    try {
      const next = await api('/license/remove', {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      setLicense(next);
      setLicenseMessage('Unlimited licence removed. This server is now using the Community edition.');
    } catch (error) {
      setLicenseError(error.message);
    } finally {
      setLicenseBusy(false);
    }
  }
  return <>
      <header className="page-header">
        <div>
          <h1>Settings</h1>
          <p>{session.role === 'admin' ? 'Brand and configure the panel for your customers.' : 'Manage your account and get support.'}</p>
        </div>
      </header>
      <ContextTabs label="Settings categories" value={settingsView} onChange={setSettingsView} items={[...(session.role === 'admin' ? [{
      id: 'brand',
      label: 'Brand & domains'
    }] : []), {
      id: 'account',
      label: 'Profile'
    }, {
      id: 'password',
      label: 'Password'
    }, ...(session.role === 'admin' ? [{
      id: 'license',
      label: 'Edition & licence'
    }] : [])]} /><div className="settings-layout">
        {session.role === 'admin' && settingsView === 'brand' && <form className="settings-panel settings-form" onSubmit={savePanelSettings}>
            <header><div><h2>Brand and service domains</h2><p>Choose the customer panel hostname and the central mail/groupware hostname.</p></div><span className="settings-icon">◎</span></header>
            {saveError && <div className="form-error">{saveError}</div>}
            {saveSuccess && <div className="notice">{saveSuccess}</div>}
            <div className="form-grid">
              <label>Panel name<input name="panel_name" maxLength="48" value={settings.panel_name || ''} onChange={changeSetting} required /></label>
              <label>Company name<input name="company_name" maxLength="80" value={settings.company_name || ''} onChange={changeSetting} placeholder="Your hosting company" /></label>
              <label>Support email<input name="support_email" type="email" value={settings.support_email || ''} onChange={changeSetting} placeholder="support@example.com" /></label>
              <label>Support website<input name="support_url" type="url" value={settings.support_url || ''} onChange={changeSetting} placeholder="https://support.example.com" /></label>
              <label className="full-field">Panel domain URL<input name="public_url" type="url" value={settings.public_url || ''} onChange={changeSetting} placeholder="https://panel.example.com" /><small className="field-help">Nginx serves the owner and customer portal on this domain.</small></label>
              <label className="full-field">Mail server domain<input name="mail_hostname" value={settings.mail_hostname || ''} onChange={changeSetting} placeholder="mail.example.com" /><small className="field-help">Every customer-domain MX record uses this server for SMTP, IMAP, webmail, EWS, ActiveSync and discovery.</small></label>
              <label className="full-field">Owner system mail domain<input name="system_mail_domain" value={settings.system_mail_domain || ''} onChange={changeSetting} placeholder="mail.example.com" /><small className="field-help">MassPanel automatically creates a hidden, receive-only owner inbox on this domain for root, postmaster, abuse and website notices. The mailbox address is never shown to customers.</small></label>
              <label className="full-field">Footer message<input name="footer_text" maxLength="180" value={settings.footer_text || ''} onChange={changeSetting} /></label>
            </div>
            <label className="switch-row"><span><b>Show “Powered by MassPanel”</b><small>Keep attribution visible when distributing the free edition.</small></span><input name="show_powered_by" type="checkbox" checked={Boolean(settings.show_powered_by)} onChange={changeSetting} /></label>
            {serviceStatus && <div className="service-readiness"><h3>Public readiness tests</h3><p><span className={serviceStatus.checks?.panel_a ? 'status-pass' : 'status-warn'}>Panel domain {serviceStatus.checks?.panel_a ? 'points to this server' : 'needs configuration'}</span><span className={serviceStatus.checks?.mail_a ? 'status-pass' : 'status-warn'}>Mail server {serviceStatus.checks?.mail_a ? 'is ready' : 'needs configuration'}</span><span className={serviceStatus.checks?.mail_ptr ? 'status-pass' : 'status-warn'}>Reverse DNS {serviceStatus.checks?.mail_ptr ? 'matches' : 'must be set by IP provider'}</span></p>{serviceStatus.warnings?.map(warning => <small key={warning}>{warning}</small>)}</div>}
            <footer><button className="primary" disabled={loading || saveBusy}>{saveBusy ? 'Saving…' : 'Save customer settings'}</button></footer>
          </form>}
        <aside className="settings-stack">
          {settingsView === 'account' ? <section className="settings-panel account-summary">
            <header><div><h2>Your account</h2><p>Signed-in profile and installation details.</p></div><span className="settings-icon">♙</span></header>
            <dl><div><dt>Username</dt><dd>{session.username}</dd></div><div><dt>Access level</dt><dd>{session.role}</dd></div><div><dt>Server</dt><dd>{settings.server_hostname || window.location.hostname}</dd></div><div><dt>Panel address</dt><dd>{settings.public_url || window.location.origin}</dd></div></dl>
            {settings.support_email && <a className="support-link" href={`mailto:${settings.support_email}`}>Contact support</a>}
          </section> : null}
          {settingsView === 'password' ? <form className="settings-panel settings-form compact" onSubmit={changePassword}>
            <header><div><h2>Security</h2><p>Use a unique password with at least 12 characters.</p></div><span className="settings-icon">◇</span></header>
            {pwError && <div className="form-error">{pwError}</div>}
            {pwSuccess && <div className="notice">{pwSuccess}</div>}
          {session.role !== 'admin' && <label>
              Current password
              <input type="password" value={pw.current_password} minLength="12" required onChange={e => setPw(p => ({
              ...p,
              current_password: e.target.value
            }))} />
            </label>}
          <label>
            New password
            <input type="password" value={pw.new_password} minLength="12" required onChange={e => setPw(p => ({
              ...p,
              new_password: e.target.value
            }))} />
          </label>
          <label>
            Confirm new password
            <input type="password" value={pw.confirm_password} minLength="12" required onChange={e => setPw(p => ({
              ...p,
              confirm_password: e.target.value
            }))} />
          </label>
          <button className="secondary" disabled={pwBusy}>
            {pwBusy ? 'Saving…' : 'Update password'}
          </button>
          </form> : null}
          {settingsView === 'license' && session.role === 'admin' && <section className="settings-panel distribution-card">
            <header><div><h2>{license?.edition === 'unlimited' ? 'MassPanel Unlimited' : 'MassPanel Community'}</h2><p>{license?.edition === 'unlimited' ? 'Unlimited hosted root domains on this server.' : 'Includes up to 20 hosted root domains at no cost.'}</p></div><span className="settings-icon">↗</span></header>
            {licenseError && <div className="form-error">{licenseError}</div>}
            {licenseMessage && <div className="notice">{licenseMessage}</div>}
            {license && <dl>
              <div><dt>Domain usage</dt><dd><strong>{license.domain_count}</strong>{license.domain_limit ? ` of ${license.domain_limit}` : ' · Unlimited'}</dd></div>
              <div><dt>Licence status</dt><dd><span className={`licence-status ${license.status === 'active' ? 'is-active' : ''}`}>{license.status}</span></dd></div>
              {license.subscription_expires_at && <div><dt>Paid until</dt><dd>{new Date(license.subscription_expires_at).toLocaleDateString()}</dd></div>}
              <div><dt>Server ID</dt><dd className="mono licence-installation-id">{license.installation_id}</dd></div>
            </dl>}
            {license?.edition === 'unlimited' ? <><p>Licences are renewed manually. Existing websites and mail stay online if a licence expires.</p><div className="licence-actions"><button type="button" className="secondary" disabled={licenseBusy} onClick={refreshLicense}>{licenseBusy ? 'Refreshing…' : 'Refresh licence'}</button><button type="button" className="secondary licence-remove" disabled={licenseBusy} onClick={removeLicense}>Remove licence</button></div></> : <form className="settings-form compact" onSubmit={activateLicense}>
                <p><b>Need more than 20 domains?</b><br />Unlimited is $5 USD per server each month and is activated manually. Your existing websites and email are never disabled if a licence needs attention.</p>
                <label>Activation key<input type="password" value={licenseKey} onChange={event => setLicenseKey(event.target.value)} placeholder="MPU-…" required /></label>
                <button className="primary" disabled={licenseBusy}>{licenseBusy ? 'Activating…' : 'Activate Unlimited plan'}</button>
              </form>}
          </section>}
        </aside>
      </div>
    </>;
}
