import { useState } from 'react';
import { useEffect } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import PanelIcon from '../../components/PanelIcon.jsx';
import { pageLabel } from '../../app/pageLabel.js';
export function Overview({
  session,
  setPage
}) {
  const [health, setHealth] = useState({
    cpu: 0,
    memory: 0,
    disk: 0
  });
  const [domains, setDomains] = useState([]);
  const [users, setUsers] = useState([]);
  const [activity, setActivity] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    Promise.all([api('/health'), api('/domains'), session.role === 'admin' ? api('/users') : Promise.resolve({
      users: []
    }), session.role === 'admin' ? api('/audit') : Promise.resolve({
      items: []
    })]).then(([h, d, u, a]) => {
      setHealth(h);
      setDomains(asArray(d?.domains));
      setUsers(asArray(u?.users));
      setActivity(asArray(a?.items).slice(0, 6));
    }).catch(x => setError(x.message));
  }, []);
  return <>
      <header className="page-header overview-heading">
        <div>
          <h1>Overview</h1>
          <p>Welcome back, {session.username}. Here is what is happening on your server.</p>
        </div>
        <span className="live-indicator"><i /> Server online</span>
      </header>
      {error && <div className="form-error">{error}</div>}
      {session.role === 'admin' ? <div style={{
      display: 'flex',
      gap: 10,
      flexWrap: 'wrap',
      marginBottom: 20
    }}><button className="primary" onClick={() => setPage('websites')}>Set up a website</button><button onClick={() => setPage('analytics')}>Website & server analytics</button><button onClick={() => window.location.assign('/analytics?view=health')}>Hosting health</button></div> : null}
      <div className="dashboard-canvas">
        <section className="dashboard-section health-section">
          <div className="section-title"><h2>Server health</h2><small>Live resource usage</small></div>
          <div className="health-cards">
            {[['CPU', health.cpu, 'Processor load'], ['Memory', health.memory, 'System memory'], ['Disk', health.disk, 'Storage used']].map(([label, value, detail]) => <article className="health-card" key={label}>
                <div className="health-card-icon">{label === 'CPU' ? '⌘' : label === 'Memory' ? '▤' : '▱'}</div>
                <div className="health-card-copy"><span>{label}</span><strong>{value}%</strong><small>{detail}</small></div>
                <div className="health-meter"><i style={{
                width: `${Math.min(100, Number(value) || 0)}%`
              }} /></div>
              </article>)}
          </div>
        </section>
        <div className="dashboard-columns">
          <div className="dashboard-main">
            <section className="dashboard-section">
              <div className="section-title"><h2>Hosting summary</h2></div>
              <div className="summary-row">
                {session.role === 'admin' && <div><span className="summary-icon blue">♙</span><small>Users</small><strong>{users.filter(u => !u.protected).length}</strong></div>}
                <div><span className="summary-icon green">⌂</span><small>Websites</small><strong>{domains.length}</strong></div>
                <div><span className="summary-icon violet">🔒</span><small>SSL enabled</small><strong>{domains.filter(d => d.ssl_mode && d.ssl_mode !== 'disabled').length}</strong></div>
                <div><span className="summary-icon amber">◫</span><small>Healthy resources</small><strong>{[health.cpu, health.memory, health.disk].filter(v => v < 80).length}/3</strong></div>
              </div>
            </section>
            <section className="dashboard-section">
              <div className="section-title"><h2>Quick access</h2><small>Your most-used hosting tools</small></div>
              <div className="quick-tools">
                {(session.role === 'admin' ? ['users', 'websites', 'files', 'databases', 'backups', 'dns', 'email', 'ssl'] : ['websites', 'files', 'databases', 'backups', 'dns', 'email', 'ssl', 'tickets']).map(item => <button key={item} onClick={() => setPage(item)}><i><PanelIcon name={item} size={20} /></i><span>{pageLabel[item] || item}</span><small>Open tool →</small></button>)}
              </div>
            </section>
            {session.role === 'admin' && <section className="dashboard-section activity-panel">
                <div className="section-title"><h2>Recent activity</h2><button onClick={() => setPage('audit')}>View audit log</button></div>
                {activity.map(item => <div className="activity-row" key={item.id}><i /><time>{item.created_at}</time><b>{item.action}</b><span>{item.target || '—'}</span><small>{item.outcome}</small></div>)}
                {!activity.length && <div className="empty">No recent activity.</div>}
              </section>}
          </div>
          <aside className="dashboard-side">
            <section className="dashboard-section service-panel">
              <div className="section-title"><h2>Service status</h2></div>
              <div><span>Nginx web server</span><b className="service-ok">● Running</b></div>
              <div><span>Panel API</span><b className="service-ok">● Running</b></div>
              <div><span>Website hosting</span><b className="service-ok">● Running</b></div>
              <div><span>Grommunio mail &amp; groupware</span><b className="service-ok">● Running</b></div>
            </section>
            <section className="dashboard-section account-panel">
              <div className="section-title"><h2>Account</h2></div>
              <span className="large-avatar">{session.username[0]?.toUpperCase()}</span>
              <strong>{session.username}</strong><small>{session.role === 'admin' ? 'Full server administration' : 'Hosting client access'}</small>
              {session.impersonating_as && <div className="impersonation-note">Supporting {session.impersonating_as}<br />as {session.impersonator}</div>}
            </section>
          </aside>
        </div>
      </div>
    </>;
}
