import ContextTabs from '../components/ui/ContextTabs.jsx';
import ServerServices from '../features/server/ServerServices.jsx';
import ServiceHealth from '../features/server/ServiceHealth.jsx';
import BackupSchedules from '../features/server/BackupSchedules.jsx';
import HostingPackages from '../features/server/HostingPackages.jsx';
import CronJobs from '../features/server/CronJobs.jsx';
import PhpAndLogs from '../features/server/PhpAndLogs.jsx';
import { dialogs } from '../components/ui/dialogs.js';
import React, { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
const EMPTY_FORM = {
  name: '',
  domain: '',
  schedule: '0 2 * * *',
  command: ''
};
const EMPTY_BACKUP_SCHEDULE = {
  domain: '',
  frequency: 'daily',
  hour: 2,
  minute: 0,
  weekday: 0,
  monthday: 1,
  retention: 3,
  destination_type: 'local',
  remote_path: 'MassPanel',
  destination_config: {}
};
const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
function ResourceCard({
  label,
  value
}) {
  const amount = Math.max(0, Math.min(100, Number(value || 0)));
  return <article className="tool-stat"><small>{label}</small><strong>{amount.toFixed(1)}%</strong><span><i style={{
        width: `${amount}%`
      }} /></span></article>;
}
function PhpDomainCard({
  domain,
  session,
  onSaved,
  onLogs
}) {
  const [form, setForm] = useState({
    enabled: !!domain.php_enabled,
    memory_limit: domain.php_memory_limit,
    upload_limit: domain.php_upload_limit,
    execution_time: domain.php_execution_time
  });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const save = async () => {
    setBusy(true);
    setMessage('');
    try {
      await api(`/tools/php/${encodeURIComponent(domain.domain)}`, {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify(form)
      });
      setMessage('PHP settings applied.');
      onSaved();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  };
  return <article className="php-domain-card">
    <header><div><b>{domain.domain}</b><small>Owner: {domain.owner}</small></div><label className="mini-switch"><input type="checkbox" checked={form.enabled} onChange={event => setForm(current => ({
          ...current,
          enabled: event.target.checked
        }))} /> PHP-FPM</label></header>
    <div className="php-limit-grid">
      <label>Memory MB<input type="number" min="32" max="2048" value={form.memory_limit} onChange={event => setForm(current => ({
          ...current,
          memory_limit: event.target.value
        }))} /></label>
      <label>Upload MB<input type="number" min="2" max="2048" value={form.upload_limit} onChange={event => setForm(current => ({
          ...current,
          upload_limit: event.target.value
        }))} /></label>
      <label>Timeout sec<input type="number" min="10" max="3600" value={form.execution_time} onChange={event => setForm(current => ({
          ...current,
          execution_time: event.target.value
        }))} /></label>
    </div>
    {message && <small className="tool-message">{message}</small>}
    <footer><button className="secondary" onClick={() => onLogs(domain.domain)}>View logs</button><button className="primary" disabled={busy} onClick={save}>{busy ? 'Applying…' : 'Apply PHP settings'}</button></footer>
  </article>;
}
function BackupDestinationFields({
  form,
  setForm
}) {
  const updateConfig = (key, value) => setForm(current => ({
    ...current,
    destination_config: {
      ...current.destination_config,
      [key]: value
    }
  }));
  return <>
    <label>Destination<select value={form.destination_type} onChange={event => setForm(current => ({
        ...current,
        destination_type: event.target.value,
        destination_config: {}
      }))}><option value="local">This server</option><option value="google_drive">Google Drive</option><option value="s3">S3-compatible storage</option><option value="sftp">SFTP</option><option value="ftp">FTP</option></select></label>
    {form.destination_type !== 'local' && <label>Remote folder<input value={form.remote_path} onChange={event => setForm(current => ({
        ...current,
        remote_path: event.target.value
      }))} placeholder="MassPanel" /></label>}
    {(form.destination_type === 'ftp' || form.destination_type === 'sftp') && <><label>Server<input value={form.destination_config.host || ''} onChange={event => updateConfig('host', event.target.value)} placeholder="backup.example.com" required /></label><label>Port<input type="number" min="1" max="65535" value={form.destination_config.port || (form.destination_type === 'ftp' ? 21 : 22)} onChange={event => updateConfig('port', Number(event.target.value))} required /></label><label>Username<input value={form.destination_config.username || ''} onChange={event => updateConfig('username', event.target.value)} required /></label><label>Password<input type="password" value={form.destination_config.password || ''} onChange={event => updateConfig('password', event.target.value)} autoComplete="new-password" required /></label></>}
    {form.destination_type === 's3' && <><label>HTTPS S3 endpoint<input type="url" value={form.destination_config.endpoint || ''} onChange={e => updateConfig('endpoint', e.target.value)} required /></label><label>Region<input value={form.destination_config.region || ''} onChange={e => updateConfig('region', e.target.value)} required /></label><label>Access key ID<input value={form.destination_config.access_key_id || ''} onChange={e => updateConfig('access_key_id', e.target.value)} required /></label><label>Secret access key<input type="password" autoComplete="new-password" value={form.destination_config.secret_access_key || ''} onChange={e => updateConfig('secret_access_key', e.target.value)} required /></label><p>Start the remote path with your bucket name. These archives contain website files only; use encrypted recovery sets for full server recovery.</p></>}
    {form.destination_type === 'google_drive' && <><label>Google client ID<input value={form.destination_config.client_id || ''} onChange={event => updateConfig('client_id', event.target.value)} /></label><label>Google client secret<input type="password" value={form.destination_config.client_secret || ''} onChange={event => updateConfig('client_secret', event.target.value)} autoComplete="new-password" /></label><label className="backup-token-field">OAuth token JSON<textarea value={form.destination_config.token || ''} onChange={event => updateConfig('token', event.target.value)} placeholder={'{"access_token":"…","token_type":"Bearer","refresh_token":"…","expiry":"…"}'} required /></label></>}
  </>;
}
export default function HostingToolsPage({
  session
}) {
  const [activeTool,setActiveTool]=useState(new URLSearchParams(window.location.search).get('view')||'services');
  const [overview, setOverview] = useState({
    domains: [],
    services: [],
    resources: {}
  });
  const [tasks, setTasks] = useState([]);
  const [services, setServices] = useState([]);
  const [backupSchedules, setBackupSchedules] = useState([]);
  const [backupForm, setBackupForm] = useState(EMPTY_BACKUP_SCHEDULE);
  const [packages, setPackages] = useState([]);
  const [catalog, setCatalog] = useState({});
  const [packageForm, setPackageForm] = useState({
    name: '',
    domain_limit: 10,
    disk_mb: 10240,
    bandwidth_mb: 102400,
    database_limit: 10,
    mailbox_limit: 25,
    cron_limit: 10,
    backup_limit: 5,
    allow_php: true,
    allow_ssh: false
  });
  const [form, setForm] = useState(EMPTY_FORM);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [runOutput, setRunOutput] = useState('');
  const [logs, setLogs] = useState(null);
  const load = async () => {
    setError('');
    try {
      const cronAllowed = session.role === 'admin' || session.features?.cron !== false;
      const [nextOverview, nextTasks, nextPackages, nextServices, nextBackupSchedules] = await Promise.all([api('/tools/overview'), cronAllowed ? api('/cron') : Promise.resolve({
        tasks: []
      }), api('/packages'), session.role === 'admin' ? api('/tools/services') : Promise.resolve({
        services: []
      }), api('/backup-schedules')]);
      setOverview(nextOverview || {
        domains: [],
        services: [],
        resources: {}
      });
      setTasks(Array.isArray(nextTasks?.tasks) ? nextTasks.tasks : []);
      setPackages(Array.isArray(nextPackages?.packages) ? nextPackages.packages : []);
      setServices(Array.isArray(nextServices?.services) ? nextServices.services : []);
      setBackupSchedules(Array.isArray(nextBackupSchedules?.schedules) ? nextBackupSchedules.schedules : []);
      setCatalog(nextPackages?.catalog || {});
      if (!form.domain && nextOverview?.domains?.[0]) setForm(current => ({
        ...current,
        domain: nextOverview.domains[0].domain
      }));
      if (!backupForm.domain && nextOverview?.domains?.[0]) setBackupForm(current => ({
        ...current,
        domain: nextOverview.domains[0].domain
      }));
    } catch (nextError) {
      setError(nextError.message);
    }
  };
  useEffect(() => {
    load();
  }, []);
  const createTask = async event => {
    event.preventDefault();
    setBusy('create');
    setError('');
    try {
      await api('/cron', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify(form)
      });
      setForm(current => ({
        ...EMPTY_FORM,
        domain: current.domain
      }));
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const taskAction = async (task, action) => {
    setBusy(`${action}-${task.id}`);
    setError('');
    setRunOutput('');
    try {
      const result = await api(`/cron/${task.id}${action === 'delete' ? '' : `/${action}`}`, {
        method: action === 'delete' ? 'DELETE' : 'POST',
        csrf: session.csrf,
        body: action === 'delete' ? undefined : '{}'
      });
      if (action === 'run') setRunOutput(result.output || 'Task completed without output.');
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const openLogs = async domain => {
    setBusy('logs');
    setError('');
    try {
      setLogs(await api(`/tools/logs/${encodeURIComponent(domain)}?lines=120`));
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const createPackage = async event => {
    event.preventDefault();
    setBusy('package');
    setError('');
    try {
      await api('/packages', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify(packageForm)
      });
      setPackageForm(current => ({
        ...current,
        name: ''
      }));
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const deletePackage = async item => {
    if (!(await dialogs.confirm(`Delete hosting package ${item.name}?`))) return;
    setBusy(`package-${item.id}`);
    setError('');
    try {
      await api(`/packages/${item.id}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const togglePackageFeature = (packageId, key) => setPackages(current => current.map(item => item.id === packageId ? {
    ...item,
    features: {
      ...item.features,
      [key]: !item.features?.[key]
    }
  } : item));
  const savePackageFeatures = async item => {
    setBusy(`features-${item.id}`);
    setError('');
    try {
      await api(`/packages/${item.id}/features`, {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify({
          features: item.features
        })
      });
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const serviceAction = async (service, action) => {
    if (action === 'stop' && !(await dialogs.confirm(`Stop ${service.label || service.name}? Dependent websites or mail may become unavailable.`))) return;
    setBusy(`service-${service.name}-${action}`);
    setError('');
    try {
      await api(`/tools/services/${encodeURIComponent(service.name)}/${action}`, {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      window.setTimeout(load, action === 'restart' && service.critical ? 3500 : 800);
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const createBackupSchedule = async event => {
    event.preventDefault();
    setBusy('backup-schedule-create');
    setError('');
    try {
      await api('/backup-schedules', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify(backupForm)
      });
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const backupScheduleAction = async (item, action) => {
    if (action === 'delete' && !(await dialogs.confirm(`Delete the backup schedule for ${item.domain}? Existing backup files will remain.`))) return;
    setBusy(`backup-schedule-${item.id}-${action}`);
    setError('');
    try {
      await api(`/backup-schedules/${item.id}${action === 'delete' ? '' : `/${action}`}`, {
        method: action === 'delete' ? 'DELETE' : 'POST',
        csrf: session.csrf,
        body: action === 'delete' ? undefined : '{}'
      });
      await load();
    } catch (nextError) {
      setError(nextError.message);
    } finally {
      setBusy('');
    }
  };
  const describeBackupSchedule = item => {
    const time = `${String(item.hour).padStart(2, '0')}:${String(item.minute).padStart(2, '0')}`;
    if (item.frequency === 'weekly') return `${WEEKDAYS[item.weekday]} at ${time}`;
    if (item.frequency === 'monthly') return `Day ${item.monthday} at ${time}`;
    return `Every day at ${time}`;
  };
  return <>
    <header className="page-header"><div><h1>Server tools</h1><p>Scheduled tasks, PHP controls, website logs and server health.</p></div><button className="secondary" onClick={load}>Refresh status</button></header>
    <div className="tools-canvas"><ContextTabs label="Hosting tools" value={activeTool} onChange={setActiveTool} items={[{id:'services',label:'Services'},...(session.role==='admin'||session.features?.cron!==false?[{id:'cron',label:'Scheduled tasks'}]:[]),...(session.role==='admin'||session.features?.php!==false?[{id:'php',label:'PHP & logs'}]:[]),...(session.role==='admin'||session.features?.backups!==false?[{id:'backups',label:'Backup schedules'}]:[]),...(session.role==='admin'?[{id:'packages',label:'Hosting packages'}]:[])]}/>
      {error && <div className="form-error">{error}</div>}
      <section className="tools-resource-grid"><ResourceCard label="CPU" value={overview.resources?.cpu_percent} /><ResourceCard label="Memory" value={overview.resources?.memory_percent} /><ResourceCard label="System disk" value={overview.resources?.disk_percent} /></section>
      {session.role === 'admin' ? activeTool === "services" ? <ServerServices services={services} busy={busy} serviceAction={serviceAction} /> : null : activeTool === "services" ? <ServiceHealth overview={overview} /> : null}
      {(session.role === 'admin' || session.features?.backups !== false) && (activeTool === "backups" ? <BackupSchedules createBackupSchedule={createBackupSchedule} backupForm={backupForm} setBackupForm={setBackupForm} overview={overview} WEEKDAYS={WEEKDAYS} BackupDestinationFields={BackupDestinationFields} busy={busy} backupSchedules={backupSchedules} describeBackupSchedule={describeBackupSchedule} backupScheduleAction={backupScheduleAction} /> : null)}
      {session.role === 'admin' && (activeTool === "packages" ? <HostingPackages createPackage={createPackage} packageForm={packageForm} setPackageForm={setPackageForm} busy={busy} packages={packages} catalog={catalog} togglePackageFeature={togglePackageFeature} savePackageFeatures={savePackageFeatures} deletePackage={deletePackage} /> : null)}
      {(session.role === 'admin' || session.features?.cron !== false) && (activeTool === "cron" ? <CronJobs createTask={createTask} form={form} setForm={setForm} overview={overview} busy={busy} tasks={tasks} taskAction={taskAction} runOutput={runOutput} /> : null)}
      {(session.role === 'admin' || session.features?.php !== false || session.features?.websites !== false) && (activeTool === "php" ? <PhpAndLogs overview={overview} session={session} PhpDomainCard={PhpDomainCard} load={load} openLogs={openLogs} /> : null)}
      {logs && <section className="tools-panel log-viewer"><header><div><h2>{logs.domain} logs</h2><p>{logs.metrics?.requests || 0} recent requests · {logs.metrics?.bytes || 0} bytes transferred</p></div><button className="secondary" onClick={() => setLogs(null)}>Close</button></header><h3>Error log</h3><pre>{logs.errors?.join('\n') || 'No recent errors.'}</pre><h3>Access log</h3><pre>{logs.access?.join('\n') || 'No recent requests.'}</pre></section>}
    </div>
  </>;
}
