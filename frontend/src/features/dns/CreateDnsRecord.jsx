import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function CreateDnsRecord({
  session,
  domains,
  onClose,
  onDone
}) {
  const [f, setF] = useState({
    domain: domains[0]?.domain || '',
    type: 'A',
    name: '@',
    value: '',
    ttl: '3600'
  });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  function change(e) {
    setF({
      ...f,
      [e.target.name]: e.target.value
    });
  }
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const result = await api('/dns', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          ...f,
          ttl: Number(f.ttl)
        })
      });
      onDone(result);
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }
  return <Drawer title="Add DNS record" onClose={onClose}>
      <form onSubmit={submit}>
        <label>
          Hosted DNS zone
          <select name="domain" value={f.domain} onChange={change} required>
            {domains.map(d => <option key={d.domain} value={d.domain}>{d.domain}</option>)}
          </select>
        </label>
        <label>
          Type
          <select name="type" value={f.type} onChange={change}>
            <option>A</option><option>AAAA</option><option>CNAME</option><option>MX</option><option>TXT</option><option>NS</option><option>SPF</option><option>SRV</option>
          </select>
        </label>
        <label>
          Host in this zone
          <input name="name" value={f.name} onChange={change} required />
          <small className="field-help">Use @ for the zone itself, or enter only the relative host name.</small>
        </label>
        <label>
          Value
          <textarea rows="2" name="value" value={f.value} onChange={change} required />
        </label>
        <label>
          TTL
          <select name="ttl" value={f.ttl} onChange={change}>
            <option value="60">60</option><option value="300">300</option><option value="3600">3600</option><option value="86400">86400</option>
          </select>
        </label>
        {error && <div className="form-error">{error}</div>}
        <footer>
          <button type="button" className="secondary" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save record'}</button>
        </footer>
      </form>
    </Drawer>;
}
