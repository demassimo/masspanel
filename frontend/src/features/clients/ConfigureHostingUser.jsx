import { useState } from 'react';
import { useEffect } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
import { Drawer } from '../../components/ui/Drawer.jsx';
export function ConfigureHostingUser({
  session,
  username,
  onClose,
  onDone
}) {
  const [data, setData] = useState({
    account: {},
    domains: []
  });
  const [packages, setPackages] = useState([]);
  const [packageId, setPackageId] = useState('');
  const [domainLimit, setDomainLimit] = useState(10);
  const [diskLimitMb, setDiskLimitMb] = useState(10240);
  const [allowCreation, setAllowCreation] = useState(true);
  const [featureCatalog, setFeatureCatalog] = useState({});
  const [featureOverrides, setFeatureOverrides] = useState({});
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    Promise.all([api(`/users/${username}/hosting`), api('/packages')]).then(([value, packageData]) => {
      setData(value);
      setPackages(asArray(packageData?.packages));
      setPackageId(value?.account?.package_id || '');
      setDomainLimit(value?.account?.domain_limit ?? 10);
      setDiskLimitMb(value?.account?.disk_limit_mb ?? 10240);
      setAllowCreation(Boolean(value?.account?.allow_domain_creation));
      setFeatureCatalog(value?.feature_catalog || {});
      setFeatureOverrides(value?.feature_overrides || {});
    }).catch(x => setError(x.message)).finally(() => setBusy(false));
  }, [username]);
  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api(`/users/${username}/hosting`, {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify({
          domain_limit: Number(domainLimit),
          disk_limit_mb: Number(diskLimitMb),
          allow_domain_creation: allowCreation
        })
      });
      await api(`/users/${username}/package`, {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify({
          package_id: packageId ? Number(packageId) : null
        })
      });
      await api(`/users/${username}/features`, {
        method: 'PUT',
        csrf: session.csrf,
        body: JSON.stringify({
          overrides: Object.fromEntries(Object.keys(featureCatalog).map(key => [key, Object.prototype.hasOwnProperty.call(featureOverrides, key) ? featureOverrides[key] : null]))
        })
      });
      onDone();
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }
  return <Drawer title={`Hosting access · ${username}`} onClose={onClose}>
      <form onSubmit={save}>
        <p className="drawer-note">Domains linked here become available throughout this client's Websites, DNS, Files, Databases, Email, Backups, and SSL tools.</p>
        <label>Hosting package<select value={packageId} onChange={event => setPackageId(event.target.value)}><option value="">Custom limits</option>{packages.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Maximum domains<input type="number" min="0" max="1000" value={domainLimit} onChange={event => setDomainLimit(event.target.value)} required /></label>
        <label>Storage allocation MB<input type="number" min="128" max="10485760" value={diskLimitMb} onChange={event => setDiskLimitMb(event.target.value)} required /><small>Used by the customer storage indicator when Custom limits is selected.</small></label>
        <label className="switch-row drawer-switch"><span><b>Client can add websites</b><small>New domains are automatically owned by this client.</small></span><input type="checkbox" checked={allowCreation} onChange={event => setAllowCreation(event.target.checked)} /></label>
        <fieldset className="domain-assignment"><legend>Feature overrides</legend><p className="drawer-note">Inherit the package setting, or make an exception for this customer.</p>{Object.entries(featureCatalog).map(([key, label]) => <label key={key}>{label}<select value={Object.prototype.hasOwnProperty.call(featureOverrides, key) ? String(featureOverrides[key]) : 'inherit'} onChange={event => setFeatureOverrides(current => {
            const next = {
              ...current
            };
            if (event.target.value === 'inherit') delete next[key];else next[key] = event.target.value === 'true';
            return next;
          })}><option value="inherit">Inherit package</option><option value="true">Enabled</option><option value="false">Disabled</option></select></label>)}</fieldset>
        <fieldset className="domain-assignment">
          <legend>Linked domains ({data.domains.length}/{domainLimit || 0})</legend>
          {asArray(data.domains).map(domain => <div className="linked-domain" key={domain.domain}><span><b>{domain.domain}</b><small>Available across every client hosting tool</small></span><strong>{domain.suspended ? 'Suspended' : 'Active'}</strong></div>)}
          {!data.domains.length && <div className="empty">No domains yet. Add one through the client portal or the Websites page.</div>}
        </fieldset>
        {error && <div className="form-error">{error}</div>}
        <footer><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save hosting access'}</button></footer>
      </form>
    </Drawer>;
}
