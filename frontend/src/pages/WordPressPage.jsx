import React, { useState } from 'react';
import { Applications } from '../features/applications/Applications.jsx';
import { api } from '../lib/api.js';
import '../operations.css';

export default function WordPressPage({ session }) {
  const [apps, setApps] = useState([]);
  const [app, setApp] = useState('');
  const [snapshots, setSnapshots] = useState([]);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  async function loadSites() {
    setBusy(true); setMessage('');
    try { const data = await api('/apps'); setApps(data.apps.filter(item => item.catalog?.engine === 'wordpress' && item.status === 'active' && !item.suspended)); }
    catch (e) { setMessage(e.message); } finally { setBusy(false); }
  }
  async function action(action, snapshot) {
    setBusy(true); setMessage('');
    try {
      const result = await api(`/apps/${app}/action`, { method: 'POST', csrf: session.csrf, body: JSON.stringify({ action, snapshot, password, code }) });
      if (result.snapshots) setSnapshots(result.snapshots);
      else { setMessage(action === 'backup' ? 'Files and database snapshot created.' : 'Files and database restored. Check your website before resuming customer activity.'); setPassword(''); setCode(''); }
    } catch (e) { setMessage(e.message); } finally { setBusy(false); }
  }
  return <><Applications session={session} /><details className="resource-disclosure"><summary>WordPress recovery & snapshots</summary><section className="operations-page"><article className="ops-card"><h2>WordPress recovery</h2><p>Managed updates now create a private files-and-database snapshot first. These local snapshots need an off-server backup too. Pause scheduled jobs and external writers during recovery.</p><button disabled={busy} onClick={loadSites}>Load WordPress sites</button>
    <label>Website<select value={app} onChange={e => { setApp(e.target.value); setSnapshots([]); }}><option value="">Choose a website</option>{apps.map(site => <option key={site.id} value={site.id}>{site.domain}</option>)}</select></label>
    <div className="ops-actions"><button disabled={busy || !app} onClick={() => action('backup')}>Create snapshot</button><button disabled={busy || !app} onClick={() => action('snapshots')}>List snapshots</button></div>
    {message ? <p role="status">{message}</p> : null}
    {snapshots.length ? <><label>Current password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} /></label><label>Authenticator or recovery code, if enabled<input autoComplete="one-time-code" value={code} onChange={e => setCode(e.target.value)} /></label><p>Restoration replaces this website’s current files and database. A pre-restore snapshot is retained automatically.</p>{snapshots.map(item => <div key={item.id} className="ops-row"><div><strong>{new Date(item.created_at * 1000).toLocaleString()}</strong><p>{item.id}</p></div><button disabled={busy || !password} onClick={() => action('restore', item.id)}>Restore this snapshot</button></div>)}</> : null}
  </article></section></details></>;
}
