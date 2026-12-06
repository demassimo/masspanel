import { date, label } from './format.js';
export default function SiteChecks({
  data,
  busy,
  act,
  verify
}) {
  return <>      <div className="health-site-grid">{data.sites.map(site => <section className="health-site" key={site.domain} aria-label={`Health of ${site.domain}`}><header><h3>{site.domain}</h3><span className={`health-badge ${label(site) === 'Reachable' ? 'good' : 'attention'}`}>{label(site)}</span></header>
        <div className="health-numbers"><div><strong>{site.availability === null ? '—' : `${site.availability}%`}</strong><small>Successful samples · 24h</small></div><div><strong>{site.average_ms === null ? '—' : `${site.average_ms} ms`}</strong><small>Mean probe time · 24h</small></div></div>
        <div className="health-history" role="img" aria-label={`${site.domain}: recent availability samples, oldest to newest`}>{site.history.length ? site.history.map((sample, i) => <span key={`${sample.stamp}-${i}`} className={sample.state} title={`${date(sample.stamp)} · ${sample.state === 'up' ? 'Reachable' : 'Failed'}${sample.latency_ms !== null ? ` · ${sample.latency_ms} ms` : ''}`} />) : <p>No samples yet. Checks start automatically.</p>}</div>
        <p>{site.last?.detail || 'Waiting for the first check.'}</p><small>{site.samples} samples in 24 hours · Last: {date(site.last?.stamp)}{site.last?.cert_days != null ? ` · TLS certificate: ${site.last.cert_days} days remaining` : ''}</small>
        <div className="ops-actions"><button disabled={busy || !site.enabled || !!site.suspended} onClick={() => act('check', site.domain)}>Check {site.domain}</button><button disabled={busy} onClick={() => act(site.enabled ? 'pause' : 'resume', site.domain)}>{site.enabled ? 'Pause' : 'Resume'} monitoring</button></div>
        <details><summary>Recent samples</summary><ol className="health-samples">{site.history.slice().reverse().map((sample, i) => <li key={`${sample.stamp}-${i}`}><time>{date(sample.stamp)}</time><b>{sample.state === 'up' ? 'Reachable' : 'Failed'}</b><span>{sample.latency_ms == null ? '—' : `${sample.latency_ms} ms`}</span></li>)}</ol></details>
      </section>)}</div>{!data.sites.length ? <p>Add a website to start automatic monitoring.</p> : null}<p className="health-note">{data.note}</p>
      <details className="health-incidents"><summary>Incident history · {data.incidents.filter(i => !i.resolved_at).length} open</summary>{data.incidents.length ? data.incidents.map(incident => <div className="ops-row" key={incident.id}><div><strong>{incident.domain}</strong><p>{incident.detail}</p><small>Detected {date(incident.opened_at)}{incident.resolved_at ? ` · Recovered ${date(incident.resolved_at)}` : ''}</small></div><span className="health-badge">{incident.resolved_at ? 'Recovered' : 'Open'}</span></div>) : <p>No incidents recorded. An incident opens after three consecutive failed checks.</p>}</details>
</>;
}
