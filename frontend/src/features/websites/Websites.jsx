import { useState } from 'react';
import { useWebsites } from './useWebsites.js';
import WebsiteToolbar from './WebsiteToolbar.jsx';
import WebsiteTable from './WebsiteTable.jsx';
import WebsiteDetail from './WebsiteDetail.jsx';
import { CreateWebsite } from './CreateWebsite.jsx';
import PageHeader from '../../components/ui/PageHeader.jsx';
import Notice from '../../components/ui/Notice.jsx';
import { domainHref } from '../../lib/domainContext.js';
export function Websites({
  session
}) {
  const {
    domains,
    users,
    health,
    plan,
    error,
    loading,
    load
  } = useWebsites(session);
  const initial = new URLSearchParams(window.location.search);
  const [query, setQuery] = useState(initial.get('q') || ''),
    [owner, setOwner] = useState(initial.get('owner') || ''),
    [status, setStatus] = useState(initial.get('status') || ''),
    [page, setPage] = useState(Number(initial.get('page')) || 1),
    [open, setOpen] = useState(false);
  const requested = initial.get('domain'),
    site = domains.find(d => d.domain === requested);
  function filter(set, key, value) {
    set(value);
    setPage(1);
    const params = new URLSearchParams(window.location.search);
    value ? params.set(key, value) : params.delete(key);
    params.delete('page');
    window.history.replaceState(null, '', `/websites?${params}`);
  }
  function paginate(value) {
    setPage(value);
    const params = new URLSearchParams(window.location.search);
    params.set('page', value);
    window.history.replaceState(null, '', `/websites?${params}`);
  }
  if (loading) return <p role="status">Loading websites…</p>;
  if (requested && site) return <WebsiteDetail site={site} session={session} reload={load} />;
  const filtered = domains.filter(d => (!query || d.domain.toLowerCase().includes(query.toLowerCase())) && (!owner || d.owner === owner) && (!status || Boolean(d.suspended) === (status === 'suspended')));
  const pages = Math.max(1, Math.ceil(filtered.length / 15)),
    current = Math.min(Math.max(1, page), pages);
  return <><PageHeader title="Websites" description="Manage your sites and their hosting services.">{session.role === 'admin' || plan.allow_domain_creation ? <button className="primary" disabled={session.role !== 'admin' && plan.domain_limit !== null && domains.length >= plan.domain_limit} onClick={() => setOpen(true)}>＋ Add website</button> : null}</PageHeader>
 <Notice tone="error">{error}</Notice>{requested && !site ? <Notice>That website is unavailable or outside your account.</Notice> : null}{session.role !== 'admin' ? <p>{domains.length} websites · Plan limit: {plan.domain_limit ?? 'Not specified'} · Creation {plan.allow_domain_creation ? 'allowed' : 'managed by administrator'}</p> : null}
 <WebsiteToolbar query={query} setQuery={v => filter(setQuery, 'q', v)} owner={owner} setOwner={v => filter(setOwner, 'owner', v)} status={status} setStatus={v => filter(setStatus, 'status', v)} owners={[...new Set(domains.map(d => d.owner))].sort()} admin={session.role === 'admin'} />
 <WebsiteTable domains={filtered.slice((current - 1) * 15, current * 15)} health={health} admin={session.role === 'admin'} /><footer className="list-footer"><span>{filtered.length} website{filtered.length === 1 ? '' : 's'}</span><div><button aria-label="Previous page" disabled={current === 1} onClick={() => paginate(current - 1)}>‹</button><span>Page {current} of {pages}</span><button aria-label="Next page" disabled={current === pages} onClick={() => paginate(current + 1)}>›</button></div></footer>
 {session.role === 'admin' ? <Notice>Review availability and certificate warnings in <a href="/analytics?view=health">Analytics & Health</a>. Backup tests verify website files only.</Notice> : null}
 {open ? <CreateWebsite session={session} users={users} onClose={() => setOpen(false)} onDone={name => window.location.assign(domainHref('/websites', name))} /> : null}</>;
}
