import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function CreateUser({
  session,
  onClose,
  onDone
}) {
  const [f, setF] = useState({
    username: '',
    display_name: '',
    password: '',
    confirm_password: '',
    shell: '/bin/bash'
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
      await api('/users', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify(f)
      });
      onDone();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }
  return <Drawer title="Create client" onClose={onClose}>
      <form onSubmit={submit}>
        <p className="drawer-note">Creates both a Linux account and a client portal login.</p>
        <label>
          Username
          <input name="username" value={f.username} onChange={change} pattern="[a-z][a-z0-9_-]{2,31}" required />
        </label>
        <label>
          Display name
          <input name="display_name" value={f.display_name} onChange={change} />
        </label>
        <label>
          Password
          <input name="password" type="password" minLength="12" value={f.password} onChange={change} required />
        </label>
        <label>
          Confirm password
          <input name="confirm_password" type="password" minLength="12" value={f.confirm_password} onChange={change} required />
        </label>
        <label>
          Shell
          <select name="shell" value={f.shell} onChange={change}>
            <option>/bin/bash</option>
            <option>/bin/sh</option>
            <option>/usr/sbin/nologin</option>
          </select>
        </label>
        {error && <div className="form-error">{error}</div>}
        <footer>
          <button type="button" className="secondary" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy}>{busy ? 'Creating…' : 'Create client'}</button>
        </footer>
      </form>
    </Drawer>;
}
