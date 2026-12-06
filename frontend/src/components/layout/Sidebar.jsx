import { useEffect, useRef, useState } from 'react';
import PanelIcon from '../PanelIcon.jsx';
import { navigationFor } from '../../app/navigation.js';
import { ROUTES } from '../../app/routes.js';
export function Sidebar({
  session,
  page,
  product,
  onLogout,
  onStopImpersonation,
  open,
  onClose
}) {
  const groups = navigationFor(session);
  const ref = useRef(null);
  const [mobile, setMobile] = useState(() => window.matchMedia('(max-width:760px)').matches);
  useEffect(() => {
    const media = window.matchMedia('(max-width:760px)');
    const update = () => setMobile(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement;
    ref.current?.querySelector('a')?.focus();
    const handler = e => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'Tab') {
        const nodes = [...ref.current.querySelectorAll('a,button')],
          first = nodes[0],
          last = nodes.at(-1);
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener('keydown', handler);
    return () => {
      document.removeEventListener('keydown', handler);
      previous?.focus();
    };
  }, [open]);
  return <><button className="nav-scrim" hidden={!open} aria-label="Close navigation" onClick={onClose} /><aside ref={ref} className={`mp-sidebar ${open ? 'is-open' : ''}`} aria-label="Main navigation" inert={mobile && !open}>
 <a className="mp-brand" href={ROUTES.overview}><span className="mp-mark">{product.panel_name?.[0] || 'M'}</span>{product.panel_name}</a>
 <nav>{groups.map(group => <a key={group.id} href={ROUTES[group.pages[0]]} className={group.pages.includes(page) ? 'is-active' : ''} aria-current={group.pages.includes(page) ? 'page' : undefined}><PanelIcon name={group.id} size={20} /><span>{group.label}</span></a>)}</nav>
 <div className="mp-session"><strong>{session.username}</strong><span>{session.role === 'admin' ? 'Administrator' : 'Client'}</span><button onClick={onLogout}>Sign out</button></div>
 {session.impersonating_as ? <button className="impersonation-exit" onClick={onStopImpersonation}>Return to administrator</button> : null}
 </aside></>;
}
