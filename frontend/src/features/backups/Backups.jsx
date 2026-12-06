import { preferredDomain } from '../../lib/domainContext.js';
import ActionMenu from '../../components/ui/ActionMenu.jsx';
import { dialogs } from '../../components/ui/dialogs.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
export function Backups({
  session
}) {
  const [backups, setBackups] = useState([]);
  const [domains, setDomains] = useState([]);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState('');
  const [domain, setDomain] = useState('');
  const load = () => Promise.all([api('/backups'), api('/domains')]).then(([b, d]) => {
    const domainRows = asArray(d?.domains);
    setBackups(asArray(b?.backups));
    setDomains(domainRows);
    setDomain(current => preferredDomain(domainRows, current));
  }).catch(x => setError(x.message));
  useEffect(() => {
    load();
  }, []);
  async function createBackup() {
    if (!domain) return;
    setBusy('create');
    setError('');
    try {
      await api('/backups', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          domain
        })
      });
      load();
    } catch (x) {
      setError(x.message);
    }
    setBusy(null);
  }
  async function del(id) {
    if (!(await dialogs.confirm(`Delete backup #${id}? The archive will be permanently removed.`))) return;
    setBusy(`del-${id}`);
    try {
      await api(`/backups/${id}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      load();
    } catch (x) {
      setError(x.message);
    }
    setBusy(null);
  }
  async function restore(id) {
    if (!(await dialogs.confirm('Restore this backup to domain root?'))) return;
    setBusy(`restore-${id}`);
    try {
      await api(`/backups/${id}/restore`, {
        method: 'POST',
        csrf: session.csrf
      });
    } catch (x) {
      setError(x.message);
    }
    setBusy(null);
  }
  return <>
      <header className="page-header">
        <div>
          <h1>Backups</h1>
          <p>Create a backup of website files for every domain.</p>
        </div>
        <div>
          <select value={domain} onChange={e => setDomain(e.target.value)}>
            {domains.map(d => <option key={d.domain} value={d.domain}>{d.domain}</option>)}
          </select>
          <button className="primary" onClick={createBackup} disabled={!domain || busy === 'create'}>
            {busy === 'create' ? 'Creating…' : 'Create backup'}
          </button>
        </div>
      </header>
      <section className="table-area">
        {error && <div className="form-error">{error}</div>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Domain</th><th>Size</th><th>Creator</th><th>Created</th><th></th></tr>
            </thead>
            <tbody>
              {backups.map(b => <tr key={b.id}>
                  <td>{b.domain}</td>
                  <td>{(b.size_bytes / 1024 / 1024).toFixed(2)} MB</td>
                  <td>{b.created_by}</td>
                  <td>{b.created_at}</td>
                  <td>
                    <ActionMenu label={`Actions for backup ${b.id}`} items={[{
                  label: 'Download archive',
                  href: `/api/backups/${b.id}/download`
                }, ...(session.role === 'admin' ? [{
                  label: 'Restore to website',
                  disabled: !!busy,
                  action: () => restore(b.id)
                }] : []), {
                  label: 'Delete backup',
                  danger: true,
                  disabled: !!busy,
                  action: () => del(b.id)
                }]} />
                  </td>
                </tr>)}
            </tbody>
          </table>
          {!backups.length && <div className="empty">No backups yet.</div>}
        </div>
      </section>
    </>;
}
