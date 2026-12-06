import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
import { PasswordEditor } from './PasswordEditor.jsx';
export function EditEmailAccount({
  session,
  email,
  onClose,
  onDone
}) {
  const forwardingOnly = Boolean(email.destination);
  const [f, setF] = useState({
    quota_mb: String(email.quota_mb || 0),
    destination: email.destination || '',
    forward_copy: email.forward_copy || '',
    password: '',
    confirm_password: '',
    allow_smtp: Boolean(email.allow_smtp),
    allow_imap: Boolean(email.allow_imap),
    allow_web: Boolean(email.allow_web),
    allow_dav: Boolean(email.allow_dav),
    allow_eas: Boolean(email.allow_eas)
  });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    if (f.password !== f.confirm_password) return setError('New mailbox passwords do not match.');
    setBusy(true);
    setError('');
    try {
      await api(`/emails/${email.id}`, {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify({
          ...f,
          quota_mb: Number(f.quota_mb)
        })
      });
      onDone();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }
  const toggle = (name, label, help) => <label className="mail-setting-toggle"><span><b>{label}</b><small>{help}</small></span><input type="checkbox" checked={f[name]} onChange={e => setF({
      ...f,
      [name]: e.target.checked
    })} /></label>;
  return <Drawer title={`Edit ${email.full_email}`} onClose={onClose}><form onSubmit={submit}>
    <div className="mailbox-address-preview"><small>{forwardingOnly ? 'Forwarding address' : 'Grommunio mailbox'}</small><b>{email.full_email}</b><span>The email address cannot be renamed. Create a new address if it must change.</span></div>
    <label>Mailbox quota MB<input type="number" min="0" max="1048576" value={f.quota_mb} onChange={e => setF({
          ...f,
          quota_mb: e.target.value
        })} /></label>
    {forwardingOnly ? <label>Forward to<input value={f.destination} onChange={e => setF({
          ...f,
          destination: e.target.value
        })} required placeholder="target@example.com" /></label> : <>
      <label>Forward a copy to (optional)<input value={f.forward_copy} onChange={e => setF({
            ...f,
            forward_copy: e.target.value
          })} placeholder="target@example.com" /></label>
      <p className="field-help">Comma-separate up to four addresses. Grommunio keeps the original message in this mailbox.</p>
      <label>Set a new password<PasswordEditor value={f.password} onChange={password => setF({
            ...f,
            password,
            confirm_password: password
          })} placeholder="Leave blank to keep the current password" /></label>
      <div className="mail-setting-list"><h3>Grommunio access</h3>{toggle('allow_smtp', 'SMTP sending', 'Allow this account to send mail.')}{toggle('allow_imap', 'IMAP and POP', 'Allow desktop and mobile mail clients.')}{toggle('allow_web', 'Grommunio Web', 'Allow login to webmail.')}{toggle('allow_dav', 'CalDAV and CardDAV', 'Allow calendar and contact synchronisation.')}{toggle('allow_eas', 'ActiveSync', 'Allow Exchange ActiveSync mobile access.')}</div>
    </>}
    {error && <div className="form-error">{error}</div>}<footer><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></footer>
  </form></Drawer>;
}
