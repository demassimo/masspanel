import { preferredDomain } from '../../lib/domainContext.js';
import { strongMailboxPassword } from './strongMailboxPassword.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
import { PasswordEditor } from './PasswordEditor.jsx';
export function CreateEmailAccount({
  session,
  domains,
  onClose,
  onDone
}) {
  const initialPassword = strongMailboxPassword();
  const [f, setF] = useState({
    domain: preferredDomain(domains),
    localpart: '',
    quota: '0',
    destination: '',
    password: initialPassword,
    confirm_password: initialPassword
  });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  function change(e) {
    setF({
      ...f,
      [e.target.name]: e.target.value
    });
  }
  async function submit(e) {
    e.preventDefault();
    if (!f.destination && f.password !== f.confirm_password) {
      setError('Mailbox passwords do not match.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api('/emails', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          ...f,
          quota_mb: Number(f.quota)
        })
      });
      onDone();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }
  return <Drawer title="Create email account" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="mailbox-address-preview"><small>New address</small><b>{f.localpart || 'name'}@{f.domain || 'your-domain.example'}</b><span>Choose a hosted domain or a mail-only subdomain.</span></div>
        <label>
          Domain
          <select name="domain" value={f.domain} onChange={change} required>
            {domains.map(d => <option key={d.domain} value={d.domain}>{d.domain}{d.mail_only ? ` · mail-only · DNS ${d.dns_parent}` : ' · hosted domain'}</option>)}
          </select>
        </label>
        <label>
          Mailbox
          <input name="localpart" placeholder="info" value={f.localpart} onChange={change} required />
        </label>
        <label>
          Mailbox quota MB
          <input name="quota" type="number" min="0" max="1048576" value={f.quota} onChange={change} />
        </label>
        <label>
          Forward to (optional)
          <input name="destination" value={f.destination} onChange={change} placeholder="target@example.com" />
        </label>
        {!f.destination && <><label>Mailbox password<PasswordEditor value={f.password} onChange={password => setF({
            ...f,
            password,
            confirm_password: password
          })} required /></label><p className="field-help">A strong password is suggested automatically. Copy it before creating the mailbox.</p></>}
        {error && <div className="form-error">{error}</div>}
        <footer>
          <button type="button" className="secondary" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Create mailbox'}</button>
        </footer>
      </form>
    </Drawer>;
}
