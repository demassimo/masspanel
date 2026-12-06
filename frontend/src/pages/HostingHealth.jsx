import React, { useEffect, useState } from 'react';
import { api } from '../legacy.jsx';
import '../health.css';

const date = value => value ? new Date(value * 1000).toLocaleString() : 'Not checked yet';
const label = site => site.suspended ? 'Suspended' : !site.enabled ? 'Paused' : !site.last ? 'Waiting' : Date.now()/1000-site.last.stamp > 1800 ? 'Overdue' : site.last.state === 'up' ? 'Reachable' : 'Needs attention';

export default function HostingHealth({session}) {
  const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[notice,setNotice]=useState('');
  useEffect(()=>{
    let active=true;const controller=new AbortController();
    const refresh=()=>api('/hosting-health',{signal:controller.signal}).then(r=>{if(active){setData(r);setError('');}}).catch(e=>{if(active)setError(e.message);});
    refresh();const timer=setInterval(()=>{if(document.visibilityState==='visible')refresh();},15000);
    return ()=>{active=false;controller.abort();clearInterval(timer);};
  },[]);
  useEffect(()=>{ if(data && window.location.hash==='#hosting-health'){document.getElementById('hosting-health')?.scrollIntoView();window.history.replaceState(null,'',window.location.pathname);} },[data]);
  async function act(action,domain) {
    setBusy(true);setError('');setNotice('');
    try {setData(await api('/hosting-health/control',{method:'POST',csrf:session.csrf,body:JSON.stringify({action,domain})}));setNotice(action==='check'?'Check queued for the next worker run.':'Health preferences updated.');}
    catch(e){setError(e.message);}finally{setBusy(false);}
  }
  async function verify(id) {
    setBusy(true);setError('');setNotice('');
    try {await api(`/backups/${id}/verify`,{method:'POST',csrf:session.csrf,body:'{}'});setData(await api('/hosting-health'));setNotice('Restore test queued. Live website files will stay in place.');}
    catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const reachable=data?.sites.filter(site=>label(site)==='Reachable').length || 0;
  return <article className="ops-card hosting-health" id="hosting-health"><div className="health-heading"><div><span className="health-eyebrow">Automatic care</span><h2>Hosting health</h2><p>See what is reachable, catch trouble early, and check that backups can be restored.</p></div>{data?<span className="health-summary">{reachable} / {data.sites.length} sites reachable</span>:null}</div>
    {error?<p className="form-error" role="alert">{error}</p>:null}{notice?<p className="health-notice" role="status">{notice}</p>:null}
    {!data?<p role="status">Loading health history…</p>:<>
      <div className="health-site-grid">{data.sites.map(site=><section className="health-site" key={site.domain} aria-label={`Health of ${site.domain}`}><header><h3>{site.domain}</h3><span className={`health-badge ${label(site)==='Reachable'?'good':'attention'}`}>{label(site)}</span></header>
        <div className="health-numbers"><div><strong>{site.availability===null?'—':`${site.availability}%`}</strong><small>Successful samples · 24h</small></div><div><strong>{site.average_ms===null?'—':`${site.average_ms} ms`}</strong><small>Mean probe time · 24h</small></div></div>
        <div className="health-history" role="img" aria-label={`${site.domain}: recent availability samples, oldest to newest`}>{site.history.length?site.history.map((sample,i)=><span key={`${sample.stamp}-${i}`} className={sample.state} title={`${date(sample.stamp)} · ${sample.state==='up'?'Reachable':'Failed'}${sample.latency_ms!==null?` · ${sample.latency_ms} ms`:''}`} />):<p>No samples yet. Checks start automatically.</p>}</div>
        <p>{site.last?.detail || 'Waiting for the first check.'}</p><small>{site.samples} samples in 24 hours · Last: {date(site.last?.stamp)}{site.last?.cert_days!=null?` · TLS certificate: ${site.last.cert_days} days remaining`:''}</small>
        <div className="ops-actions"><button disabled={busy||!site.enabled||!!site.suspended} onClick={()=>act('check',site.domain)}>Check {site.domain}</button><button disabled={busy} onClick={()=>act(site.enabled?'pause':'resume',site.domain)}>{site.enabled?'Pause':'Resume'} monitoring</button></div>
        <details><summary>Recent samples</summary><ol className="health-samples">{site.history.slice().reverse().map((sample,i)=><li key={`${sample.stamp}-${i}`}><time>{date(sample.stamp)}</time><b>{sample.state==='up'?'Reachable':'Failed'}</b><span>{sample.latency_ms==null?'—':`${sample.latency_ms} ms`}</span></li>)}</ol></details>
      </section>)}</div>{!data.sites.length?<p>Add a website to start automatic monitoring.</p>:null}<p className="health-note">{data.note}</p>
      <details className="health-incidents"><summary>Incident history · {data.incidents.filter(i=>!i.resolved_at).length} open</summary>{data.incidents.length?data.incidents.map(incident=><div className="ops-row" key={incident.id}><div><strong>{incident.domain}</strong><p>{incident.detail}</p><small>Detected {date(incident.opened_at)}{incident.resolved_at?` · Recovered ${date(incident.resolved_at)}`:''}</small></div><span className="health-badge">{incident.resolved_at?'Recovered':'Open'}</span></div>):<p>No incidents recorded. An incident opens after three consecutive failed checks.</p>}</details>
      <section className="health-section"><h3>Mail connections and identity</h3><p>Hourly checks of local SMTP and IMAP greetings and trusted TLS certificates. These checks do not send email or prove inbox delivery.</p>{data.mail?<><small>Last checked: {date(data.mail.checked_at)}</small>{data.mail.checks.map(check=><div className="ops-row" key={check.name}><div><strong>{check.name}</strong><p>{check.detail}</p></div><span className={`health-badge ${check.status==='pass'?'good':'attention'}`}>{check.status}</span></div>)}</>:<p>Waiting for the first mail service check.</p>}</section>
      <section className="health-section"><div className="health-heading"><div><h3>Backup restore rehearsals</h3><p>Restore the latest website-file backup into a private temporary directory, then compare every restored file's checksum. Nothing is executed.</p></div><button disabled={busy} onClick={()=>act(data.automatic_drills?'drills_off':'drills_on')}>{data.automatic_drills?'Pause automatic tests':'Enable automatic tests'}</button></div>
        <p className="health-note">One queued test runs at a time. Limits: 2 GiB, 50,000 entries, regular files and directories. Links, large archives and interrupted tests need attention. These tests cover local website files; database, mailbox, off-server recovery and application startup require separate rehearsals. A pass verifies archive readability, not that it contains every file your application needs.</p>
        {!data.drills.length?<p>Create a website backup to run the first restore rehearsal.</p>:data.drills.map(item=><div className="ops-row health-drill" key={item.id}><div><strong>{item.domain}</strong><p>{item.detail || 'Latest backup is waiting for its first test.'}</p><small>Backup #{item.id} · {item.created_at} · Test: {date(item.checked_at)}{item.files!=null?` · ${item.files} files`:''}</small>{item.sha256?<details><summary>Archive fingerprint</summary><code>{item.sha256}</code></details>:null}</div><div className="ops-actions"><span className={`health-badge ${item.status==='passed'?'good':'attention'}`}>{item.status || 'waiting'}</span><button disabled={busy||item.status==='running'||item.status==='queued'} onClick={()=>verify(item.id)}>Test restore for {item.domain}</button></div></div>)}
        {!data.automatic_drills?<p>Automatic scheduling is paused. Already queued and manually requested tests still run.</p>:null}
      </section>
    </>}
  </article>;
}
