import { DEFAULT_PRODUCT } from '../../lib/DEFAULT_PRODUCT.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
export function Login({
  onLogin,
  product = DEFAULT_PRODUCT
}) {
  const [u, setU] = useState('');
  const [p, setP] = useState('');
  const [code, setCode] = useState('');
  const [mfa, setMfa] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      onLogin(await api('/login', {
        method: 'POST',
        body: JSON.stringify({
          username: u,
          password: p,
          code
        })
      }));
    } catch (x) {
      setError(x.message);
      if (x.data?.mfa_required) setMfa(true);
    } finally {
      setBusy(false);
    }
  }
  return <main className="login-shell">
      <section className="login-panel">
        <div className="brand brand-dark"><span className="brand-mark">{product.panel_name[0]?.toUpperCase()}</span><span>{product.panel_name}</span></div>
        <span className="eyebrow">ADMIN & CLIENT PORTAL</span>
        <h1>Welcome back</h1>
        <p>Sign in to manage your server or websites.</p>
        <form onSubmit={submit}>
          <label>
            Username
            <input autoComplete="username" value={u} onChange={e => setU(e.target.value)} required />
          </label>
          <label>
            Password
            <input type="password" autoComplete="current-password" value={p} onChange={e => setP(e.target.value)} required />
          </label>
          {mfa ? <label>Authenticator or recovery code<input autoComplete="one-time-code" value={code} onChange={e => setCode(e.target.value)} required autoFocus /></label> : null}
          {error && <div role="alert" className="form-error">{error}</div>}
          <button className="primary wide" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
        {product.show_powered_by && <small className="powered-by">Powered by MassPanel · Free and self-hosted</small>}
      </section>
    </main>;
}
