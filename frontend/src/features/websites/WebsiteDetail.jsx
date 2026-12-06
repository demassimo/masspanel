import ContextTabs from '../../components/ui/ContextTabs.jsx';
import ActionMenu from '../../components/ui/ActionMenu.jsx';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { domainHref } from '../../lib/domainContext.js';
import { pagesForSession } from '../../app/pagesForSession.js';
import { ROUTES } from '../../app/routes.js';
import { dialogs } from '../../components/ui/dialogs.js';
import PageHeader from '../../components/ui/PageHeader.jsx';
import Notice from '../../components/ui/Notice.jsx';
import WebsiteRedirects from './WebsiteRedirects.jsx';
export default function WebsiteDetail({
  site,
  session,
  reload
}) {
  const [pane, setPane] = useState('overview');
  const [mode, setMode] = useState(site.ssl_mode || 'disabled'),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [notice, setNotice] = useState('');
  const allowed = pagesForSession(session);
  const links = [['files', 'Files'], ['databases', 'Databases'], ['apps', 'Applications'], ['dns', 'DNS'], ['email', 'Email'], ['ssl', 'Certificates'], ['backups', 'Backups']].filter(([page]) => allowed.includes(page));
  async function act(action) {
    if (action === 'delete' && !(await dialogs.confirm(`Delete ${site.domain}? This removes its hosting configuration and can interrupt the website. Keep a current backup before continuing.`))) return;
    if (action === 'suspend' && !(await dialogs.confirm(`Suspend ${site.domain}? Visitors will no longer be able to use this website.`))) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api(`/domains/${encodeURIComponent(site.domain)}${action === 'delete' ? '' : '/' + action}`, {
        method: action === 'delete' ? 'DELETE' : 'POST',
        csrf: session.csrf,
        ...(action === 'ssl' ? {
          body: JSON.stringify({
            mode
          })
        } : {})
      });
      if (action === 'delete') {
        window.location.assign('/websites');
        return;
      }
      await reload();
      setNotice(action === 'ssl' ? 'HTTPS configuration saved. Review certificate status and public reachability.' : 'Website state updated.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <><a href="/websites">← All websites</a><PageHeader title={site.domain} description={`Client: ${site.owner}`}><a className="secondary" href={`${site.ssl_mode === 'disabled' ? 'http' : 'https'}://${site.domain}`} target="_blank" rel="noreferrer">Open website</a></PageHeader><div className="website-tool-row"><div>{links.slice(0, 3).map(([page, label]) => <a className="secondary" key={page} href={domainHref(ROUTES[page], site.domain)}>{label}</a>)}</div><ActionMenu label="More website tools" items={links.slice(3).map(([page, label]) => ({
        label,
        href: domainHref(ROUTES[page], site.domain)
      }))} /></div><ContextTabs label="Website settings" value={pane} onChange={setPane} items={[{
      id: 'overview',
      label: 'Overview'
    }, ...(allowed.includes('ssl') ? [{
      id: 'https',
      label: 'HTTPS'
    }] : []), {
      id: 'redirects',
      label: 'Redirects'
    }, ...(session.role === 'admin' ? [{
      id: 'administration',
      label: 'Administration'
    }] : [])]} /><div key={pane} className="context-pane" role="tabpanel" aria-label={pane}><Notice tone="error">{error}</Notice><Notice tone="success">{notice}</Notice>
 {pane === 'overview' ? <><h2>Website overview</h2><p>Choose a tool above to work on this website. Use the settings tabs to configure HTTPS, redirects or administrative actions.</p><dl className="resource-facts"><div><dt>Status</dt><dd>{site.suspended ? 'Suspended' : 'Active'}</dd></div><div><dt>Created</dt><dd>{site.created_at}</dd></div><div><dt>Document root</dt><dd>{site.webroot}</dd></div></dl></> : null}
 {pane === 'https' && allowed.includes('ssl') ? <section className="resource-section"><h2>HTTPS</h2><form className="resource-form" onSubmit={e => {
          e.preventDefault();
          act('ssl');
        }}><label>Certificate mode<select value={mode} onChange={e => setMode(e.target.value)}><option value="disabled">Disabled</option><option value="self">Self-signed certificate</option><option value="letsencrypt">Let's Encrypt</option></select></label><p>A selected mode is configuration, not proof that the certificate is valid or the website is reachable.</p><footer><button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></footer></form></section> : null}
 {pane === 'redirects' ? <WebsiteRedirects domain={site.domain} session={session} /> : null}{pane === 'administration' && session.role === 'admin' ? <section className="resource-section"><h2>Website administration</h2><p>These actions affect access to this website.</p><div className="page-actions"><button disabled={busy} onClick={() => act(site.suspended ? 'unsuspend' : 'suspend')}>{site.suspended ? 'Resume website' : 'Suspend website'}</button><button className="danger" disabled={busy} onClick={() => act('delete')}>Delete website</button></div></section> : null}</div></>;
}
