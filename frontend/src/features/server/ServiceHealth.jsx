export default function ServiceHealth({
  overview
}) {
  return <section className="tools-panel"><header><div><h2>Service health</h2><p>Live state of the core website, database and Grommunio services.</p></div></header><div className="service-chip-grid">{overview.services.map(service => <span key={service.name} className={service.state === 'active' ? 'is-active' : 'is-warning'}><i />{service.name}<b>{service.state}</b></span>)}</div></section>;
}
