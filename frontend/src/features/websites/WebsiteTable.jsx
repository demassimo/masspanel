import Status from '../../components/ui/Status.jsx';
import { domainHref } from '../../lib/domainContext.js';
export default function WebsiteTable({
  domains,
  admin,
  health
}) {
  return <div className="table-wrap"><table><thead><tr><th>Website</th>{admin ? <th>Client</th> : null}<th>Status</th><th>HTTPS</th>{admin ? <th>Backup test</th> : null}<th>Actions</th></tr></thead><tbody>
 {domains.map(site => {
          const check = health?.sites.find(s => s.domain === site.domain),
            drill = health?.drills.find(d => d.domain === site.domain);
          const stale = check?.last && Date.now() / 1000 - check.last.stamp > 1800;
          const label = site.suspended ? 'Suspended' : !check ? 'Active' : !check.enabled ? 'Monitoring paused' : !check.last ? 'Waiting for check' : stale ? 'Check overdue' : check.last.state === 'up' ? 'Reachable' : 'Needs attention';
          return <tr key={site.domain}><td><a href={domainHref('/websites', site.domain)}><strong>{site.domain}</strong></a></td>{admin ? <td>{site.owner}</td> : null}<td><Status tone={label === 'Reachable' ? 'success' : ['Suspended', 'Needs attention', 'Check overdue'].includes(label) ? 'warning' : 'neutral'}>{label}</Status></td><td><Status tone={site.ssl_mode === 'disabled' ? 'warning' : 'neutral'}>{site.ssl_mode === 'letsencrypt' ? "Let's Encrypt" : site.ssl_mode === 'self' ? 'Self-signed' : 'Disabled'}</Status></td>{admin ? <td><Status tone={drill?.status === 'passed' ? 'success' : 'neutral'}>{drill?.status === 'passed' ? 'Files verified' : drill?.status || 'Not checked'}</Status></td> : null}<td><a className="secondary" href={domainHref('/websites', site.domain)}>Manage<span className="sr-only"> {site.domain}</span></a></td></tr>;
        })}
 </tbody></table>{!domains.length ? <div className="empty">No websites match these filters.</div> : null}</div>;
}
