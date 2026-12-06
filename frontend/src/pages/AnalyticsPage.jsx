import React, { useEffect, useState } from 'react';
import { api } from '../legacy.jsx';
import '../operations.css';
import '../analytics.css';

const percent = value => value == null ? 'Waiting for samples' : `${value.toFixed(1)}%`;
const rate = value => value == null ? 'Waiting for samples' : `${(value / 1024).toFixed(1)} KiB/s`;
const date = stamp => new Date(stamp * 1000).toLocaleString();

function Trend({ points, field, label, bucket }) {
  const valid = points.filter(p => p[field] != null);
  if (!valid.length) return <p>Waiting for {label.toLowerCase()} samples.</p>;
  const start = points[0].stamp;
  const span = Math.max(60, points.at(-1).stamp - start);
  // Separate segments at missing observations; never draw a line across outages.
  const segments = [];
  let segment = [];
  for (const point of points) {
    if (point[field] == null || (segment.length && point.stamp - segment.at(-1).stamp > bucket * 1.5)) {
      if (segment.length) segments.push(segment);
      segment = [];
    }
    if (point[field] != null) segment.push(point);
  }
  if (segment.length) segments.push(segment);
  return <svg className="analytics-chart" viewBox="0 0 600 120" role="img" aria-label={`${label} history, zero to 100 percent. Latest ${percent(valid.at(-1)[field])}`}>
    <line x1="0" y1="110" x2="600" y2="110" className="chart-baseline" />
    {segments.map((items, i) => items.length === 1 ? <circle key={i} cx={(items[0].stamp-start)/span*600} cy={110-items[0][field]} r="3" /> : <polyline key={i} points={items.map(p => `${(p.stamp-start)/span*600},${110-p[field]}`).join(' ')} />)}
  </svg>;
}

export default function AnalyticsPage({ session }) {
  const [window, setWindow] = useState('24h');
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(''); setData(null);
    api(`/analytics?window=${window}`, { signal: controller.signal }).then(result => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(result.points) || !result.counts) throw new Error('Analytics response is unavailable. Try refreshing.');
      setData(result);
    }).catch(e => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, [window, revision]);
  async function checkCrypto() {
    setBusy(true); setError('');
    try {
      const crypto = await api('/analytics/crypto-check', { method: 'POST', csrf: session.csrf, body: '{}' });
      setData(current => current ? { ...current, crypto } : current);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const latest = data?.latest;
  return <section className="operations-page analytics-page"><header><h1>Server analytics</h1><p>Private resource trends and post-quantum connection checks. Administrator access only.</p></header>
    <div className="ops-actions"><label>Time range <select value={window} onChange={e => setWindow(e.target.value)}><option value="1h">Last hour</option><option value="24h">Last 24 hours</option><option value="7d">Last 7 days</option></select></label><button onClick={() => setRevision(n => n + 1)}>Refresh analytics</button></div>
    {error ? <p className="form-error" role="alert">{error}</p> : null}
    {!data && !error ? <p role="status">Loading analytics…</p> : null}
    {data ? <>
      <p role="status">{latest ? `Last sample: ${date(latest.stamp)}. ${data.stale ? 'Measurements are stale; check the monitoring worker.' : 'Monitoring is current.'}` : 'No measurements yet. The monitoring worker collects about once a minute.'}</p>
      <div className="analytics-grid">{[['CPU', percent(latest?.cpu_percent)], ['Memory', percent(latest?.memory_percent)], ['Root disk', percent(latest?.disk_percent)], ['Swap', percent(latest?.swap_percent)], ['Network received', rate(latest?.rx_bytes_sec)], ['Network sent', rate(latest?.tx_bytes_sec)]].map(([label, value]) => <article className="ops-card" key={label}><h2>{label}</h2><strong className="analytics-value">{value}</strong></article>)}</div>
      <article className="ops-card"><h2>Resource history</h2><p>{data.sample_count} recorded samples. CPU peak {percent(data.peak_cpu)}; memory peak {percent(data.peak_memory)}. Gaps are not zero usage.</p><h3>CPU</h3><Trend points={data.points} bucket={data.bucket_seconds} field="cpu_percent" label="CPU" /><h3>Memory</h3><Trend points={data.points} bucket={data.bucket_seconds} field="memory_percent" label="Memory" />
        <details><summary>View measurements as a table</summary><div className="analytics-table"><table><thead><tr><th>Time</th><th>CPU average</th><th>Memory average</th><th>Disk average</th></tr></thead><tbody>{data.points.map(p => <tr key={p.stamp}><td>{date(p.stamp)}</td><td>{percent(p.cpu_percent)}</td><td>{percent(p.memory_percent)}</td><td>{percent(p.disk_percent)}</td></tr>)}</tbody></table></div></details>
        <p>Seven-day retention on this server. No external telemetry, visitor IPs, URLs, cookies or mail content. Network rates exclude loopback and are host totals, not customer billing measurements.</p>
      </article>
      <article className="ops-card"><h2>Hosting inventory</h2><div className="ops-actions">{Object.entries(data.counts).map(([key, count]) => <span key={key}>{key === 'email_accounts' ? 'Mail records' : key}: <strong>{count}</strong></span>)}</div></article>
      <article className="ops-card"><h2>Post-quantum readiness</h2><p>Hybrid key exchange helps protect compatible connections against future decryption. It does not make every key or client quantum-safe.</p><button disabled={busy} onClick={checkCrypto}>{busy ? 'Checking local connections…' : 'Check connections'}</button>
        {data.crypto ? <><p>Checked {date(data.crypto.checked_at)} · {data.crypto.openssl}</p><div className="ops-row"><div><strong>SSH key exchange</strong><p>{data.crypto.ssh.algorithms.join(', ') || 'No supported hybrid algorithm found in effective configuration.'}</p></div><span className="ops-tag">{data.crypto.ssh.status}</span></div>
          {data.crypto.tls.map(item => <div className="ops-row" key={item.name}><div><strong>{item.name}</strong><p>{item.group || (item.status === 'unsupported' ? 'The distribution TLS library does not support ML-KEM. Use a validated OS with OpenSSL 3.5 or later.' : 'Hybrid handshake not verified. Check the service and its TLS settings.')}</p></div><span className="ops-tag">{item.status}</span></div>)}<p>{data.crypto.note}</p><p>Certificate, SSH identity, DKIM and release-signing key migration remains pending. Existing keys and client passwords are preserved.</p></> : <p>No crypto check recorded yet.</p>}
      </article>
    </> : null}
  </section>;
}
