import React, { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import '../../operations.css';
export default function AutomationPage({
  session
}) {
  const [data, setData] = useState(null);
  const [name, setName] = useState('');
  const [days, setDays] = useState(90);
  const [scopes, setScopes] = useState(['sites:read']);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [url, setUrl] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [secret, setSecret] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function load() {
    const result = await api('/automation');
    setData(result);
  }
  useEffect(() => {
    load().catch(e => setError(e.message));
  }, []);
  async function run(path, body, method = 'POST') {
    setBusy(true);
    setError('');
    setSecret('');
    try {
      const r = await api(path, {
        method,
        csrf: session.csrf,
        body: JSON.stringify(body)
      });
      setSecret(r.token || r.signing_secret || '');
      setPassword('');
      setCode('');
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="operations-page"><header><h1>Automation</h1><p>Connect your hosting tools with scoped credentials and signed event notifications.</p></header>
    {error ? <p role="alert" className="form-error">{error}</p> : null}
    {secret ? <article className="ops-card" role="status"><h2>Save this secret now</h2><p>It will not be shown again. Store it in your integration’s secret manager.</p><code className="ops-secret">{secret}</code><button onClick={() => setSecret('')}>I have saved it</button></article> : null}
    <article className="ops-card"><h2>Confirm your identity</h2><label>Current password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} /></label><label>Authenticator or recovery code, if enabled<input autoComplete="one-time-code" value={code} onChange={e => setCode(e.target.value)} /></label><p>Required when creating credentials or changing the webhook.</p></article>
    <article className="ops-card"><h2>API tokens</h2><form onSubmit={e => {
        e.preventDefault();
        run('/automation/tokens', {
          name,
          days,
          scopes,
          password,
          code
        });
      }}><label>Token name<input value={name} onChange={e => setName(e.target.value)} required maxLength={80} /></label><label>Expires after days<input type="number" min="1" max="365" value={days} onChange={e => setDays(Number(e.target.value))} required /></label><fieldset><legend>Allowed actions</legend>{data?.scopes.map(scope => <label key={scope}><span><input style={{
                width: 'auto'
              }} type="checkbox" checked={scopes.includes(scope)} onChange={e => setScopes(current => e.target.checked ? [...current, scope] : current.filter(s => s !== scope))} /> {scope}</span></label>)}</fieldset><button className="primary" disabled={busy || !password || !scopes.length}>Create token</button></form>
      <p>Administrator tokens apply across all hosted accounts. Provisioning currently supports creating a domain for an existing client.</p>
      {data?.tokens.map(token => <div className="ops-row" key={token.id}><div><strong>{token.name}</strong><p>{token.scopes.join(', ')} · Expires {new Date(token.expires_at * 1000).toLocaleDateString()}</p></div><button disabled={busy} onClick={() => run(`/automation/tokens/${token.id}`, {}, 'DELETE')}>Revoke</button></div>)}
    </article>
    <article className="ops-card"><h2>Signed webhook</h2><p>{data?.webhook ? `Configured: ${data.webhook.enabled ? 'enabled' : 'disabled'}` : 'Not configured'}. Notifications cover alert changes and completed provisioning jobs.</p><form onSubmit={e => {
        e.preventDefault();
        run('/automation/webhook', {
          url,
          enabled,
          password,
          code
        }, 'PUT');
      }}><label>HTTPS endpoint<input type="url" value={url} onChange={e => setUrl(e.target.value)} required placeholder="https://your-service.example/events" /></label><label><span><input style={{
              width: 'auto'
            }} type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} /> Enable deliveries</span></label><button className="primary" disabled={busy || !password}>Save and rotate signing secret</button></form><p>Retries are bounded. Undelivered events after eight attempts: {data?.failed_deliveries ?? '…'}.</p></article>
    <article className="ops-card"><h2>Provisioning jobs</h2><p>The worker processes queued jobs once. Interrupted jobs require operator review before another attempt.</p>{data?.jobs.length ? data.jobs.map(job => <div className="ops-row" key={job.id}><code>{job.id}</code><span className="ops-tag">{job.status}</span></div>) : <p>No jobs yet.</p>}</article>
  </section>;
}
