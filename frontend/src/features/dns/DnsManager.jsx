import { preferredDomain } from '../../lib/domainContext.js';
import { useState } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { useEffect } from 'react';
import PanelIcon from '../../components/PanelIcon.jsx';
import { CreateDnsRecord } from './CreateDnsRecord.jsx';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function DnsManager({
  session
}) {
  const [records, setRecords] = useState([]);
  const [domains, setDomains] = useState([]);
  const [dnsZones, setDnsZones] = useState([]);
  const [open, setOpen] = useState(false);
  const [cloudflareOpen, setCloudflareOpen] = useState(false);
  const [cloudflareToken, setCloudflareToken] = useState('');
  const [cloudflareAccountId, setCloudflareAccountId] = useState('');
  const [cloudflareLabel, setCloudflareLabel] = useState('');
  const [cloudflareConnections, setCloudflareConnections] = useState([]);
  const [cloudflareConnected, setCloudflareConnected] = useState(false);
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [serviceDomains, setServiceDomains] = useState(null);
  const [dnsServer, setDnsServer] = useState(null);
  const load = () => Promise.all([api('/dns'), api('/domains'), api('/mail/domains'), api('/service-domains/status'), api('/dns/server')]).then(([d, z, m, s, authoritative]) => {
    const next = asArray(m?.domains);
    setRecords(asArray(d?.records));
    setDnsZones(asArray(z?.domains));
    setDomains(next);
    setServiceDomains(s);
    setDnsServer(authoritative);
    setSelected(current => preferredDomain(next, current));
  }).catch(x => setError(x.message));
  useEffect(() => {
    load();
    if (session.role === 'admin') api('/integrations/cloudflare').then(r => {
      setCloudflareConnected(!!r.connected);
      setCloudflareConnections(asArray(r.connections));
    }).catch(() => {});
  }, []);
  function cloudflareResult(result, localMessage) {
    const sync = result?.cloudflare;
    if (!sync || sync.status === 'not_connected' || sync.status === 'skipped') {
      setNotice(`${localMessage} Connect Cloudflare to enable automatic public DNS updates.`);
    } else if (sync.status === 'failed') {
      setError(`${localMessage} Cloudflare auto-sync failed: ${sync.error}. Use Sync now to retry.`);
    } else {
      setNotice(`${localMessage} Cloudflare updated automatically (${sync.records_synced || 0} applied, ${sync.records_deleted || 0} removed).`);
    }
  }
  async function remove(id) {
    setError('');
    setNotice('');
    try {
      const result = await api(`/dns/${id}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      cloudflareResult(result, 'DNS record deleted locally.');
      await load();
    } catch (x) {
      setError(x.message);
    }
  }
  async function generateMailDns() {
    if (!selected) return;
    setBusy('generate');
    setError('');
    setNotice('');
    try {
      const result = await api('/dns/mail-plan', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          domain: selected
        })
      });
      const targetZone = domains.find(item => item.domain === selected)?.dns_parent || selected;
      cloudflareResult(result, `${result.records.length} required mail and groupware records generated in DNS zone ${targetZone}. DKIM signing is active with selector ${result.selector}.`);
      await load();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  }
  async function connectCloudflare(e) {
    e.preventDefault();
    setBusy('connect');
    setError('');
    try {
      const result = await api('/integrations/cloudflare', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          token: cloudflareToken,
          account_id: cloudflareAccountId,
          label: cloudflareLabel
        })
      });
      const failures = asArray(result.reconciled).filter(item => item.status === 'failed');
      setCloudflareConnected(true);
      setCloudflareConnections(asArray(result.connections));
      setCloudflareToken('');
      setCloudflareAccountId('');
      setCloudflareLabel('');
      setNotice(failures.length ? `Cloudflare account added, but ${failures.length} zone${failures.length === 1 ? '' : 's'} need a retry.` : 'Cloudflare account added. Matching zones now synchronize automatically.');
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  }
  async function disconnectCloudflare(connectionId) {
    setBusy(`remove-${connectionId}`);
    setError('');
    try {
      const result = await api(`/integrations/cloudflare/${connectionId}`, {
        method: 'DELETE',
        csrf: session.csrf
      });
      setCloudflareConnections(asArray(result.connections));
      setCloudflareConnected(!!result.connected);
      setNotice('Cloudflare connection removed. Other connected accounts remain active.');
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  }
  async function syncCloudflare() {
    if (!selected) return;
    setBusy('sync');
    setError('');
    setNotice('');
    try {
      const result = await api('/dns/cloudflare-sync', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          domain: selected
        })
      });
      setNotice(`${result.records_synced} records synchronized with Cloudflare zone ${result.zone}; ${result.records_deleted || 0} stale managed records removed.`);
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy('');
    }
  }
  const emailDomains = domains;
  const selectedEmailDomain = emailDomains.find(domain => domain.domain === selected);
  const selectedDnsZone = selectedEmailDomain?.dns_parent || selected;
  const visibleRecords = selected ? records.filter(record => record.mail_domain === selected || !record.mail_domain && record.domain === selected) : [];
  const purposes = {
    '@|MX': 'Incoming mail',
    '@|TXT': 'SPF sender policy',
    'mail._domainkey|TXT': 'DKIM signature',
    '_dmarc|TXT': 'DMARC policy',
    'autodiscover|CNAME': 'Outlook autodiscover',
    'autoconfig|CNAME': 'Automatic client setup',
    '_autodiscover._tcp|SRV': 'Groupware discovery'
  };
  const recordPurpose = record => {
    if (record.type === 'MX') return 'Incoming mail';
    if (record.type === 'TXT' && record.value.startsWith('v=spf1')) return 'SPF sender policy';
    if (record.name.includes('_domainkey')) return 'DKIM signature';
    if (record.name.includes('_dmarc')) return 'DMARC policy';
    if (record.name.includes('autodiscover')) return 'Outlook and groupware discovery';
    if (record.name.includes('autoconfig')) return 'Automatic client setup';
    return purposes[`${record.name}|${record.type}`] || 'Custom record';
  };
  const requirements = [['MX', visibleRecords.some(r => r.type === 'MX')], ['SPF', visibleRecords.some(r => r.type === 'TXT' && r.value.startsWith('v=spf1'))], ['DKIM', visibleRecords.some(r => r.type === 'TXT' && r.name.includes('mail._domainkey'))], ['DMARC', visibleRecords.some(r => r.type === 'TXT' && r.name.includes('_dmarc'))], ['Autodiscover', visibleRecords.some(r => r.name.includes('autodiscover') || r.name.includes('autoconfig'))]];
  return <>
      <header className="page-header">
        <div>
          <h1>Domains &amp; DNS</h1>
          <p>Manage website and mail records. Connected Cloudflare zones update automatically after every DNS change.</p>
        </div>
        <button className="primary" onClick={() => setOpen(true)} disabled={!dnsZones.length}>Add record</button>
      </header>
      <section className="table-area">
        {error && <div className="form-error">{error}</div>}
        {notice && <div className="notice">{notice}</div>}
        {dnsServer && <div className="dns-authoritative-card"><div><i><PanelIcon name="dns" size={26} /></i><span><small>Authoritative DNS</small><b>{dnsServer.engine}</b></span></div><div><small>Service</small><b className={dnsServer.active && dnsServer.listening ? 'status-pass' : 'status-warn'}>{dnsServer.active && dnsServer.listening ? 'Online · TCP/UDP 53' : 'Needs attention'}</b></div><div><small>Hosted zones</small><b>{dnsServer.zone_count}</b></div><div><small>Primary nameserver</small><b className={dnsServer.primary_ready ? 'status-pass' : 'status-warn'}>{dnsServer.primary_ns || 'Configure the panel URL'}</b></div><div><small>Secondary nameserver</small><b className={dnsServer.secondary_ready ? 'status-pass' : 'status-warn'}>{dnsServer.secondary_ns || 'Configure the panel URL'}</b></div></div>}
        {serviceDomains && <div className="service-domain-strip">
          <div><i><PanelIcon name="dns" size={24} /></i><section><small>Panel domain</small><b>{serviceDomains.panel_hostname || 'Not configured'}</b><span className={serviceDomains.checks?.panel_a ? 'status-pass' : 'status-warn'}>{serviceDomains.checks?.panel_a ? 'Points to this server' : 'Choose a domain in Settings'}</span></section></div>
          <div><i><PanelIcon name="email" size={24} /></i><section><small>Mail server</small><b>{serviceDomains.mail_hostname || 'Not configured'}</b><span className={serviceDomains.checks?.mail_a ? 'status-pass' : 'status-warn'}>{serviceDomains.checks?.mail_a ? 'Ready for customer mail' : `Must point to ${serviceDomains.server_ip}`}</span></section></div>
          <div><i><PanelIcon name="ssl" size={24} /></i><section><small>Reverse DNS</small><b>{serviceDomains.ptr?.[0] || 'Missing'}</b><span className={serviceDomains.checks?.mail_ptr ? 'status-pass' : 'status-warn'}>{serviceDomains.checks?.mail_ptr ? 'Matches mail server' : 'Ask the IP provider to correct it'}</span></section></div>
        </div>}
        {serviceDomains?.warnings?.map(warning => <div className="form-error" key={warning}>{warning}</div>)}
        <div className="dns-workspace-heading"><div><h2>Email domain DNS</h2><p>Hosted domains and mail-only subdomains can both receive email. A subdomain's records are stored in its parent hosted DNS zone.</p></div><div className="dns-connection-note">Selected email domain: <b>{selected || 'None'}</b><br />DNS zone: <b>{selectedDnsZone || 'None'}</b><br />Mail server: <b>{serviceDomains?.mail_hostname || 'Not configured'}</b></div></div>
        {selectedDnsZone && dnsServer && <div className="notice">At the registrar, delegate <b>{selectedDnsZone}</b> to <b>{dnsServer.primary_ns}</b> and <b>{dnsServer.secondary_ns}</b>. The nameserver A records at the panel's base domain must be DNS-only and point to <b>{dnsServer.server_ip}</b>. The second nameserver currently shares this server; use another server and IP later for production redundancy.</div>}
        <div className="dns-toolbar">
          <label><span>Email domain</span><select value={selected} onChange={e => setSelected(e.target.value)} disabled={!emailDomains.length}>{emailDomains.length ? emailDomains.map(domain => <option key={domain.domain} value={domain.domain}>{domain.domain}{domain.mail_only ? ` · mail-only · DNS ${domain.dns_parent}` : ' · hosted domain'}{session.role === 'admin' ? ` · ${domain.owner}` : ''}</option>) : <option>No email domains configured</option>}</select></label>
          <button className="primary" onClick={generateMailDns} disabled={!selected || !!busy}>{busy === 'generate' ? 'Generating…' : 'Generate required records'}</button>
          {session.role === 'admin' && <button className="secondary cloudflare-button" onClick={() => setCloudflareOpen(true)}>{cloudflareConnected ? `${cloudflareConnections.length} Cloudflare connection${cloudflareConnections.length === 1 ? '' : 's'}` : 'Connect Cloudflare'}</button>}
          {session.role === 'admin' && cloudflareConnected && <button className="primary" onClick={syncCloudflare} disabled={!selected || !!busy}>{busy === 'sync' ? 'Syncing…' : 'Sync now'}</button>}
        </div>
        {!emailDomains.length && <div className="form-error">Add a website first. Its domain becomes available for email automatically, and you can add mail-only subdomains from the Email page.</div>}
        <div className="mail-dns-guide">{requirements.map(([label, ready]) => <span key={label} className={ready ? 'requirement-ready' : ''}><b>{ready ? '✓' : '○'}</b>{label}<small>{ready ? 'OK' : 'Needed'}</small></span>)}</div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Type</th><th>Host in zone</th><th>Value</th><th>Purpose</th><th>DNS zone</th><th>TTL</th><th></th></tr>
            </thead>
            <tbody>
              {visibleRecords.map(r => <tr key={r.id}>
                  <td><b>{r.type}</b></td>
                  <td>{r.name}</td>
                  <td className="dns-value">{r.value}</td>
                  <td>{recordPurpose(r)}</td>
                  <td>{r.domain}</td>
                  <td>{r.ttl}</td>
                  <td><button className="secondary" onClick={() => remove(r.id)}>Delete</button></td>
                </tr>)}
            </tbody>
          </table>
          {!visibleRecords.length && <div className="empty">No records yet. Generate the required mail records or add one manually.</div>}
        </div>
      </section>
      {open && <CreateDnsRecord session={session} domains={dnsZones} onClose={() => setOpen(false)} onDone={result => {
      setOpen(false);
      cloudflareResult(result, 'DNS record saved locally.');
      load();
    }} />}
      {cloudflareOpen && <Drawer title="Cloudflare connections" onClose={() => setCloudflareOpen(false)}><form onSubmit={connectCloudflare} className="cloudflare-connection-form"><p className="field-help">Add one connection for each Cloudflare account. Use a token with Zone Read and DNS Write. For account-owned tokens, the Account ID is required; standard user API tokens can leave it blank.</p>{cloudflareConnections.length > 0 && <section className="cloudflare-connections"><h3>Connected accounts</h3>{cloudflareConnections.map(connection => <article key={connection.id}><span><b>{connection.label}</b><small>{connection.account_name || (connection.token_type === 'account' ? `Account …${connection.account_id.slice(-6)}` : 'User API token')} · {asArray(connection.zones).length} visible zone{asArray(connection.zones).length === 1 ? '' : 's'}</small></span><button type="button" className="secondary" disabled={busy === `remove-${connection.id}`} onClick={() => disconnectCloudflare(connection.id)}>{busy === `remove-${connection.id}` ? 'Removing…' : 'Remove'}</button></article>)}</section>}<h3>Add another account</h3><label>Connection name<input autoComplete="off" value={cloudflareLabel} onChange={e => setCloudflareLabel(e.target.value)} placeholder="Main Cloudflare account" maxLength="80" /></label><label>Account ID <small>Required for account-owned tokens beginning with cfat_</small><input autoComplete="off" value={cloudflareAccountId} onChange={e => setCloudflareAccountId(e.target.value.trim())} placeholder="32-character Account ID" minLength="32" maxLength="32" /></label><label>API token<input type="password" autoComplete="new-password" value={cloudflareToken} onChange={e => setCloudflareToken(e.target.value)} required minLength="20" /></label><footer><button type="button" className="secondary" onClick={() => setCloudflareOpen(false)}>Close</button><button className="primary" disabled={busy === 'connect'}>{busy === 'connect' ? 'Verifying…' : 'Add connection'}</button></footer></form></Drawer>}
    </>;
}
