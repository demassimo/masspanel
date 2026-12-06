import { date, label } from './format.js';
export default function RestoreTests({
  data,
  busy,
  act,
  verify
}) {
  return <>      <section className="health-section"><div className="health-heading"><div><h3>Backup restore rehearsals</h3><p>Restore the latest website-file backup into a private temporary directory, then compare every restored file's checksum. Nothing is executed.</p></div><button disabled={busy} onClick={() => act(data.automatic_drills ? 'drills_off' : 'drills_on')}>{data.automatic_drills ? 'Pause automatic tests' : 'Enable automatic tests'}</button></div>
        <p className="health-note">One queued test runs at a time. Limits: 2 GiB, 50,000 entries, regular files and directories. Links, large archives and interrupted tests need attention. These tests cover local website files; database, mailbox, off-server recovery and application startup require separate rehearsals. A pass verifies archive readability, not that it contains every file your application needs.</p>
        {!data.drills.length ? <p>Create a website backup to run the first restore rehearsal.</p> : data.drills.map(item => <div className="ops-row health-drill" key={item.id}><div><strong>{item.domain}</strong><p>{item.detail || 'Latest backup is waiting for its first test.'}</p><small>Backup #{item.id} · {item.created_at} · Test: {date(item.checked_at)}{item.files != null ? ` · ${item.files} files` : ''}</small>{item.sha256 ? <details><summary>Archive fingerprint</summary><code>{item.sha256}</code></details> : null}</div><div className="ops-actions"><span className={`health-badge ${item.status === 'passed' ? 'good' : 'attention'}`}>{item.status || 'waiting'}</span><button disabled={busy || item.status === 'running' || item.status === 'queued'} onClick={() => verify(item.id)}>Test restore for {item.domain}</button></div></div>)}
        {!data.automatic_drills ? <p>Automatic scheduling is paused. Already queued and manually requested tests still run.</p> : null}
      </section>
</>;
}
