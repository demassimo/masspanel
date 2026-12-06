import { useState, useEffect } from 'react';
import { api } from '../../lib/api.js';
import { preferredDomain } from '../../lib/domainContext.js';
import Notice from '../../components/ui/Notice.jsx';
import Status from '../../components/ui/Status.jsx';
export default function EmailDiagnostics({
  session
}) {
  const [domains, setDomains] = useState([]),
    [domain, setDomain] = useState(''),
    [selector, setSelector] = useState('auto'),
    [result, setResult] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  useEffect(() => {
    api('/mail/domains').then(r => {
      setDomains(r.domains);
      setDomain(preferredDomain(r.domains));
    }).catch(e => setError(e.message));
  }, []);
  async function run(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setResult(null);
    try {
      setResult(await api('/mail/diagnostics', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          domain,
          selector
        })
      }));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="ops-card"><h2>Email DNS diagnostics</h2><p>Check records used to route and authenticate email. These checks do not send messages.</p><Notice tone="error">{error}</Notice><form onSubmit={run}><label>Mail domain<select value={domain} onChange={e => {
          setDomain(e.target.value);
          setResult(null);
        }}>{domains.map(d => <option key={d.domain}>{d.domain}</option>)}</select></label><label>DKIM selector<input value={selector} onChange={e => setSelector(e.target.value)} required maxLength={63} /></label><button className="primary" disabled={busy || !domain}>{busy ? 'Checking…' : 'Check email DNS'}</button></form>{result?.checks.map((check, i) => <div className="ops-row" key={i}><div><strong>{check.name}</strong><p>{check.detail} {check.status !== 'pass' ? check.action : ''}</p></div><Status tone={check.status === 'pass' ? 'success' : 'warning'}>{check.status}</Status></div>)}{result?.limitations.map(note => <p key={note}>{note}</p>)}</section>;
}
