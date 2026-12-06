import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
import { InstallWordPress } from './InstallWordPress.jsx';
export function Applications({
  session
}) {
  const [apps, setApps] = useState([]);
  const [domains, setDomains] = useState([]);
  const [open, setOpen] = useState(false);
  const [catalog, setCatalog] = useState([]);
  const [selectedApp, setSelectedApp] = useState(null);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(null);
  const load = () => api('/apps').then(data => {
    const nextCatalog = asArray(data?.catalog);
    setApps(asArray(data?.apps));
    setDomains(asArray(data?.available_domains));
    setCatalog(nextCatalog);
    setSelectedApp(current => current || nextCatalog[0] || null);
  }).catch(x => setError(x.message));
  useEffect(() => {
    load();
  }, []);
  async function act(item, action) {
    setBusy(`${item.id}-${action}`);
    setError('');
    try {
      await api(`/apps/${item.id}/action`, {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          action
        })
      });
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(null);
    }
  }
  async function openAsAdministrator(item) {
    const popup = window.open('about:blank', '_blank');
    setBusy(`${item.id}-impersonate`);
    setError('');
    try {
      const result = await api(`/apps/${item.id}/impersonate`, {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      if (popup) popup.location.replace(result.launch_url);else window.location.assign(result.launch_url);
    } catch (x) {
      if (popup) popup.close();
      setError(x.message);
    } finally {
      setBusy(null);
    }
  }
  const categories = ['All', ...new Set(catalog.map(item => item.category))];
  const visibleCatalog = catalog.filter(item => (category === 'All' || item.category === category) && `${item.name} ${item.summary} ${item.category}`.toLowerCase().includes(search.trim().toLowerCase()));
  const chooseApplication = item => {
    setSelectedApp(item);
    setOpen(true);
  };
  return <>
      <header className="page-header app-page-header"><div><h1>App Installer</h1><p>Deploy and manage popular self-hosted applications.</p></div><button className="primary" onClick={() => chooseApplication(catalog[0])} disabled={!domains.length || !catalog.length}>Install application</button></header>
      {error && <div className="form-error">{error}</div>}
      <section className="app-catalog-toolbar"><label className="search-box"><span>⌕</span><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search applications…" /></label><div className="app-categories">{categories.map(item => <button key={item} className={`app-category ${category === item ? 'active' : ''}`} onClick={() => setCategory(item)}>{item}</button>)}</div></section>
      {category === 'All' && !search && catalog.find(item => item.featured) && (() => {
      const item = catalog.find(entry => entry.featured);
      return <section className="featured-application"><div className={`app-logo ${item.slug}`}>{item.icon}</div><div><small className="featured-kicker">Featured application</small><h2>{item.name}</h2><p>{item.summary}</p><span className="app-requirements">{item.requirements}</span></div><button className="primary" onClick={() => chooseApplication(item)} disabled={!domains.length}>Install</button></section>;
    })()}
      <section className="app-catalog-table"><header className="app-catalog-head"><span>Application</span><span>Category</span><span>Description</span><span>Requirements</span><span>Action</span></header>
        {visibleCatalog.map(item => <article className="app-catalog-row" key={item.slug}><span className="app-table-name"><i className={`app-logo ${item.slug} small`}>{item.icon}</i><b>{item.name}</b></span><span className="app-category-badge">{item.category}</span><p className="app-catalog-description">{item.summary}</p><span className="app-requirements">{item.requirements}</span><button className="secondary" onClick={() => chooseApplication(item)} disabled={!domains.length}>Install</button></article>)}
        {!visibleCatalog.length && <div className="empty">No applications match this search.</div>}
      </section>
      <section className="table-area installed-apps"><div className="section-heading"><div><h2>Installed applications</h2><p>{apps.length} managed installation{apps.length === 1 ? '' : 's'}</p></div></div><div className="table-wrap"><table><thead><tr><th>Application</th><th>Website</th>{session.role === 'admin' && <th>Owner</th>}<th>Version</th><th>State</th><th>Installed</th><th></th></tr></thead><tbody>{apps.map(item => <tr key={item.id}><td><span className="app-table-name"><i className={`app-logo ${item.application_slug || 'wordpress'} small`}>{item.catalog?.icon || 'W'}</i><b>{item.catalog?.name || 'Application'}</b></span></td><td><a href={`https://${item.domain}`} target="_blank" rel="noreferrer">{item.domain}</a></td>{session.role === 'admin' && <td>{item.owner}</td>}<td>{item.version}</td><td><span className="status"><i />{item.maintenance ? 'Maintenance' : 'Active'}</span></td><td>{item.installed_at}</td><td className="app-actions">{item.catalog?.engine === 'wordpress' ? <button className="secondary" disabled={busy === `${item.id}-impersonate`} onClick={() => openAsAdministrator(item)}>{busy === `${item.id}-impersonate` ? 'Opening…' : 'Open admin'}</button> : <a className="secondary" href={`https://${item.domain}${item.catalog?.admin_path || '/'}`} target="_blank" rel="noreferrer">Open admin</a>}{item.catalog?.engine !== 'joomla' && <><button className="secondary" disabled={busy === `${item.id}-update`} onClick={() => act(item, 'update')}>Update</button><button className="secondary" disabled={busy?.startsWith(`${item.id}-`)} onClick={() => act(item, item.maintenance ? 'maintenance_off' : 'maintenance_on')}>{item.maintenance ? 'Go live' : 'Maintenance'}</button></>}</td></tr>)}</tbody></table>{!apps.length && <div className="empty">No applications installed yet. Choose a fresh website from the catalog.</div>}</div></section>
      {open && selectedApp && <InstallWordPress session={session} domains={domains} application={selectedApp} onClose={() => setOpen(false)} onDone={() => {
      setOpen(false);
      load();
    }} />}
    </>;
}
