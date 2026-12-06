import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function CreateMailDomain({
  session,
  users,
  onClose,
  onDone
}) {
  const availableClients = users.filter(user => user.panel_role === 'client' && user.panel_active !== false && Number(user.domain_count || 0) > 0);
  const [f, setF] = useState({
    domain: '',
    owner: session.role === 'admin' ? availableClients[0]?.username || '' : session.system_username || ''
  });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api('/mail/domains', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify(f)
      });
      onDone();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }
  return <Drawer title="Add mail-only subdomain" onClose={onClose}><form onSubmit={submit}>
    <div className="mailbox-address-preview"><small>Email namespace</small><b>{f.domain || 'accounts.example.com'}</b><span>This creates a Grommunio email domain and maps its DNS records into the owned parent zone. It does not create a website.</span></div>
    <label>Mail-only subdomain<input name="domain" value={f.domain} onChange={e => setF({
          ...f,
          domain: e.target.value
        })} placeholder="accounts.example.com" required /></label>
    {session.role === 'admin' && <label>Client<select name="owner" value={f.owner} onChange={e => setF({
          ...f,
          owner: e.target.value
        })} required><option value="">Select a client with a website</option>{availableClients.map(u => <option key={u.username} value={u.username}>{u.username}</option>)}</select></label>}
    <p className="field-help">The subdomain must sit below one of this client's hosted website domains. Its records are saved in that parent DNS zone, while its MX points to the central mail server.</p>
    {error && <div className="form-error">{error}</div>}
    <footer><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>{busy ? 'Adding…' : 'Add mail-only domain'}</button></footer>
  </form></Drawer>;
}
