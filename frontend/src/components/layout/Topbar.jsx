import { useState } from 'react';
import { navigationFor, groupFor } from '../../app/navigation.js';
import { pageLabel } from '../../app/pageLabel.js';
import { ROUTES } from '../../app/routes.js';
import PanelIcon from '../PanelIcon.jsx';
export function Topbar({
  session,
  page,
  onMenu
}) {
  const [search, setSearch] = useState('');
  const matches = navigationFor(session).flatMap(group => group.pages).filter(id => (pageLabel[id] || id).toLowerCase().includes(search.toLowerCase()));
  return <header className="mp-topbar"><button className="menu-button" aria-label="Open navigation" onClick={onMenu}>☰</button><div className="mp-breadcrumb"><span>{groupFor(page)?.label || 'MassPanel'}</span><span aria-hidden="true">/</span><strong>{pageLabel[page]}</strong></div>
 <div className="mp-search"><PanelIcon name="search" /><input aria-label="Search MassPanel" placeholder="Search MassPanel" value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => {
        if (e.key === 'Escape') setSearch('');
      }} />{search ? <div className="search-results">{matches.length ? matches.map(id => <a key={id} href={ROUTES[id]}>{pageLabel[id]}</a>) : <p>No matching tools.</p>}</div> : null}</div>
 <a className="mp-account" href={ROUTES.account} aria-label="Account security"><span>{session.username[0]?.toUpperCase()}</span><b>{session.username}</b></a></header>;
}
