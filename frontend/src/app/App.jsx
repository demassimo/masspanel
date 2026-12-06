import { Suspense, useEffect, useState } from 'react';
import { usePanelSession } from './usePanelSession.js';
import { pages } from './pageRegistry.jsx';
import { pagesForSession } from './pagesForSession.js';
import { pageLabel } from './pageLabel.js';
import { navigate, pageFromPath, ROUTES } from './routes.js';
import { Login } from '../features/auth/Login.jsx';
import { Sidebar } from '../components/layout/Sidebar.jsx';
import { Topbar } from '../components/layout/Topbar.jsx';
import SectionNav from '../components/layout/SectionNav.jsx';
import DialogHost from '../components/ui/DialogHost.jsx';
import { PageErrorBoundary } from '../components/errors/PageErrorBoundary.jsx';
import '../database-viewer.css';
import '../tool-links.css';
export default function App() {
  const state = usePanelSession(),
    {
      session,
      product,
      checking
    } = state;
  const [menuOpen, setMenuOpen] = useState(false);
  const page = pageFromPath(window.location.pathname),
    safePage = session && pagesForSession(session).includes(page) ? page : 'overview';
  useEffect(() => {
    document.title = `${product.panel_name} · ${pageLabel[safePage]}`;
  }, [product.panel_name, safePage]);
  useEffect(() => {
    if (session && (page !== safePage || window.location.pathname === '/')) navigate(safePage, true);
  }, [session, page, safePage]);
  if (checking) return <div className="loading" role="status">Loading MassPanel…</div>;
  if (!session) return <Login product={product} onLogin={state.login} />;
  const Page = pages[safePage];
  return <div className="mp-shell">
 <Sidebar session={session} page={safePage} product={product} onLogout={state.logout} onStopImpersonation={state.stopImpersonation} open={menuOpen} onClose={() => setMenuOpen(false)} />
 <main className="mp-content" inert={menuOpen ? true : undefined}>
 <Topbar session={session} page={safePage} onMenu={() => setMenuOpen(true)} />
 {session.impersonating_as ? <div className="account-impersonation">Viewing client account {session.impersonating_as}. Actions are audited. <button onClick={state.stopImpersonation}>Return to administrator</button></div> : null}
 <SectionNav session={session} page={safePage} />
 <div className="page-body"><PageErrorBoundary resetKey={safePage} onRecover={() => window.location.assign(ROUTES.overview)}><Suspense fallback={<div className="loading">Loading {pageLabel[safePage]}…</div>}>
 <Page session={session} product={product} setPage={navigate} onImpersonate={state.impersonate} onProductChange={state.updateProduct} />
 </Suspense></PageErrorBoundary></div>
 </main><DialogHost />
 </div>;
}
