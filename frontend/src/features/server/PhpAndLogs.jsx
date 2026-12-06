export default function PhpAndLogs({
  overview,
  session,
  PhpDomainCard,
  load,
  openLogs
}) {
  return <section className="tools-panel"><header><div><h2>PHP and website logs</h2><p>Manage PHP where included and inspect Nginx traffic or errors.</p></div></header><div className="php-domain-grid">{overview.domains.map(domain => session.role === 'admin' || session.features?.php !== false ? <PhpDomainCard key={domain.domain} domain={domain} session={session} onSaved={load} onLogs={openLogs} /> : <article className="php-domain-card" key={domain.domain}><header><div><b>{domain.domain}</b><small>Website logs</small></div></header><footer><button className="secondary" onClick={() => openLogs(domain.domain)}>View logs</button></footer></article>)}{!overview.domains.length && <div className="empty">Create a website to inspect logs.</div>}</div></section>;
}
