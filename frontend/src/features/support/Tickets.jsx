import { dialogs } from '../../components/ui/dialogs.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function Tickets({
  session
}) {
  const [tickets, setTickets] = useState([]);
  const [support, setSupport] = useState({
    domains: [],
    customers: [],
    overview: {},
    can_contact_owner: false
  });
  const [filter, setFilter] = useState('all');
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);
  const [replyFor, setReplyFor] = useState(null);
  const [reply, setReply] = useState('');
  const [form, setForm] = useState({
    domain: '',
    subject: '',
    body: '',
    priority: 'normal',
    contact_owner: false
  });
  const [viewing, setViewing] = useState(null);
  const load = () => api('/tickets').then(d => {
    setTickets(asArray(d?.tickets));
    setSupport({
      domains: asArray(d?.domains),
      customers: asArray(d?.customers),
      overview: d?.overview || {},
      can_contact_owner: Boolean(d?.can_contact_owner)
    });
  }).catch(x => setError(x.message));
  useEffect(() => {
    load();
  }, []);
  async function createTicket(e) {
    e.preventDefault();
    try {
      await api('/tickets', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify(form)
      });
      setOpen(false);
      setForm({
        domain: '',
        subject: '',
        body: '',
        priority: 'normal',
        contact_owner: false
      });
      load();
    } catch (x) {
      setError(x.message);
    }
  }
  async function replyTicket(tid) {
    if (!reply.trim()) return;
    try {
      await api(`/tickets/${tid}/reply`, {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          message: reply
        })
      });
      setReply('');
      setReplyFor(null);
      load();
    } catch (x) {
      setError(x.message);
    }
  }
  async function openTicket(ticketId) {
    setError('');
    try {
      const data = await api(`/tickets/${ticketId}`);
      setViewing({
        ticket: data?.ticket || null,
        replies: asArray(data?.replies)
      });
      setReply('');
      setReplyFor(null);
    } catch (x) {
      setError(x.message);
    }
  }
  async function deleteTicket(ticketId) {
    if (!(await dialogs.confirm(`Delete ticket #${ticketId}? This cannot be undone.`))) return;
    setError('');
    try {
      await api(`/tickets/${ticketId}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      if (replyFor === ticketId) setReplyFor(null);
      if (viewing?.ticket?.id === ticketId) setViewing(null);
      load();
    } catch (x) {
      setError(x.message);
    }
  }
  async function updateStatus(tid, status) {
    try {
      await api(`/tickets/${tid}/status`, {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          status
        })
      });
      load();
    } catch (x) {
      setError(x.message);
    }
  }
  const shownTickets = filter === 'all' ? tickets : filter === 'urgent' ? tickets.filter(ticket => ticket.priority === 'urgent' && ticket.status !== 'closed') : tickets.filter(ticket => ticket.status === filter);
  const openNew = (owner = false) => {
    setForm({
      domain: '',
      subject: owner ? 'Reseller support request' : '',
      body: '',
      priority: 'normal',
      contact_owner: owner
    });
    setOpen(true);
  };
  return <>
      <header className="page-header">
        <div>
          <h1>{session.role === 'admin' ? 'Support overview' : 'Support'}</h1>
          <p>{session.role === 'admin' ? 'View and manage every customer support request.' : session.role === 'reseller' ? 'Support your customers and contact the server owner when you need help.' : 'Get help with the domains and services linked to your account.'}</p>
        </div>
        <div className="page-actions">{support.can_contact_owner && <button className="secondary" onClick={() => openNew(true)}>Contact server owner</button>}<button className="primary" onClick={() => openNew(false)}>New ticket</button></div>
      </header>
      <section className="support-workspace">
        {error && <div className="form-error">{error}</div>}
        <div className="support-metrics">
          <div><small>All tickets</small><strong>{support.overview.all || 0}</strong></div>
          <div><small>Open</small><strong>{support.overview.open || 0}</strong></div>
          <div><small>In progress</small><strong>{support.overview.in_progress || 0}</strong></div>
          <div><small>Urgent</small><strong>{support.overview.urgent || 0}</strong></div>
        </div>
        <div className="support-main">
          <aside className="support-filters"><h3>Tickets</h3>{[['all', 'All tickets'], ['open', 'Open'], ['in_progress', 'In progress'], ['urgent', 'Urgent'], ['closed', 'Closed']].map(([value, label]) => <button key={value} className={filter === value ? 'active' : ''} onClick={() => setFilter(value)}><span>{label}</span><b>{support.overview[value] || 0}</b></button>)}{support.domains.length > 0 && <div className="support-linked"><h3>Linked domains</h3>{support.domains.map(item => <span key={item.domain}>{item.domain}</span>)}</div>}{session.role === 'reseller' && <div className="support-linked"><h3>Your customers</h3>{support.customers.map(item => <span key={item.username}>{item.username}<small>{item.active ? 'Active' : 'Suspended'}</small></span>)}</div>}</aside>
          <div className="table-wrap support-ticket-list">
          <table>
            <thead>
              <tr><th>ID</th><th>Subject</th><th>Requester</th><th>Domain</th><th>Priority</th><th>Status</th><th>Updated</th><th></th></tr>
            </thead>
            <tbody>
              {shownTickets.map(t => <tr key={t.id}>
                  <td>#{t.id}</td>
                  <td><b>{t.subject}</b><div>{t.body?.slice(0, 60)}</div></td>
                  <td><b>{t.requester}</b>{t.target_role === 'owner' && <small className="owner-escalation">Server owner</small>}</td>
                  <td>{t.domain || '—'}</td>
                  <td>{t.priority}</td>
                  <td>
                    <select value={t.status} onChange={e => updateStatus(t.id, e.target.value)}>
                      <option value="open">Open</option>
                      <option value="in_progress">In progress</option>
                      <option value="closed">Closed</option>
                    </select>
                  </td>
                  <td>{t.updated_at}</td>
                  <td>
                    <button className="secondary" onClick={() => {
                    setReplyFor(t.id);
                  }}>Reply</button>
                    <button className="secondary" onClick={() => openTicket(t.id)}>View</button>
                    <button className="secondary" onClick={() => deleteTicket(t.id)}>Delete</button>
                  </td>
                </tr>)}
            </tbody>
          </table>
          {!shownTickets.length && <div className="empty-state-card"><h2>No tickets in this view</h2><p>Choose another filter or create a support request.</p></div>}
          </div>
        </div>
      </section>

      {open && <Drawer title={form.contact_owner ? 'Contact server owner' : 'New support ticket'} onClose={() => setOpen(false)}>
          <form onSubmit={createTicket}>
            <label>
              Linked domain (optional)
              <select value={form.domain} onChange={e => setForm({
            ...form,
            domain: e.target.value
          })}><option value="">General support</option>{support.domains.map(item => <option key={item.domain} value={item.domain}>{item.domain}</option>)}</select>
            </label>
            <label>
              Subject
              <input value={form.subject} onChange={e => setForm({
            ...form,
            subject: e.target.value
          })} required />
            </label>
            <label>
              Priority
              <select value={form.priority} onChange={e => setForm({
            ...form,
            priority: e.target.value
          })}>
                <option>low</option><option>normal</option><option>high</option><option>urgent</option>
              </select>
            </label>
            <label>
              Message
              <textarea rows="4" value={form.body} onChange={e => setForm({
            ...form,
            body: e.target.value
          })} required />
            </label>
            <footer>
              <button className="secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
              <button className="primary">Create ticket</button>
            </footer>
          </form>
        </Drawer>}
      {replyFor && <Drawer title={`Reply to ticket #${replyFor}`} onClose={() => {
      setReplyFor(null);
      setReply('');
    }}>
          <form onSubmit={e => {
        e.preventDefault();
        replyTicket(replyFor);
      }}>
            <label>
              Message
              <textarea rows="6" value={reply} onChange={e => setReply(e.target.value)} />
            </label>
            <footer>
              <button type="button" className="secondary" onClick={() => {
            setReplyFor(null);
            setReply('');
          }}>Cancel</button>
              <button className="primary">Post reply</button>
            </footer>
          </form>
        </Drawer>}
      {viewing?.ticket && <Drawer title={`Support ticket #${viewing.ticket.id}`} className="ticket-drawer" onClose={() => setViewing(null)}>
          <div className="ticket-workspace">
            <section className="ticket-summary">
              <div className="ticket-summary-heading">
                <div><span className="ticket-kicker">{viewing.ticket.domain || 'General support'}</span><h3>{viewing.ticket.subject}</h3></div>
                <span className={`ticket-status ticket-status-${viewing.ticket.status}`}>{viewing.ticket.status.replace('_', ' ')}</span>
              </div>
              <dl>
                <div><dt>Requester</dt><dd>{viewing.ticket.requester}</dd></div>
                <div><dt>Priority</dt><dd className={`ticket-priority ticket-priority-${viewing.ticket.priority}`}>{viewing.ticket.priority}</dd></div>
                <div><dt>Opened</dt><dd>{viewing.ticket.created_at}</dd></div>
              </dl>
            </section>

            <section className="ticket-thread" aria-label="Ticket conversation">
              <div className="ticket-thread-label"><span>Conversation</span><b>{viewing.replies.length + 1} message{viewing.replies.length ? 's' : ''}</b></div>
              <article className="ticket-message">
                <div className="ticket-message-avatar">{(viewing.ticket.requester || '?')[0].toUpperCase()}</div>
                <div className="ticket-message-content">
                  <header><b>{viewing.ticket.requester}</b><time>{viewing.ticket.created_at}</time></header>
                  <p>{viewing.ticket.body}</p>
                </div>
              </article>
              {viewing.replies.map(item => {
            const ownMessage = item.author === session.username;
            return <article className={`ticket-message${ownMessage ? ' is-own' : ''}`} key={item.id}>
                    <div className="ticket-message-avatar">{(item.author || '?')[0].toUpperCase()}</div>
                    <div className="ticket-message-content">
                      <header><b>{item.author}</b><time>{item.created_at}</time></header>
                      <p>{item.message}</p>
                    </div>
                  </article>;
          })}
              {!viewing.replies.length && <p className="ticket-awaiting">No replies yet — write the first response below.</p>}
            </section>
          </div>
          <form className="ticket-composer" onSubmit={event => {
        event.preventDefault();
        replyTicket(viewing.ticket.id).then(() => openTicket(viewing.ticket.id));
      }}>
            <label htmlFor="ticket-reply">Reply</label>
            <textarea id="ticket-reply" rows="4" value={reply} onChange={event => setReply(event.target.value)} placeholder="Write a helpful response…" />
            <footer><span>{reply.length ? `${reply.length} characters` : 'The requester will be notified'}</span><button className="primary" disabled={!reply.trim()}>Send reply</button></footer>
          </form>
        </Drawer>}
    </>;
}
