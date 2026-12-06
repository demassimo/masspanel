import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import Notice from '../../components/ui/Notice.jsx';
import Status from '../../components/ui/Status.jsx';
export default function MaintenancePanel({
  session
}) {
  const [data, setData] = useState(null),
    [busy, setBusy] = useState(''),
    [error, setError] = useState(''),
    [notice, setNotice] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    const refresh = () => api('/maintenance', {
      signal: controller.signal
    }).then(setData).catch(e => {
      if (!controller.signal.aborted) setError(e.message);
    });
    refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') refresh();
    }, 15000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);
  async function act(name, action) {
    setBusy(name);
    setError('');
    try {
      setData(await api(`/maintenance/${name}`, {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          action
        })
      }));
      setNotice(action === 'run' ? 'Job queued for the next worker run.' : 'Maintenance preferences saved.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy('');
    }
  }
  return <section className="ops-card"><h2>Automatic maintenance</h2><p>Due jobs run in the background. Pausing website backup setup leaves existing schedules running.</p><Notice tone="error">{error}</Notice><Notice>{notice}</Notice>{!data ? <p>Loading maintenance…</p> : data.jobs.map(job => <div className="ops-row" key={job.name}><div><strong>{job.label}</strong><p>{job.detail || 'Waiting for the first run.'}</p><small>Last run: {job.last_run ? new Date(job.last_run * 1000).toLocaleString() : 'Not yet'}</small></div><div className="ops-actions"><Status>{!job.enabled ? 'Paused' : job.status}</Status><button disabled={!!busy || job.status === 'running'} onClick={() => act(job.name, job.enabled ? 'pause' : 'resume')}>{job.enabled ? 'Pause' : 'Resume'}</button><button disabled={!!busy || !job.enabled || job.status === 'running'} onClick={() => act(job.name, 'run')}>Queue now</button></div></div>)}<p>{data?.backup_scope}</p></section>;
}
