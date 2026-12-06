import React, { useEffect, useMemo, useRef, useState } from 'react';
import countries from '../data/world-countries.json';
import { countryName, outcomeName, sum, filterEvents, grouped, eventsCsv } from './model.js';

const number = n => new Intl.NumberFormat().format(n);
const time = stamp => new Date(stamp * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
const initial = { country: 'all', source: 'all', outcome: 'all', attention: false, cursor: 47, query: '' };

function CountryMap({ events, country, onSelect, onHover, zoom }) {
  const counts = useMemo(() => new Map(grouped(events, 'country')), [events]);
  const max = Math.max(1, ...counts.values());
  return <svg viewBox="0 0 720 288" style={{width: `${zoom * 100}%`, maxHeight: zoom === 1 ? '330px' : 'none'}} className="atlas-map" aria-label="Country activity map. Use the location selector for a searchable keyboard alternative." role="group">
    <defs><pattern id="atlas-grid" width="60" height="60" patternUnits="userSpaceOnUse"><path d="M 60 0 L 0 0 0 60" fill="none" stroke="#e8eff4" strokeWidth=".5" /></pattern></defs>
    <rect width="720" height="288" fill="url(#atlas-grid)" />
    {countries.map(item => { const count = counts.get(item.code) || 0; return <path key={item.code} d={item.path} fill={country === item.code ? '#eab04e' : count ? `hsl(174 65% ${76 - 43 * Math.log1p(count) / Math.log1p(max)}%)` : '#e0edf2'}
      className={country === item.code ? 'atlas-country selected' : 'atlas-country'} role="button" tabIndex={count || country === item.code ? 0 : -1}
      aria-label={`${item.name}: ${number(count)} events`} aria-pressed={country === item.code}
      onPointerEnter={() => onHover(item.code)} onPointerLeave={() => onHover(null)} onFocus={() => onHover(item.code)} onBlur={() => onHover(null)}
      onClick={() => onSelect(item.code)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(item.code); } }}>
      <title>{item.name}: {number(count)} events. Select to investigate.</title>
    </path>; })}
  </svg>;
}

function Connections({ events, filters, setFilters }) {
  // Ignore source/outcome filters for the graph, so all alternative branches stay reachable.
  const base = filterEvents(events, { ...filters, source: 'all', outcome: 'all' });
  const outcomes = grouped(base, 'outcome');
  const height = Math.max(210, outcomes.length * 50 + 20);
  const center = height / 2;
  function node(x, y, width, label, count, action, selected, key) {
    return <g key={key} className={`connection-node ${selected ? 'selected' : ''}`} role="button" tabIndex="0" aria-label={`${label}, ${number(count)} events`} aria-pressed={selected}
      onClick={action} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); action(); } }}>
      <rect x={x} y={y - 21} width={width} height="42" rx="8" /><text x={x + 12} y={y - 3}>{label}</text><text className="connection-count" x={x + 12} y={y + 12}>{number(count)} events</text>
    </g>;
  }
  return <svg className="connection-map" viewBox={`0 0 570 ${height}`} role="group" aria-label="Event relationships. Select a source or result to filter evidence.">
    {[['panel', center - 48], ['mail', center + 48]].map(([source, y]) => <g key={source}>
      <path className="connection-edge" d={`M 155 ${center} C 185 ${center},185 ${y},215 ${y}`} />
      {outcomes.map(([outcome], i) => { const n = sum(base.filter(e => e.source === source && e.outcome === outcome)); return n ? <path key={outcome} className={`connection-edge ${filters.source === source || filters.outcome === outcome ? 'active' : ''}`} strokeWidth={Math.min(5, 1 + Math.log1p(n) / 2)} d={`M 335 ${y} C 365 ${y},365 ${i * 50 + 30},395 ${i * 50 + 30}`}><title>{source} → {outcomeName(outcome)}: {n} events</title></path> : null; })}
    </g>)}
    {node(0, center, 155, filters.country === 'all' ? 'All locations' : countryName(filters.country).slice(0, 20), sum(base), () => setFilters(f => ({ ...f, country: 'all' })), filters.country !== 'all', 'root')}
    {['panel', 'mail'].map((source, i) => node(215, center + (i ? 48 : -48), 120, source === 'panel' ? 'Panel' : 'Mail filter', sum(base.filter(e => e.source === source)), () => setFilters(f => ({ ...f, source: f.source === source ? 'all' : source })), filters.source === source, source))}
    {outcomes.map(([outcome, count], i) => node(395, i * 50 + 30, 172, outcomeName(outcome), count, () => setFilters(f => ({ ...f, outcome: f.outcome === outcome ? 'all' : outcome })), filters.outcome === outcome, outcome))}
    {!outcomes.length ? <text x="395" y={center}>No recorded events</text> : null}
  </svg>;
}

export default function ActivityAtlas({ atlas, window, session, onReload }) {
  const [filters, setFilters] = useState(initial);
  const [hover, setHover] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState('');
  const evidence = useRef(null);
  const [page, setPage] = useState(0);
  useEffect(() => { setFilters(initial); setPlaying(false); }, [window]);
  useEffect(() => { setPlaying(false); }, [atlas.end]);
  useEffect(() => {
    if (!playing) return;
    const id = globalThis.setInterval(() => setFilters(f => ({ ...f, cursor: Math.min(47, f.cursor + 1) })), 650);
    return () => globalThis.clearInterval(id);
  }, [playing]);
  useEffect(() => { if (filters.cursor === 47) setPlaying(false); }, [filters.cursor]);
  useEffect(() => setPage(0), [filters, atlas]);
  const mapEvents = useMemo(() => filterEvents(atlas.events, filters, true), [atlas.events, filters]);
  const selected = useMemo(() => filterEvents(atlas.events, filters), [atlas.events, filters]);
  const locations = useMemo(() => grouped(atlas.events, 'country'), [atlas.events]);
  const timeline = useMemo(() => { const counts = Array(48).fill(0); for (const e of filterEvents(atlas.events, { ...filters, cursor: 47 })) counts[e.slot] += e.count; return counts; }, [atlas.events, filters]);
  const inspected = hover || filters.country;
  const inspectedEvents = inspected === 'all' ? mapEvents : mapEvents.filter(e => e.country === inspected);
  const sorted = useMemo(() => [...selected].sort((a, b) => b.slot - a.slot || b.count - a.count), [selected]);
  const geoKnown = sum(atlas.events.filter(e => !['ZZ', 'LOCAL'].includes(e.country)));
  const total = sum(atlas.events);
  const reviewBase = filterEvents(atlas.events, { ...filters, source: 'all', outcome: 'all', attention: false, query: '' });
  const failedLogin = sum(reviewBase.filter(e => e.source === 'panel' && e.action.startsWith('login') && e.attention));
  const mailReview = sum(reviewBase.filter(e => e.source === 'mail' && e.attention));
  function focus(changes) { setFilters(f => ({ ...f, ...changes })); evidence.current?.scrollIntoView({ block: 'start', behavior: 'auto' }); }
  async function upload(event) {
    event.preventDefault(); setUploading(true); setUploadMessage('');
    const form = event.currentTarget;
    try {
      const result = await fetch('/api/analytics/geoip', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRF-Token': session.csrf }, body: new FormData(form) });
      const body = await result.json();
      if (!result.ok) throw new Error(body.error || 'Database upload failed.');
      setUploadMessage('Local country database updated.'); form.reset(); onReload();
    } catch (error) { setUploadMessage(error.message); } finally { setUploading(false); }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([eventsCsv(sorted, atlas)], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'masspanel-activity-aggregates.csv'; link.click();
    globalThis.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <>
    <article className="atlas-surface">
      <div className="atlas-section-heading"><div><h2>Activity atlas</h2><p>Panel and mail events · approximate source countries</p></div>
        <div className="atlas-segment" aria-label="Event scope"><button aria-pressed={!filters.attention} onClick={() => setFilters(f => ({ ...f, attention: false }))}>All events</button><button aria-pressed={filters.attention} onClick={() => setFilters(f => ({ ...f, attention: true }))}>Needs review</button></div>
      </div>
      <div className="atlas-coverage"><span>{number(total)} recorded events</span><span>{total ? `${Math.round(100 * geoKnown / total)}%` : '0%'} geographically located</span><span>{number(sum(atlas.events.filter(e => e.country === 'ZZ')))} unknown</span><span>{number(sum(atlas.events.filter(e => e.country === 'LOCAL')))} private / local</span></div>
      {atlas.geo.status === 'ready' && /db[ -]?ip/i.test(atlas.geo.type || '') ? <p className="atlas-hint"><a href="https://db-ip.com" target="_blank" rel="noreferrer">IP Geolocation by DB-IP</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a> · Approximate country locations.</p> : null}
      {Object.values(atlas.truncated).some(Boolean) ? <p className="atlas-warning" role="status">High-volume window: showing the latest {number(atlas.source_limit)} events per source. Counts, map and replay describe this limited sample.</p> : null}
      {atlas.skipped ? <p className="atlas-warning">{atlas.skipped} records with invalid timestamps excluded.</p> : null}
      <div className="atlas-map-tools"><span>Hover to preview · select to investigate</span><div><button aria-label="Zoom out map" disabled={zoom === 1} onClick={() => setZoom(z => Math.max(1, z - .5))}>−</button><span>{Math.round(zoom * 100)}%</span><button aria-label="Zoom in map" disabled={zoom === 3} onClick={() => setZoom(z => Math.min(3, z + .5))}>+</button><button onClick={() => setZoom(1)}>Fit map</button></div></div>
      <div className="atlas-geography"><div className="atlas-canvas"><div className="atlas-map-viewport"><CountryMap zoom={zoom} events={mapEvents} country={filters.country} onHover={setHover} onSelect={country => { setHover(null); setFilters(f => ({ ...f, country: f.country === country ? 'all' : country })); }} /></div>
        <div className="atlas-legend"><span><i className="legend-empty" />No recorded events</span><span><i className="legend-gradient" />Fewer → more</span><span><i className="legend-selected" />Selected</span><small>Natural Earth · boundaries are approximate</small></div>
      </div><aside className="atlas-inspector" aria-label="Country details"><h3>{countryName(inspected)}</h3><strong>{number(sum(inspectedEvents))} <span>events</span></strong>
        <dl><div><dt>Panel</dt><dd>{number(sum(inspectedEvents.filter(e => e.source === 'panel')))}</dd></div><div><dt>Mail filter</dt><dd>{number(sum(inspectedEvents.filter(e => e.source === 'mail')))}</dd></div><div><dt>Needs review</dt><dd>{number(sum(inspectedEvents.filter(e => e.attention)))}</dd></div></dl>
        <p>Location is approximate, not identity. VPNs and proxies can change the apparent country. Mail locations identify the sending server, not the sender.</p><p className="atlas-hint">Hover to preview. Select a country to connect the map, graph and evidence.</p>
      </aside></div>
      <div className="atlas-replay"><div><h3>Replay activity</h3><button aria-label={playing ? 'Pause replay' : 'Play replay'} onClick={() => { if (!playing && filters.cursor === 47) setFilters(f => ({ ...f, cursor: 0 })); setPlaying(p => !p); }}>{playing ? 'Ⅱ Pause' : '▷ Play'}</button><button onClick={() => { setPlaying(false); setFilters(f => ({ ...f, cursor: 47 })); }}>Full window</button></div>
        <div className="atlas-timeline"><div className="atlas-bars" aria-hidden="true">{timeline.map((count, i) => <i key={i} style={{ height: `${Math.max(4, count / Math.max(1, ...timeline) * 100)}%`, opacity: i > filters.cursor ? .22 : 1 }} />)}</div>
          <input type="range" min="0" max="47" value={filters.cursor} aria-label="Replay through time" aria-valuetext={time(Math.min(atlas.end, atlas.start + (filters.cursor + 1) * atlas.bucket_seconds))} onChange={e => { setPlaying(false); setFilters(f => ({ ...f, cursor: Number(e.target.value) })); }} />
          <div className="atlas-time-labels"><span>{time(atlas.start)}</span><span>Through {time(Math.min(atlas.end, atlas.start + (filters.cursor + 1) * atlas.bucket_seconds))}</span></div>
        </div>
      </div>
      <div className="atlas-filters"><label>Location<select aria-label="Location" value={filters.country} onChange={e => setFilters(f => ({ ...f, country: e.target.value }))}><option value="all">All locations</option>{[...new Set([...countries.map(c => c.code), ...locations.map(([code]) => code), ...(filters.country === 'all' ? [] : [filters.country])])].sort((a,b) => countryName(a).localeCompare(countryName(b))).map(code => <option key={code} value={code}>{countryName(code)}</option>)}</select></label>
        <label>Source<select aria-label="Source" value={filters.source} onChange={e => setFilters(f => ({ ...f, source: e.target.value }))}><option value="all">All sources</option><option value="panel">Panel</option><option value="mail">Mail filter</option></select></label>
        <label>Result<select aria-label="Result" value={filters.outcome} onChange={e => setFilters(f => ({ ...f, outcome: e.target.value }))}><option value="all">All results</option>{['success', 'failed', 'rejected', 'quarantined', 'flagged', 'no_action', 'other'].map(o => <option value={o} key={o}>{outcomeName(o)}</option>)}</select></label>
        <button onClick={() => { setFilters(initial); setPlaying(false); }}>Reset exploration</button>
      </div>
      <details className="atlas-data-details"><summary>Data sources & location settings · {atlas.geo.status === 'ready' ? (atlas.geo.stale ? 'database needs updating' : 'local database ready') : 'country database needed'}</summary><p>{atlas.scope} No raw IPs, account names, targets or mail content are sent to this view. Geography is looked up on this server without contacting a location service.</p>
        {atlas.geo.status === 'ready' ? <p>Database: {atlas.geo.type}. Built {time(atlas.geo.built_at)}.{atlas.geo.stale ? ' More than 90 days old; upload a current copy for better accuracy.' : ''}</p> : <p>{atlas.geo.status === 'invalid' ? 'The installed country database cannot be read.' : 'No country database is installed.'} Events still appear under unknown or private/local. Upload a licensed MaxMind-compatible Country or City MMDB to enable the map. Country files are recommended.</p>}
        <form onSubmit={upload}><label>Country database (.mmdb, maximum 32 MiB)<input name="database" type="file" accept=".mmdb" required /></label><button disabled={uploading}>{uploading ? 'Validating…' : 'Upload local database'}</button></form>{uploadMessage ? <p role="status">{uploadMessage}</p> : null}
      </details>
    </article>
    <div className="atlas-investigation"><article className="atlas-surface"><h2>Security connections</h2><p>Follow location → service → result. Select a node to filter evidence.</p><div className="connection-viewport"><Connections events={atlas.events} filters={filters} setFilters={setFilters} /></div><p className="atlas-hint">The graph keeps other source/result branches visible for comparison. Connections group events, not attack paths or identities.</p></article>
      <article className="atlas-surface"><h2>Focus queue</h2><p>Signals to investigate in this location and replay window.</p>
        <div className="atlas-focus-item"><div><h3>Authentication failures</h3><p>Failed panel login or MFA checks. Review context before taking action.</p></div><button onClick={() => focus({ source: 'panel', outcome: 'failed', attention: true, query: 'login' })}>{number(failedLogin)} events ↗</button></div>
        <div className="atlas-focus-item"><div><h3>Mail filter decisions</h3><p>Rejected, quarantined or flagged mail. A decision is not proof of a compromise.</p></div><button onClick={() => focus({ source: 'mail', outcome: 'all', attention: true, query: '' })}>{number(mailReview)} events ↗</button></div>
        <div className="atlas-focus-item"><div><h3>Location coverage</h3><p>{total ? `${number(total - geoKnown)} events have no public country location.` : 'No events recorded in this window.'} Private addresses remain separate.</p></div><button onClick={() => focus({ country: 'ZZ', source: 'all', outcome: 'all', attention: false, query: '' })}>Explore unknown ↗</button></div>
      </article></div>
    <article className="atlas-surface" ref={evidence}><div className="atlas-section-heading"><div><h2>Event evidence</h2><p aria-live="polite">{number(sum(selected))} events · {countryName(filters.country)} · {sorted.length} grouped records</p></div><button onClick={download} disabled={!selected.length}>Export filtered CSV</button></div>
      <label className="atlas-search">Find an action or result<input aria-label="Find an action or result" type="search" placeholder="e.g. login, rejected…" value={filters.query} onChange={e => setFilters(f => ({ ...f, query: e.target.value }))} /></label>
      <div className="analytics-table"><table><thead><tr><th>Time bucket</th><th>Location</th><th>Source / action</th><th>Result</th><th>Count</th></tr></thead><tbody>{sorted.slice(page * 20, page * 20 + 20).map((e,i) => <tr key={`${e.slot}-${e.country}-${e.source}-${e.action}-${i}`}><td>{time(atlas.start + e.slot * atlas.bucket_seconds)}</td><td>{countryName(e.country)}</td><td>{e.source === 'panel' ? 'Panel' : 'Mail filter'}<small>{e.action}</small></td><td><span className={`atlas-result ${e.attention ? 'review' : ''}`}>{outcomeName(e.outcome)}</span></td><td>{number(e.count)}</td></tr>)}</tbody></table></div>
      {!selected.length ? <div className="atlas-empty"><h3>No events match this view</h3><p>Try another location, time range or result. No activity is not a security guarantee.</p><button onClick={() => setFilters(initial)}>Clear filters</button></div> : <div className="atlas-pagination"><span>Grouped into {Math.round(atlas.bucket_seconds / 60 * 10) / 10}-minute buckets · timestamps shown in your local time</span><button disabled={page === 0} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page + 1} / {Math.ceil(sorted.length / 20)}</span><button disabled={(page + 1) * 20 >= sorted.length} onClick={() => setPage(p => p + 1)}>Next</button></div>}
    </article>
  </>;
}
