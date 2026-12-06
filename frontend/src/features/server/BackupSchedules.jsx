export default function BackupSchedules({
  createBackupSchedule,
  backupForm,
  setBackupForm,
  overview,
  WEEKDAYS,
  BackupDestinationFields,
  busy,
  backupSchedules,
  describeBackupSchedule,
  backupScheduleAction
}) {
  return <section className="tools-panel backup-scheduler">
        <header><div><h2>Scheduled backups</h2><p>Back up daily, weekly or monthly to this server, Google Drive, S3, FTP or SFTP. Times use the server timezone.</p></div></header>
        <form className="backup-schedule-form" onSubmit={createBackupSchedule}>
          <label>Website<select value={backupForm.domain} onChange={event => setBackupForm(current => ({
          ...current,
          domain: event.target.value
        }))} required><option value="">Choose website</option>{overview.domains.map(domain => <option key={domain.domain} value={domain.domain}>{domain.domain}</option>)}</select></label>
          <label>Frequency<select value={backupForm.frequency} onChange={event => setBackupForm(current => ({
          ...current,
          frequency: event.target.value
        }))}><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option></select></label>
          {backupForm.frequency === 'weekly' && <label>Day<select value={backupForm.weekday} onChange={event => setBackupForm(current => ({
          ...current,
          weekday: Number(event.target.value)
        }))}>{WEEKDAYS.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label>}
          {backupForm.frequency === 'monthly' && <label>Day of month<input type="number" min="1" max="28" value={backupForm.monthday} onChange={event => setBackupForm(current => ({
          ...current,
          monthday: Number(event.target.value)
        }))} /></label>}
          <label>Time (server)<div className="time-fields"><input aria-label="Backup hour" type="number" min="0" max="23" value={backupForm.hour} onChange={event => setBackupForm(current => ({
            ...current,
            hour: Number(event.target.value)
          }))} /><span>:</span><input aria-label="Backup minute" type="number" min="0" max="59" value={backupForm.minute} onChange={event => setBackupForm(current => ({
            ...current,
            minute: Number(event.target.value)
          }))} /></div></label>
          <label>Keep latest<input type="number" min="1" max="30" value={backupForm.retention} onChange={event => setBackupForm(current => ({
          ...current,
          retention: Number(event.target.value)
        }))} /></label>
          <BackupDestinationFields form={backupForm} setForm={setBackupForm} />
          <button className="primary" disabled={busy === 'backup-schedule-create' || !overview.domains.length}>{busy === 'backup-schedule-create' ? 'Saving…' : 'Add schedule'}</button>
        </form>
        <div className="backup-schedule-list">{backupSchedules.map(item => <article key={item.id}><div><b>{item.domain}</b><small>{describeBackupSchedule(item)} · keep {item.retention} · {item.destination_type === 'google_drive' ? 'Google Drive' : (item.destination_type || 'local').toUpperCase()}</small></div><div><small>Last run</small><b>{item.last_run_at || 'Not run yet'}</b>{item.last_status === 'failed' && <em>{item.last_error}</em>}</div><strong className={item.enabled ? 'status-pass' : 'status-warn'}>{item.enabled ? 'Enabled' : 'Paused'}</strong><div><button className="secondary" disabled={!!busy} onClick={() => backupScheduleAction(item, 'run')}>Run now</button><button className="secondary" disabled={!!busy} onClick={() => backupScheduleAction(item, 'toggle')}>{item.enabled ? 'Pause' : 'Enable'}</button><button className="secondary danger" disabled={!!busy} onClick={() => backupScheduleAction(item, 'delete')}>Delete</button></div></article>)}{!backupSchedules.length && <div className="empty">No scheduled backups yet.</div>}</div>
      </section>;
}
