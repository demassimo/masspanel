import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
import Notice from '../../components/ui/Notice.jsx';
export function CreateWebsite({
  session,
  users,
  onClose,
  onDone
}) {
  const clients = users.filter(u => u.panel_role === 'client');
  const [step, setStep] = useState(0),
    [domain, setDomain] = useState(''),
    [owner, setOwner] = useState(session.role === 'admin' ? '' : session.system_username || '');
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  async function submit(e) {
    e.preventDefault();
    if (!step) {
      setStep(1);
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api('/domains', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          domain,
          owner
        })
      });
      onDone(domain);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <Drawer title="Add website" onClose={() => {
    if (!busy) onClose();
  }}><ol className="step-list"><li aria-current={step === 0 ? 'step' : undefined}>1. Website details</li><li aria-current={step === 1 ? 'step' : undefined}>2. Review & create</li></ol><form onSubmit={submit}>
 {step === 0 ? <><label>Website domain<input name="domain" autoComplete="off" placeholder="example.com" value={domain} onChange={e => setDomain(e.target.value.trim().toLowerCase())} pattern="[A-Za-z0-9.-]+\.[A-Za-z]{2,}" required /></label>{session.role === 'admin' ? <label>Client<select aria-label="Client" required value={owner} onChange={e => setOwner(e.target.value)}><option value="">Select client</option>{clients.map(u => <option key={u.username} value={u.username}>{u.panel_username || u.username}</option>)}</select></label> : null}{session.role === 'admin' && !clients.length ? <Notice>Create a client in Clients before adding a website.</Notice> : null}</> : <><dl className="resource-facts"><div><dt>Website</dt><dd>{domain}</dd></div><div><dt>Client</dt><dd>{owner}</dd></div></dl><p>MassPanel will create the website, local DNS zone and mail domain. Automatic traffic collection and default backup scheduling follow in the background.</p><Notice>Point public DNS to this server and configure trusted HTTPS before sharing the website. Creating the site does not prove it is reachable.</Notice></>}
 <Notice tone="error">{error}</Notice><footer><button type="button" disabled={busy} onClick={() => step ? setStep(0) : onClose()}>{step ? 'Back' : 'Cancel'}</button><button type="submit" className="primary" disabled={busy || !owner}>{busy ? 'Creating website…' : step ? 'Create website' : 'Next'}</button></footer></form></Drawer>;
}
