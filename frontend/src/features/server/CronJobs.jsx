export default function CronJobs({
  createTask,
  form,
  setForm,
  overview,
  busy,
  tasks,
  taskAction,
  runOutput
}) {
  return <section className="tools-panel"><header><div><h2>Cron jobs</h2><p>Commands run as the selected website owner and write output to ~/logs/cron.log.</p></div></header>
        <form className="cron-form" onSubmit={createTask}>
          <label>Name<input value={form.name} maxLength="80" onChange={event => setForm(current => ({
          ...current,
          name: event.target.value
        }))} required /></label>
          <label>Website<select value={form.domain} onChange={event => setForm(current => ({
          ...current,
          domain: event.target.value
        }))} required><option value="">Choose website</option>{overview.domains.map(domain => <option key={domain.domain} value={domain.domain}>{domain.domain}</option>)}</select></label>
          <label>Schedule<input className="mono" value={form.schedule} onChange={event => setForm(current => ({
          ...current,
          schedule: event.target.value
        }))} required /></label>
          <label className="cron-command">Command<input className="mono" value={form.command} onChange={event => setForm(current => ({
          ...current,
          command: event.target.value
        }))} required /></label>
          <button className="primary" disabled={busy === 'create' || !overview.domains.length}>{busy === 'create' ? 'Adding…' : 'Add cron job'}</button>
        </form>
        <div className="task-list">{tasks.map(task => <article key={task.id}><span><b>{task.name}</b><small>{task.owner}{task.domain ? ` · ${task.domain}` : ''}</small></span><code>{task.schedule}</code><code>{task.command}</code><strong className={task.enabled ? 'status-pass' : 'status-warn'}>{task.enabled ? 'Enabled' : 'Paused'}</strong><div><button className="secondary" disabled={!!busy} onClick={() => taskAction(task, 'run')}>Run now</button><button className="secondary" disabled={!!busy} onClick={() => taskAction(task, 'toggle')}>{task.enabled ? 'Pause' : 'Enable'}</button><button className="secondary danger" disabled={!!busy} onClick={() => taskAction(task, 'delete')}>Delete</button></div></article>)}{!tasks.length && <div className="empty">No scheduled tasks yet.</div>}</div>
        {runOutput && <pre className="tool-output">{runOutput}</pre>}
      </section>;
}
