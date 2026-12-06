import React, { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import countries from '../data/world-countries.json';
import { countryName } from './model.js';

const number = value => new Intl.NumberFormat().format(value || 0);
const bytes = value => value >= 1024 ** 3 ? `${(value / 1024 ** 3).toFixed(2)} GiB` : `${(value / 1024 ** 2).toFixed(2)} MiB`;
const date = stamp => new Date(stamp * 1000).toLocaleString();

export default function WebsiteAnalytics({ window, revision }) {
  const [domain, setDomain] = useState('');
  const [country, setCountry] = useState('');
  const [hover, setHover] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController(); setError(''); setData(null);
    const query = new URLSearchParams({ window, domain, country });
    api(`/analytics/websites?${query}`, { signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [window, domain, country, revision]);
  const selected = data?.countries.find(item => item.country === (hover || country));
  const maximum = Math.max(1, ...(data?.countries.map(item => item.requests) || []));
  const counts = new Map(data?.countries.map(item => [item.country, item.requests]) || []);
  const total = data?.totals;
  const activeSites = data?.sites.filter(site => !domain || site.domain === domain) || [];
  const maxTraffic = Math.max(1, ...(data?.timeline.map(point => point.requests) || []));
  return <article className="atlas-surface website-analytics"><header className="atlas-page-heading"><div><h2>Website analytics</h2><p>Traffic across your hosted sites. Automatic, without a tracking script.</p></div></header>
    {error ? <p role="alert" className="form-error">{error}</p> : null}
    <div className="ops-actions website-filters"><label>Website<select aria-label="Analytics website" value={domain} onChange={e => { setDomain(e.target.value); setCountry(''); setHover(null); }}><option value="">All websites</option>{data?.sites.map(site => <option key={site.domain}>{site.domain}</option>)}{domain && !data ? <option>{domain}</option> : null}</select></label>
      <label>Visitor country<select aria-label="Website visitor country" value={country} onChange={e => { setCountry(e.target.value); setHover(null); }}><option value="">All countries</option>{data?.countries.map(item => <option value={item.country} key={item.country}>{countryName(item.country)}</option>)}{country && !data?.countries.some(item => item.country === country) ? <option value={country}>{countryName(country)}</option> : null}</select></label>
      {country ? <button onClick={() => setCountry('')}>Clear country filter</button> : null}</div>
    {!data && !error ? <p role="status">Loading website traffic…</p> : null}
    {data ? <>
      <div className="analytics-grid website-metrics">{[['Requests', number(total.requests)], ['Page requests (estimated)', number(total.pages)], ['Daily visitor estimates', number(total.daily_visitors)], ['Data transferred', bytes(total.bytes)], ['Client errors · 4xx', number(total.errors4)], ['Server errors · 5xx', number(total.errors5)], ['Recognizable bot requests', number(total.bots)]].map(([label,value]) => <div key={label}><h3>{label}</h3><strong className="analytics-value">{value}</strong></div>)}</div>
      {!total.requests ? <p role="status">No requests recorded for this selection yet. Open a hosted website and refresh after the next collection, usually within two minutes.</p> : null}
      <h3>Where traffic comes from</h3><p>Hover or focus a country for details. Select it to filter the traffic, paths and referrers below.</p>
      <div className="website-map-layout"><svg className="atlas-map" viewBox="0 0 720 288" role="group" aria-label="Website traffic country map">
        {countries.map(item => { const count=counts.get(item.code)||0; return <path key={item.code} d={item.path} className="atlas-country" fill={country===item.code?'#eab04e':count?`hsl(174 65% ${76-43*Math.log1p(count)/Math.log1p(maximum)}%)`:'#e0edf2'}
          role="button" tabIndex={count?0:-1} aria-label={`${item.name}: ${number(count)} website requests`} aria-pressed={country===item.code}
          onPointerEnter={() => setHover(item.code)} onPointerLeave={() => setHover(null)} onFocus={() => setHover(item.code)} onBlur={() => setHover(null)}
          onClick={() => { if(item.code.length===2) { setCountry(country===item.code?'':item.code);setHover(null); } }}
          onKeyDown={e => { if ((e.key==='Enter'||e.key===' ') && item.code.length===2) { e.preventDefault();setCountry(country===item.code?'':item.code);setHover(null); } }}>
          <title>{item.name}: {number(count)} requests</title></path>; })}
      </svg><aside aria-live="polite"><h3>{countryName(hover || country || 'all')}</h3><strong>{number(selected?.requests ?? (!hover && !country ? data.countries.reduce((sum,item)=>sum+item.requests,0) : 0))} requests</strong><p>{selected ? `${bytes(selected.bytes)} transferred · ${number(selected.errors)} errors` : 'Country locations are approximate. Unknown and private addresses remain in the country selector.'}</p></aside></div>
      {/db[ -]?ip/i.test(data.geo?.type || '') ? <p><a href="https://db-ip.com" target="_blank" rel="noreferrer">IP Geolocation by DB-IP</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a></p> : null}
      <h3>Request timeline</h3>
      <div className="website-timeline" role="img" aria-label="Website request timeline. Exact counts are available in the table below.">{data.timeline.map(point => <div key={point.stamp} style={{height:`${Math.max(3,point.requests/maxTraffic*100)}%`}} title={`${date(point.stamp)}: ${number(point.requests)} requests`} />)}</div>
      <details><summary>View traffic counts</summary><div className="analytics-table"><table><thead><tr><th>Bucket start</th><th>Requests</th></tr></thead><tbody>{data.timeline.map(point=><tr key={point.stamp}><td>{date(point.stamp)}</td><td>{number(point.requests)}</td></tr>)}</tbody></table></div></details>
      <div className="website-rankings">{[['Top request paths',data.paths],['Referrer hosts',data.referrers]].map(([label,rows])=><div key={label}><h3>{label}</h3>{rows.length ? <div className="analytics-table"><table><thead><tr><th>{label==='Referrer hosts'?'Host':'Path'}</th><th>Requests</th></tr></thead><tbody>{rows.map(row=><tr key={row.value}><td>{row.value}</td><td>{number(row.requests)}</td></tr>)}</tbody></table></div> : <p>No matching requests yet.</p>}</div>)}</div>
      <details><summary>Collection health · {activeSites.length} websites</summary>{activeSites.map(site=><div className="ops-row" key={site.domain}><div><strong>{site.domain}</strong><p>{site.checked_at?`Last checked ${date(site.checked_at)}`:'Waiting for first collection.'} {site.skipped ? `${site.skipped} unsupported or excluded log records skipped.`:''} {site.limited?'Visitor estimate reached the daily limit.':''}</p></div><span className="ops-tag">{site.status || 'waiting'}</span></div>)}</details>
      <p className="atlas-hint">{data.note}</p>
    </> : null}
  </article>;
}
