import React, { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import '../operations.css';

export default function AccountSecurityPage({ session }) {
  const [status, setStatus] = useState(null);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [enrollment, setEnrollment] = useState(null);
  const [recovery, setRecovery] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function load() { setStatus(await api('/account/security')); }
  useEffect(() => { load().catch(e => setError(e.message)); }, []);
  async function action(path, body, method = 'POST') {
    setBusy(true); setError('');
    try {
      const result = await api(path, { method, csrf: session.csrf, body: JSON.stringify(body) });
      if (result.secret) { setEnrollment(result); setCode(''); }
      if (result.recovery_codes) { setRecovery(result.recovery_codes); setEnrollment(null); }
      setPassword(''); setCode('');
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <section className="operations-page">
    <header><h1>Account security</h1><p>Protect your sign-in and control which devices have access.</p></header>
    {error ? <p role="alert" className="form-error">{error}</p> : null}
    <article className="ops-card"><h2>Two-factor authentication</h2>
      <p>{status ? status.mfa_enabled ? `Enabled · ${status.recovery_remaining} recovery codes remaining` : 'Not enabled' : 'Loading…'}</p>
      {enrollment ? <form onSubmit={e => { e.preventDefault(); action('/account/security/confirm', { code }); }}>
        <p>Add a time-based account in your authenticator using this setup key. Keep the key private.</p>
        <code className="ops-secret">{enrollment.secret}</code>
        <label>Six-digit authenticator code<input autoComplete="one-time-code" inputMode="numeric" value={code} onChange={e => setCode(e.target.value)} required /></label>
        <button className="primary" disabled={busy}>Confirm authenticator</button>
      </form> : <form onSubmit={e => { e.preventDefault(); action('/account/security/enroll', { password, code }); }}>
        <label>Current password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
        {status?.mfa_enabled ? <label>Authenticator or recovery code<input autoComplete="one-time-code" value={code} onChange={e => setCode(e.target.value)} required /></label> : null}
        <div className="ops-actions"><button className="primary" disabled={busy || !status}>{status?.mfa_enabled ? 'Replace authenticator' : 'Set up authenticator'}</button>
        {status?.mfa_enabled ? <button type="button" disabled={busy || !password || !code} onClick={() => action('/account/security/disable', { password, code })}>Disable two-factor</button> : null}</div>
      </form>}
      {recovery.length ? <div role="status"><h3>Save your recovery codes now</h3><p>Each code works once. Store them somewhere safe outside this server. They will not be shown again.</p><pre className="ops-secret">{recovery.join('\n')}</pre><button onClick={() => setRecovery([])}>I have saved these codes</button></div> : null}
    </article>
    <article className="ops-card"><h2>Signed-in devices</h2><p>Revoking a session takes effect on its next request.</p>
      {status?.sessions.map(device => <div className="ops-row" key={device.id}><div><strong>{device.current ? 'This device' : device.user_agent || 'Unknown device'}</strong><p>{device.remote_addr} · Last active {new Date(device.last_seen * 1000).toLocaleString()}</p></div>
        <button disabled={busy} onClick={async () => { await action(`/account/sessions/${device.id}`, {}, 'DELETE'); if (device.current) window.location.reload(); }}>Sign out</button></div>)}
      <button disabled={busy || !status} onClick={async () => { await action('/account/sessions/all', {}, 'DELETE'); window.location.reload(); }}>Sign out everywhere</button>
    </article>
  </section>;
}
