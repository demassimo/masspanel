export default function HostingPackages({
  createPackage,
  packageForm,
  setPackageForm,
  busy,
  packages,
  catalog,
  togglePackageFeature,
  savePackageFeatures,
  deletePackage
}) {
  return <section className="tools-panel"><header><div><h2>Hosting packages</h2><p>Reusable limits applied to customer accounts. Package limits also govern tools such as cron and PHP.</p></div></header>
        <form className="package-form" onSubmit={createPackage}><label>Package name<input value={packageForm.name} maxLength="64" onChange={event => setPackageForm(current => ({
          ...current,
          name: event.target.value
        }))} required /></label>{[['domain_limit', 'Domains'], ['disk_mb', 'Disk MB'], ['bandwidth_mb', 'Bandwidth MB'], ['database_limit', 'Databases'], ['mailbox_limit', 'Mailboxes'], ['cron_limit', 'Cron jobs'], ['backup_limit', 'Backups']].map(([key, label]) => <label key={key}>{label}<input type="number" min="0" value={packageForm[key]} onChange={event => setPackageForm(current => ({
          ...current,
          [key]: event.target.value
        }))} required /></label>)}<label className="mini-switch"><input type="checkbox" checked={packageForm.allow_php} onChange={event => setPackageForm(current => ({
          ...current,
          allow_php: event.target.checked
        }))} /> PHP</label><label className="mini-switch"><input type="checkbox" checked={packageForm.allow_ssh} onChange={event => setPackageForm(current => ({
          ...current,
          allow_ssh: event.target.checked
        }))} /> SSH</label><button className="primary" disabled={busy === 'package'}>{busy === 'package' ? 'Creating…' : 'Create package'}</button></form>
        <div className="package-list">{packages.map(item => <article key={item.id}><span><b>{item.name}</b><small>{item.disk_mb} MB disk · {item.bandwidth_mb ? `${item.bandwidth_mb} MB bandwidth` : 'Unlimited bandwidth'}</small></span><dl><div><dt>Domains</dt><dd>{item.domain_limit}</dd></div><div><dt>Databases</dt><dd>{item.database_limit}</dd></div><div><dt>Mailboxes</dt><dd>{item.mailbox_limit}</dd></div><div><dt>Cron</dt><dd>{item.cron_limit}</dd></div></dl><div className="package-features">{Object.entries(catalog).map(([key, label]) => <label className="mini-switch" key={key}><input type="checkbox" checked={item.features?.[key] !== false} onChange={() => togglePackageFeature(item.id, key)} /> {label}</label>)}</div><div><button className="secondary" disabled={!!busy} onClick={() => savePackageFeatures(item)}>{busy === `features-${item.id}` ? 'Saving…' : 'Save access'}</button><button className="secondary danger" disabled={!!busy} onClick={() => deletePackage(item)}>Delete</button></div></article>)}{!packages.length && <div className="empty">No hosting packages yet.</div>}</div>
      </section>;
}
