import { useState, useCallback } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
import ContextTabs from '../../components/ui/ContextTabs.jsx';
import { InstalledApplications } from './InstalledApplications.jsx';
import { WordPressDiscovery } from './WordPressDiscovery.jsx';
import { InstallWordPress } from './InstallWordPress.jsx';
export function Applications({
  session
}) {
  const [view, setView] = useState('installed');
  const [discovery, setDiscovery] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [apps, setApps] = useState([]);
  const [domains, setDomains] = useState([]);
  const [open, setOpen] = useState(false);
  const [catalog, setCatalog] = useState([]);
  const [selectedApp, setSelectedApp] = useState(null);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(null);
  const load = useCallback(() => api('/apps').then(data => {
    const nextCatalog = asArray(data?.catalog);
    setApps(asArray(data?.apps));
    setDiscovery(data?.discovery || null);
    setDomains(asArray(data?.available_domains));
    setCatalog(nextCatalog);
    setSelectedApp(current => current || nextCatalog[0] || null);
  }).catch(x => setError(x.message)), []);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!discovery?.enabled || !discovery.pending) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load, discovery?.enabled, discovery?.pending]);
  async function scan() {
    setScanning(true); setError('');
    try {
      const result = await api('/apps/discover', { method: 'POST', csrf: session.csrf, body: '{}' });
      setDiscovery(result.discovery);
    } catch (e) { setError(e.message); } finally { setScanning(false); }
  }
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
      <header className="page-header app-page-header"><div><h1>Applications</h1><p>Manage existing websites or install something new.</p></div><button className="primary" onClick={() => chooseApplication(catalog[0])} disabled={!domains.length || !catalog.length}>Install application</button></header>
      {error && <div className="form-error">{error}</div>}
      <ContextTabs label="Application views" value={view} onChange={setView} items={[{ id: 'installed', label: `Installed (${apps.length})` }, { id: 'catalog', label: 'Install new' }]} />
      {view === 'installed' ? <>
        <WordPressDiscovery discovery={discovery} scanning={scanning} scan={scan} />
        <InstalledApplications apps={apps} session={session} busy={busy} act={act} openAsAdministrator={openAsAdministrator} />
      </> : <>
      <section className="app-catalog-toolbar"><label className="search-box"><span>⌕</span><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search applications…" /></label><div className="app-categories">{categories.map(item => <button key={item} className={`app-category ${category === item ? 'active' : ''}`} onClick={() => setCategory(item)}>{item}</button>)}</div></section>
      {category === 'All' && !search && catalog.find(item => item.featured) && (() => {
      const item = catalog.find(entry => entry.featured);
      return <section className="featured-application"><div className={`app-logo ${item.slug}`}>{item.icon}</div><div><small className="featured-kicker">Featured application</small><h2>{item.name}</h2><p>{item.summary}</p><span className="app-requirements">{item.requirements}</span></div><button className="primary" onClick={() => chooseApplication(item)} disabled={!domains.length}>Install</button></section>;
    })()}
      <section className="app-catalog-table"><header className="app-catalog-head"><span>Application</span><span>Category</span><span>Description</span><span>Requirements</span><span>Action</span></header>
        {visibleCatalog.map(item => <article className="app-catalog-row" key={item.slug}><span className="app-table-name"><i className={`app-logo ${item.slug} small`}>{item.icon}</i><b>{item.name}</b></span><span className="app-category-badge">{item.category}</span><p className="app-catalog-description">{item.summary}</p><span className="app-requirements">{item.requirements}</span><button className="secondary" onClick={() => chooseApplication(item)} disabled={!domains.length}>Install</button></article>)}
        {!visibleCatalog.length && <div className="empty">No applications match this search.</div>}
      </section>
      </>}
      {open && selectedApp && <InstallWordPress session={session} domains={domains} application={selectedApp} onClose={() => setOpen(false)} onDone={() => {
      setOpen(false);
      load();
    }} />}
    </>;
}
