import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { dialogs } from '../../components/ui/dialogs.js';
import Notice from '../../components/ui/Notice.jsx';
export default function WebsiteRedirects({
  domain,
  session
}) {
  const [items, setItems] = useState([]),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState('');
  const [form, setForm] = useState({
    source_path: '/',
    target_url: '',
    status_code: 301
  });
  const endpoint = `/domains/${encodeURIComponent(domain)}/redirects`;
  const load = () => api(endpoint).then(r => setItems(r.redirects || [])).catch(e => setError(e.message));
  useEffect(() => {
    load();
  }, [domain]);
  async function add(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api(endpoint, {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          ...form,
          status_code: Number(form.status_code)
        })
      });
      setForm({
        source_path: '/',
        target_url: '',
        status_code: 301
      });
      await load();
      setNotice('Redirect saved.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function remove(item) {
    if (!(await dialogs.confirm(`Delete redirect ${item.source_path} on ${domain}?`))) return;
    setBusy(true);
    try {
      await api(`${endpoint}/${item.id}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="resource-section"><h2>HTTP redirects</h2><p>Redirect an exact path on this website to another web address.</p><Notice tone="error">{error}</Notice><Notice tone="success">{notice}</Notice><form className="resource-form" onSubmit={add}><label>Source path<input required value={form.source_path} onChange={e => setForm({
          ...form,
          source_path: e.target.value
        })} /></label><label>Destination URL<input type="url" required placeholder="https://example.com/new-page" value={form.target_url} onChange={e => setForm({
          ...form,
          target_url: e.target.value
        })} /></label><label>Redirect type<select value={form.status_code} onChange={e => setForm({
          ...form,
          status_code: e.target.value
        })}><option value="301">301 Permanent</option><option value="302">302 Temporary</option><option value="307">307 Temporary, preserve method</option><option value="308">308 Permanent, preserve method</option></select></label><footer><button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Add redirect'}</button></footer></form><div className="resource-section">{items.map(item => <div className="ops-row" key={item.id}><div><strong>{item.source_path}</strong><p>{item.target_url} · {item.status_code}</p></div><button disabled={busy} onClick={() => remove(item)}>Delete</button></div>)}{!items.length ? <p>No redirects configured.</p> : null}</div></section>;
}
