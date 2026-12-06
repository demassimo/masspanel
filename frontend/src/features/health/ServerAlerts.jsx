import { useState, useEffect } from 'react';
import { api } from '../../lib/api.js';
import Notice from '../../components/ui/Notice.jsx';
import Status from '../../components/ui/Status.jsx';
export default function ServerAlerts({
  session
}) {
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    api('/operations/alerts').then(setData).catch(e => setError(e.message));
  }, []);
  async function refresh() {
    setBusy(true);
    setError('');
    try {
      setData(await api('/operations/check', {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      }));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="ops-card"><h2>Server alerts</h2><p>{data?.last_monitor_run ? `Last checked ${new Date(data.last_monitor_run * 1000).toLocaleString()}` : 'Waiting for the first check.'}</p><Notice tone="error">{error}</Notice><div className="ops-actions"><button disabled={busy} onClick={refresh}>{busy ? 'Checking…' : 'Check now'}</button><a className="secondary" href="/api/operations/support-bundle" download>Download private support summary</a></div>{data?.alerts.filter(a => !a.resolved_at).map(a => <div className="ops-row" key={a.key}><strong>{a.summary}</strong><Status tone="warning">{a.severity}</Status></div>)}{data?.last_monitor_run && !data.alerts.some(a => !a.resolved_at) ? <p>No active alerts from the last check.</p> : null}</section>;
}
