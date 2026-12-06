import React, { useEffect, useState } from 'react';
import { api } from '../legacy.jsx';
import { navigate } from '../app/routes.js';
import '../operations.css';

export default function OperationsPage({ session }) {
  const [data, setData] = useState(null);
  const [alerts, setAlerts] = useState(null);
  const [maintenance, setMaintenance] = useState(null);
  const [domains, setDomains] = useState([]);
  const [domain, setDomain] = useState('');
  const [diagnostics, setDiagnostics] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api('/onboarding').then(setData).catch(e => setError(e.message));
    if (session.features?.mail !== false) api('/mail/domains').then(r => { setDomains(r.domains); setDomain(r.domains[0]?.domain || ''); }).catch(e => setError(e.message));
    if (session.role === 'admin') {
      api('/operations/alerts').then(setAlerts).catch(e => setError(e.message));
      api('/maintenance').then(setMaintenance).catch(e => setError(e.message));
    }
  }, [session.role, session.features?.mail]);
  useEffect(() => {
    if (session.role !== 'admin') return;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') api('/maintenance').then(setMaintenance).catch(e => setError(e.message));
    }, 15000);
    return () => clearInterval(timer);
  }, [session.role]);
  async function run(path, body, setter) {
    setBusy(true); setError('');
    try { setter(await api(path, { method: 'POST', csrf: session.csrf, body: JSON.stringify(body) })); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <section className="operations-page"><header><h1>Getting started</h1><p>Set up your first site, check your email configuration and keep track of what needs attention.</p></header>
    {error ? <p role="alert" className="form-error">{error}</p> : null}
    {session.role === 'admin' ? <article className="ops-card"><h2>Automatic maintenance</h2>
      <p>MassPanel handles routine work in the background. Due jobs start within five minutes. Pausing website backup setup leaves existing schedules running; change those in Backups.</p>
      {!maintenance ? <p>Loading maintenance status…</p> : maintenance.jobs.map(job => <div className="ops-row" key={job.name}>
        <div><strong>{job.label}</strong><p>{job.detail || 'Ready for its first automatic run.'}</p>
          <small>Last run: {job.last_run ? new Date(job.last_run * 1000).toLocaleString() : 'Not yet'} · Next: {!job.enabled ? 'Paused' : job.next_run ? new Date(job.next_run * 1000).toLocaleString() : 'Queued'}</small></div>
        <div className="ops-actions"><span className="ops-tag">{!job.enabled ? 'paused' : job.status}</span>
          <button disabled={busy || job.status === 'running'} onClick={() => run(`/maintenance/${job.name}`, { action: job.enabled ? 'pause' : 'resume' }, setMaintenance)}>{job.enabled ? 'Pause' : 'Resume'}</button>
          <button disabled={busy || !job.enabled || job.status === 'running'} onClick={() => run(`/maintenance/${job.name}`, { action: 'run' }, setMaintenance)}>Queue now</button>
        </div></div>)}
      <p>{maintenance?.backup_scope}</p>
      <p>Certificate renewal uses Certbot where configured. Destructive cleanup, restores and application upgrades require an administrator.</p>
    </article> : null}
    <article className="ops-card"><h2>Your setup checklist</h2>
      <div className="ops-row"><div><strong>Protect your account</strong><p>{data?.mfa_enabled ? 'Two-factor authentication is enabled.' : 'Add an authenticator and save recovery codes.'}</p></div><button onClick={() => navigate('account')}>Account security</button></div>
      {!data ? <p>Loading your setup…</p> : !data.domains.length ? <div><p>No websites yet. Start by adding your domain.</p><button className="primary" onClick={() => navigate('websites')}>Add your first website</button></div> : data.domains.map(site => <div key={site.domain}><h3>{site.domain}</h3>{site.steps.map(step => <div className="ops-row" key={step.label}><span>{step.done ? '✓' : '○'} {step.label}</span><button onClick={() => navigate(step.page)}>{step.done ? 'Review' : 'Set up'}</button></div>)}</div>)}
      <p>{data?.note}</p>
    </article>
    {session.features?.mail !== false ? <article className="ops-card"><h2>Email DNS diagnostics</h2><form onSubmit={e => { e.preventDefault(); run('/mail/diagnostics', { domain }, setDiagnostics); }}><label>Mail domain<select value={domain} onChange={e => { setDomain(e.target.value); setDiagnostics(null); }}>{domains.map(d => <option key={d.domain}>{d.domain}</option>)}</select></label><button className="primary" disabled={busy || !domain}>{busy ? 'Checking…' : 'Check email DNS'}</button></form>
      {diagnostics?.checks.map((check, i) => <div key={`${check.name}-${i}`} className="ops-row"><div><strong>{check.name}</strong><p>{check.detail} {check.status !== 'pass' ? check.action : ''}</p></div><span className="ops-tag">{check.status}</span></div>)}
      {diagnostics?.limitations.map(note => <p key={note}>{note}</p>)}
    </article> : null}
    {session.role === 'admin' ? <article className="ops-card"><h2>Server alerts</h2><p>{alerts?.last_monitor_run ? `Last checked ${new Date(alerts.last_monitor_run * 1000).toLocaleString()}` : 'No monitoring run recorded yet.'}</p><div className="ops-actions"><button disabled={busy} onClick={() => run('/operations/check', {}, setAlerts)}>Check now</button><a href="/api/operations/support-bundle" download>Download private support summary</a></div>
      {alerts?.alerts.filter(a => !a.resolved_at).map(alert => <div className="ops-row" key={alert.key}><strong>{alert.summary}</strong><span className="ops-tag">{alert.severity}</span></div>)}
      {alerts?.last_monitor_run && !alerts.alerts.some(a => !a.resolved_at) ? <p>No active alerts from the last check.</p> : null}
      <p>Enable signed webhook notifications in Automation. Checks cover disk pressure, failed backup schedules and critical services.</p>
    </article> : null}
  </section>;
}
