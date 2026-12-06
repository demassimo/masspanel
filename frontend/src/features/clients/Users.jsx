import ActionMenu from '../../components/ui/ActionMenu.jsx';
import { dialogs } from '../../components/ui/dialogs.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
import { CreateUser } from './CreateUser.jsx';
import { ConfigureHostingUser } from './ConfigureHostingUser.jsx';
export function Users({
  session,
  onImpersonate
}) {
  const [users, setUsers] = useState([]);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);
  const [busyUser, setBusyUser] = useState('');
  const [hostingUser, setHostingUser] = useState('');
  const load = () => api('/users').then(d => setUsers(asArray(d?.users))).catch(x => setError(x.message));
  useEffect(() => {
    load();
  }, []);
  async function act(u, kind) {
    setError('');
    if (kind === 'delete' && !(await dialogs.confirm(`Delete client ${u}? This can affect access to their hosting resources.`))) return;
    try {
      if (kind === 'lock') await api(`/users/${u}/lock`, {
        method: 'POST',
        csrf: session.csrf
      });else if (kind === 'unlock') await api(`/users/${u}/unlock`, {
        method: 'POST',
        csrf: session.csrf
      });else if (kind === 'delete') await api(`/users/${u}`, {
        method: 'DELETE',
        csrf: session.csrf
      });else if (kind === 'password') {
        const password = await dialogs.prompt(`New password for ${u} (min 12 chars):`);
        if (!password || password.length < 12) return;
        const confirm = await dialogs.prompt('Confirm new password:');
        await api(`/users/${u}/password`, {
          method: 'POST',
          csrf: session.csrf,
          body: JSON.stringify({
            password,
            confirm_password: confirm
          })
        });
      } else if (kind === 'impersonate') {
        if (!onImpersonate) throw new Error('Impersonation is unavailable in this view.');
        if (!(await dialogs.confirm(`Log in as ${u}? All actions will be audited under your admin account.`))) return;
        setBusyUser(u);
        await onImpersonate(u);
      }
      load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusyUser('');
    }
  }
  return <>
      <header className="page-header">
        <div>
          <h1>Clients</h1>
          <p>Linux accounts with client-panel access.</p>
        </div>
        <button className="primary" onClick={() => setOpen(true)}>Create client</button>
      </header>
      <section className="table-area">
        {error && <div className="form-error">{error}</div>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>User</th>
                <th>Status</th>
                <th>UID</th>
                <th>Home</th>
                <th>Shell</th>
                <th>Domains</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {users.map(u => <tr key={u.username}>
                  <td><b>{u.username}</b>{u.protected && <small>Protected</small>}</td>
                  <td><span className="status"><i />{u.locked ? 'Locked' : 'Active'}</span></td>
                  <td>{u.uid}</td>
                  <td>{u.home}</td>
                  <td>{u.shell}</td>
                  <td>{u.panel_role === 'client' ? `${u.domain_count || 0} / ${u.domain_limit ?? 0}` : '—'}</td>
                  <td>
                    <ActionMenu label={`Manage ${u.username}`} items={[...(u.panel_role === 'client' ? [{
                  label: 'Hosting settings',
                  action: () => setHostingUser(u.panel_username || u.username)
                }] : []), ...(u.can_impersonate ? [{
                  label: 'Open client account',
                  disabled: busyUser === u.username,
                  action: () => act(u.username, 'impersonate')
                }] : []), {
                  label: u.locked ? 'Unlock account' : 'Lock account',
                  action: () => act(u.username, u.locked ? 'unlock' : 'lock')
                }, {
                  label: 'Set password',
                  action: () => act(u.username, 'password')
                }, {
                  label: 'Delete client',
                  danger: true,
                  action: () => act(u.username, 'delete')
                }]} />
                  </td>
                </tr>)}
            </tbody>
          </table>
          {!users.length && <div className="empty">No users available.</div>}
        </div>
      </section>
      {open && <CreateUser session={session} onClose={() => setOpen(false)} onDone={() => {
      setOpen(false);
      load();
    }} />}
      {hostingUser && <ConfigureHostingUser session={session} username={hostingUser} onClose={() => setHostingUser('')} onDone={() => {
      setHostingUser('');
      load();
    }} />}
    </>;
}
