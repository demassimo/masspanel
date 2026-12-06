import { dialogs } from '../../components/ui/dialogs.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
import PanelIcon from '../../components/PanelIcon.jsx';
import { CreateEmailAccount } from './CreateEmailAccount.jsx';
import { EditEmailAccount } from './EditEmailAccount.jsx';
import { CreateMailDomain } from './CreateMailDomain.jsx';
export function Emails({
  session
}) {
  const [emails, setEmails] = useState([]);
  const [domains, setDomains] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [domainOpen, setDomainOpen] = useState(false);
  const [users, setUsers] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [mailStatus, setMailStatus] = useState({
    hostname: '',
    ports: {},
    ready: false
  });
  const [ownerMail, setOwnerMail] = useState({
    destination: '',
    addresses: [],
    domains: []
  });
  const load = () => Promise.all([api('/emails'), api('/mail/domains'), api('/mail/status'), session.role === 'admin' ? api('/users') : Promise.resolve({
    users: []
  }), session.role === 'admin' ? api('/mail/owner-addresses') : Promise.resolve({
    destination: '',
    addresses: [],
    domains: []
  })]).then(([d, dom, status, u, owner]) => {
    setEmails(asArray(d?.emails));
    setDomains(asArray(dom?.domains));
    setUsers(asArray(u?.users));
    setMailStatus(status || {
      hostname: '',
      ports: {},
      ready: false
    });
    setOwnerMail(owner || {
      destination: '',
      addresses: [],
      domains: []
    });
  }).catch(x => setError(x.message));
  useEffect(() => {
    load();
  }, []);
  const remove = async email => {
    if (!(await dialogs.confirm(`Delete ${email.full_email}? This permanently removes the mailbox or forwarding address.`))) return;
    setBusy(`email-${email.id}`);
    setError('');
    try {
      await api(`/emails/${email.id}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  };
  const removeDomain = async item => {
    if (!(await dialogs.confirm(`Delete the mail-only domain ${item.domain}? Delete its mailboxes first. Generated records will be removed from DNS zone ${item.dns_parent} and from Cloudflare automatically when connected.`))) return;
    setBusy(`domain-${item.domain}`);
    setError('');
    try {
      await api(`/mail/domains/${encodeURIComponent(item.domain)}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  };
  const openAsMailbox = async email => {
    const popup = window.open('', '_blank');
    if (popup) {
      popup.document.title = `Opening ${email.full_email}`;
      popup.document.body.innerHTML = `<main style="font:16px system-ui;display:grid;place-items:center;min-height:80vh;color:#172033"><div><strong>Opening ${email.full_email}</strong><p>Please wait while MassPanel creates a secure one-time session…</p></div></main>`;
    }
    setBusy(`open-${email.id}`);
    setError('');
    try {
      const result = await api(`/emails/${email.id}/impersonate`, {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      if (popup) popup.location = result.launch_url;else window.location.assign(result.launch_url);
    } catch (x) {
      if (popup) popup.close();
      setError(x.message);
    } finally {
      setBusy('');
    }
  };
  const applyOwnerAddresses = async () => {
    setBusy('owner-addresses');
    setError('');
    try {
      await api('/mail/owner-addresses', {
        method: 'PUT',
        csrf: session.csrf,
        body: '{}'
      });
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  };
  const openSystemMailbox = async () => {
    const popup = window.open('', '_blank');
    setBusy('system-mailbox');
    setError('');
    try {
      const result = await api('/mail/system/impersonate', {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      if (popup) popup.location = result.launch_url;else window.location.assign(result.launch_url);
    } catch (x) {
      if (popup) popup.close();
      setError(x.message);
    } finally {
      setBusy('');
    }
  };
  const mailParentAvailable = session.role === 'admin' ? users.some(user => user.panel_role === 'client' && user.panel_active !== false && Number(user.domain_count || 0) > 0) : domains.some(domain => !domain.mail_only);
  return <>
      <header className="page-header">
        <div>
          <h1>Grommunio Mail</h1>
          <p>Manage Grommunio groupware mailboxes, aliases, IMAP, SMTP, EWS and ActiveSync.</p>
        </div>
        <div className="page-actions"><button className="secondary" onClick={() => setDomainOpen(true)} disabled={!mailParentAvailable}>Add mail-only subdomain</button><button className="primary" onClick={() => setOpen(true)} disabled={!domains.length}>Create mailbox</button></div>
      </header>
      <section className="table-area">
        <div className="mail-service-rail"><div><i><PanelIcon name="email" size={24} /></i><span><small>{mailStatus.platform || 'Grommunio Mail'}</small><b>{mailStatus.hostname || 'Not configured'}</b></span></div><div><small>Secure IMAP</small><b className={mailStatus.ports?.imaps ? 'status-pass' : 'status-warn'}>{mailStatus.ports?.imaps ? 'Online · port 993' : 'Offline'}</b></div><div><small>Mail submission</small><b className={mailStatus.ports?.submission ? 'status-pass' : 'status-warn'}>{mailStatus.ports?.submission ? 'Online · port 587' : 'Offline'}</b></div>{mailStatus.webmail_url && <a className="primary" href={mailStatus.webmail_url} target="_blank" rel="noreferrer">Open Grommunio Web</a>}</div>
        <p className="mail-domain-note">Mailboxes can use any hosted domain or mail-only subdomain. Their MX record always points to <b>{mailStatus.hostname || 'the configured mail server'}</b>; the panel stores every record in the correct parent DNS zone.</p>
        {error && <div className="form-error">{error}</div>}
        {session.role === 'admin' && <details className="resource-disclosure"><summary>System inbox & routing</summary><section className="owner-mail-card"><div><h2>Panel system inbox</h2><p>Hidden service addresses deliver to the customer’s primary mailbox and archive a copy here. The archive is receive-only and ordinary customer mail remains private.</p></div><div className="page-actions"><button className="secondary" onClick={applyOwnerAddresses} disabled={!!busy}>{busy === 'owner-addresses' ? 'Updating…' : 'Update routing'}</button><button className="primary" onClick={openSystemMailbox} disabled={!!busy || !ownerMail.system_mailbox_configured}>{busy === 'system-mailbox' ? 'Opening…' : 'Open system inbox'}</button></div><small>Routing active for {ownerMail.domains.length} mail domain(s) · service aliases are hidden from customer mailbox lists</small></section></details>}
        <details className="resource-disclosure"><summary>Email domains</summary><section className="mail-domain-manager"><header><div><h2>Email domains</h2><p>Hosted website domains are linked automatically. Add a mail-only subdomain here without creating another website.</p></div></header><div>{domains.map(domain => <article key={domain.domain}><span><b>{domain.domain}</b><small>{session.role === 'admin' ? `Client: ${domain.owner} · ` : ''}DNS zone: {domain.dns_parent}</small></span><strong>{domain.mail_only ? 'Mail-only subdomain' : 'Hosted domain'}</strong>{domain.mail_only && <button className="secondary" onClick={() => removeDomain(domain)} disabled={!!busy}>{busy === `domain-${domain.domain}` ? 'Deleting…' : 'Delete email domain'}</button>}</article>)}{!domains.length && <div className="empty">No email domains yet. Add a website before creating mailboxes or mail-only subdomains.</div>}</div></section></details>
        <h2 className="table-section-title">Mailboxes and forwarding</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Email</th><th>Domain</th><th>Destination</th><th>Quota MB</th><th>Status</th><th>Created</th><th></th></tr>
            </thead>
            <tbody>
              {emails.map(e => <tr key={e.id}>
                  <td><b>{e.full_email}</b></td>
                  <td>{e.domain}</td>
                  <td>{e.destination || '—'}</td>
                  <td>{e.quota_mb}</td>
                  <td>{e.status}</td>
                  <td>{e.created_at}</td>
                  <td><div className="table-actions">{session.role === 'admin' && !e.destination && <button className="secondary" onClick={() => openAsMailbox(e)} disabled={!!busy}>{busy === `open-${e.id}` ? 'Opening…' : 'Open mailbox'}</button>}<button className="secondary" onClick={() => setEditing(e)} disabled={!!busy}>Edit</button><button className="secondary" onClick={() => remove(e)} disabled={!!busy}>{busy === `email-${e.id}` ? 'Deleting…' : 'Delete'}</button></div></td>
                </tr>)}
            </tbody>
          </table>
          {!emails.length && <div className="empty">No mailbox accounts yet.</div>}
        </div>
      </section>
      {open && <CreateEmailAccount session={session} domains={domains} onClose={() => setOpen(false)} onDone={() => {
      setOpen(false);
      load();
    }} />}
      {editing && <EditEmailAccount session={session} email={editing} onClose={() => setEditing(null)} onDone={() => {
      setEditing(null);
      load();
    }} />}
      {domainOpen && <CreateMailDomain session={session} users={users} onClose={() => setDomainOpen(false)} onDone={() => {
      setDomainOpen(false);
      load();
    }} />}
    </>;
}
