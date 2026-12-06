import React, { useEffect, useState } from 'react';
import { api } from '../legacy.jsx';
import { navigate } from '../app/routes.js';
import '../operations.css';
import HostingHealth from './HostingHealth.jsx';

export default function OperationsPage({ session }) {
  const [data, setData] = useState(null);
  const [alerts, setAlerts] = useState(null);
  const [maintenance, setMaintenance] = useState(null);
  const [domains, setDomains] = useState([]);
  const [domain, setDomain] = useState('');
  const [diagnostics, setDiagnostics] = useState(null);
  const [selector,setSelector]=useState('auto');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [clients, setClients] = useState([]);
  const [siteName, setSiteName] = useState('');
  const [owner, setOwner] = useState('');
  const [created, setCreated] = useState('');
  useEffect(() => {
    api('/onboarding').then(setData).catch(e => setError(e.message));
    if (session.features?.mail !== false) api('/mail/domains').then(r => { setDomains(r.domains); setDomain(r.domains[0]?.domain || ''); }).catch(e => setError(e.message));
    if (session.role === 'admin') {
      api('/users').then(r => { const items=r.users.filter(u => u.panel_role === 'client' && u.panel_active).map(u => ({username:u.panel_username,system_username:u.username})); setClients(items);setOwner(items[0]?.system_username || ''); }).catch(e => setError(e.message));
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
  async function createSite(event) {
    event.preventDefault();setBusy(true);setError('');setCreated('');
    try {
      await api('/domains', {method:'POST',csrf:session.csrf,body:JSON.stringify({domain:siteName,owner})});
      setCreated(siteName);setSiteName('');
      const [next,mail]=await Promise.all([api('/onboarding'),api('/mail/domains')]);
      setData(next);setDomains(mail.domains);setDomain(mail.domains[0]?.domain || '');
    } catch(e) {setError(e.message);} finally {setBusy(false);}
  }
  return <section className="operations-page"><header><h1>Getting started</h1><p>Set up your first site, check your email configuration and keep track of what needs attention.</p></header>
    {error ? <p role="alert" className="form-error">{error}</p> : null}
    {session.role === 'admin' ? <article className="ops-card"><h2>Launch a website</h2><p>One place to start: choose a client, add their domain, then finish public DNS and HTTPS.</p>
      <div className="ops-row"><div><strong>1. Keep each client separate</strong><p>{clients.length ? `${clients.length} active client accounts available.` : 'Create the first client account before adding a website.'}</p></div><button onClick={() => navigate('users')}>Manage clients</button></div>
      <h3>2. Add the website</h3><form onSubmit={createSite}><label>Client account<select aria-label="Website client account" value={owner} onChange={e=>setOwner(e.target.value)}>{clients.map(client=><option key={client.username} value={client.system_username}>{client.username}</option>)}</select></label><label>Website domain<input value={siteName} onChange={e=>setSiteName(e.target.value.trim())} placeholder="example.com" autoComplete="off" required /></label><button className="primary" disabled={busy || !owner || !siteName}>{busy?'Creating website…':'Create website'}</button></form>
      <p>MassPanel creates the website, local DNS zone and mail domain. Traffic collection starts automatically; default backup scheduling is queued. Public DNS at your registrar still needs to point here.</p>
      {created ? <p role="status">{created} was created. Complete DNS and HTTPS below before sharing it.</p> : null}
      <h3>3. Finish and open</h3><div className="ops-actions"><button onClick={()=>navigate('dns')}>Check DNS</button><button onClick={()=>navigate('ssl')}>Set up HTTPS</button><button onClick={()=>navigate('email')}>Create mailboxes</button><button onClick={()=>navigate('analytics')}>View website analytics</button></div>
      <p>Open any hosted website at <strong>/masspanel</strong> to reach the secure panel. {data?.panel_url ? <a href={data.panel_url}>Open your panel address</a> : <button onClick={()=>navigate('settings')}>Set the public panel URL</button>}</p>
    </article> : null}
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
    {session.role === 'admin' ? <HostingHealth session={session} /> : null}
    {session.features?.mail !== false ? <article className="ops-card"><h2>Email DNS diagnostics</h2><form onSubmit={e => { e.preventDefault(); run('/mail/diagnostics', { domain, selector }, setDiagnostics); }}><label>Mail domain<select value={domain} onChange={e => { setDomain(e.target.value); setDiagnostics(null); }}>{domains.map(d => <option key={d.domain}>{d.domain}</option>)}</select></label><label>DKIM selector<input aria-label="DKIM selector" value={selector} onChange={e=>setSelector(e.target.value)} placeholder="auto, mail, x, or your selector" maxLength={63} required /></label><button className="primary" disabled={busy || !domain}>{busy ? 'Checking…' : 'Check email DNS'}</button></form>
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
