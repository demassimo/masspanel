export function InstalledApplications({ apps, session, busy, act, openAsAdministrator }) {
  return <section className="table-area installed-apps"><div className="section-heading"><div><h2>Installed applications</h2><p>{apps.length} managed installation{apps.length === 1 ? '' : 's'}</p></div></div>
    <div className="table-wrap"><table><thead><tr><th>Application</th><th>Website</th>{session.role === 'admin' && <th>Owner</th>}<th>Version</th><th>State</th><th>Added</th><th>Tools</th></tr></thead><tbody>{apps.map(item => {
      const ready = item.status === 'active' && !item.suspended;
      const needsHttps = item.catalog?.engine === 'wordpress' && item.ssl_mode === 'disabled';
      const disabled = !ready || Boolean(busy?.startsWith(`${item.id}-`));
      return <tr key={item.id}><td><span className="app-table-name"><i className={`app-logo ${item.application_slug || 'wordpress'} small`}>{item.catalog?.icon || 'W'}</i><b>{item.catalog?.name || 'Application'}</b></span>{item.source === 'detected' && <small>Detected automatically</small>}</td>
        <td><a href={`https://${item.domain}`} target="_blank" rel="noreferrer">{item.domain}</a>{needsHttps && <p>Enable HTTPS to open admin securely.</p>}{item.management_error && <p className="form-error">{item.management_error}</p>}</td>
        {session.role === 'admin' && <td>{item.owner}</td>}<td>{item.version}</td><td><span className="status">{item.suspended ? 'Suspended' : !ready ? 'Needs attention' : item.maintenance ? 'Maintenance' : 'Active'}</span></td><td>{item.installed_at}</td>
        <td className="app-actions">{item.catalog?.engine === 'wordpress' ? <button className="secondary" disabled={disabled || needsHttps} onClick={() => openAsAdministrator(item)}>{busy === `${item.id}-impersonate` ? 'Opening…' : 'Open admin'}</button> : ready && <a className="secondary" href={`https://${item.domain}${item.catalog?.admin_path || '/'}`} target="_blank" rel="noreferrer">Open admin</a>}
          {item.catalog?.engine !== 'joomla' && <><button className="secondary" disabled={disabled} onClick={() => act(item, 'update')}>{busy === `${item.id}-update` ? 'Updating…' : 'Update'}</button><button className="secondary" disabled={disabled} onClick={() => act(item, item.maintenance ? 'maintenance_off' : 'maintenance_on')}>{item.maintenance ? 'Go live' : 'Maintenance'}</button></>}</td></tr>;
    })}</tbody></table>{!apps.length && <div className="empty">No managed applications yet. Existing WordPress sites are discovered automatically. Use Scan websites to check now, or Install new for a fresh website.</div>}</div>
  </section>;
}
