import { preferredDomain } from '../../lib/domainContext.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function InstallWordPress({
  session,
  domains,
  application,
  onClose,
  onDone
}) {
  const [f, setF] = useState({
    domain: preferredDomain(domains),
    title: '',
    admin_user: '',
    admin_email: '',
    admin_password: '',
    confirm_password: ''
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
    if (f.admin_password !== f.confirm_password) {
      setError('Administrator passwords do not match.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api(`/apps/install/${application?.slug || 'wordpress'}`, {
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
  return <Drawer title={`Install ${application?.name || 'WordPress'}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="app-drawer-summary"><div className={`app-logo ${application?.slug}`}>{application?.icon}</div><span><b>{application?.name}</b><small>{application?.summary}</small></span></div>
        <div className="app-install-note"><b>Fresh website required</b><span>The installer provisions isolated PHP, a private database and HTTPS, then replaces the placeholder page.</span></div>
        <label>Website<select name="domain" value={f.domain} onChange={change} required>{domains.map(d => <option key={d.domain} value={d.domain}>{d.domain}{session.role === 'admin' ? ` · ${d.owner}` : ''}</option>)}</select></label>
        <label>Site title<input name="title" value={f.title} onChange={change} placeholder="My company" required maxLength="120" /></label>
        <label>Administrator username<input name="admin_user" value={f.admin_user} onChange={change} autoComplete="off" required minLength="3" maxLength="60" /></label>
        <label>Administrator email<input name="admin_email" type="email" value={f.admin_email} onChange={change} required /></label>
        <label>Administrator password<input name="admin_password" type="password" value={f.admin_password} onChange={change} autoComplete="new-password" required minLength="12" /></label>
        <label>Confirm password<input name="confirm_password" type="password" value={f.confirm_password} onChange={change} autoComplete="new-password" required minLength="12" /></label>
        <dl className="app-install-facts"><div><dt>Database</dt><dd>Created automatically</dd></div><div><dt>PHP</dt><dd>Isolated PHP 8.3 pool</dd></div><div><dt>Requirements</dt><dd>{application?.requirements || 'PHP 8.3 · MariaDB'}</dd></div><div><dt>HTTPS</dt><dd>Enabled with a temporary certificate</dd></div></dl>
        {error && <div className="form-error">{error}</div>}
        <footer><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>{busy ? 'Installing…' : `Install ${application?.name || 'WordPress'}`}</button></footer>
      </form>
    </Drawer>;
}
