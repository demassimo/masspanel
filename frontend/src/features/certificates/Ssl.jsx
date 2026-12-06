import { dialogs } from '../../components/ui/dialogs.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
export function Ssl({
  session
}) {
  const [rows, setRows] = useState([]);
  const [services, setServices] = useState([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [modeByDomain, setModeByDomain] = useState({});
  const load = () => api('/ssl').then(d => {
    const vals = {};
    asArray(d?.items).forEach(r => {
      vals[r.domain] = r.ssl_mode || 'disabled';
    });
    setRows(asArray(d?.items));
    setServices(asArray(d?.services));
    setModeByDomain(vals);
  }).catch(x => setError(x.message));
  useEffect(() => {
    load();
  }, []);
  function change(domain, mode) {
    setModeByDomain(p => ({
      ...p,
      [domain]: mode
    }));
  }
  async function save(domain) {
    setError('');
    try {
      await api('/domains/' + domain + '/ssl', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          mode: modeByDomain[domain] || 'disabled'
        })
      });
      load();
    } catch (x) {
      setError(x.message);
    }
  }
  async function regenerate(domain) {
    if (!(await dialogs.confirm(`Force a new Let's Encrypt certificate for ${domain}? This can be rate-limited by the certificate authority.`))) return;
    setError('');
    setNotice('');
    setBusy(domain);
    try {
      await api(`/ssl/${domain}/regenerate`, {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      setNotice(`Certificate for ${domain} was regenerated and Nginx reloaded successfully.`);
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  }
  async function regenerateService(item) {
    if (!(await dialogs.confirm(`Configure Nginx and force a new Let's Encrypt certificate for ${item.domain}?`))) return;
    setError('');
    setNotice('');
    setBusy(`service-${item.kind}`);
    try {
      const result = await api(`/ssl/service/${item.kind}/regenerate`, {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      setNotice(`${item.label} certificate for ${result.hostname} was regenerated and Nginx reloaded.`);
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  }
  return <>
      <header className="page-header">
        <div>
          <h1>Certificates</h1>
          <p>Configure HTTPS and regenerate existing Let's Encrypt certificates.</p>
        </div>
      </header>
      <section className="table-area">
        {error && <div className="form-error">{error}</div>}
        {notice && <div className="notice">{notice}</div>}
        {!!services.length && <><h2 className="table-section-title">Server service certificates</h2><div className="table-wrap"><table><thead><tr><th>Service</th><th>Hostname</th><th>Status</th><th></th></tr></thead><tbody>{services.map(item => <tr key={item.kind}><td><b>{item.label}</b></td><td>{item.domain}</td><td><span className={item.tls_ready ? 'status-pass' : 'status-warn'}>{item.tls_ready ? 'Valid public certificate' : 'Certificate needs attention'}</span></td><td className="certificate-actions">{session.role === 'admin' && <button className="secondary" onClick={() => regenerateService(item)} disabled={busy === `service-${item.kind}`}>{busy === `service-${item.kind}` ? 'Regenerating…' : item.tls_ready ? 'Regenerate certificate' : 'Configure Nginx & certificate'}</button>}</td></tr>)}</tbody></table></div><h2 className="table-section-title">Website certificates</h2></>}
        <div className="table-wrap">
          <table>
            <thead><tr><th>Domain</th><th>Mode</th><th></th></tr></thead>
            <tbody>
              {rows.map(r => <tr key={r.domain}>
                  <td>{r.domain}</td>
                  <td>
                    <select value={modeByDomain[r.domain]} onChange={e => change(r.domain, e.target.value)}>
                      <option value="disabled">Disabled</option>
                      <option value="self">Self-signed</option>
                      <option value="letsencrypt">Let's Encrypt</option>
                    </select>
                  </td>
                  <td className="certificate-actions"><button className="primary" onClick={() => save(r.domain)} disabled={busy === r.domain}>Save</button>{r.ssl_mode === 'letsencrypt' && <button className="secondary" onClick={() => regenerate(r.domain)} disabled={busy === r.domain}>{busy === r.domain ? 'Regenerating…' : 'Regenerate certificate'}</button>}</td>
                </tr>)}
            </tbody>
          </table>
          {!rows.length && <div className="empty">No domains to manage.</div>}
        </div>
      </section>
    </>;
}
