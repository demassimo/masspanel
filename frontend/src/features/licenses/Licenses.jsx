import { THIRD_PARTY_COMPONENTS } from './THIRD_PARTY_COMPONENTS.js';
export function Licenses() {
  return <>
      <header className="page-header"><div><h1>Source and licences</h1><p>Source, version, licence and deployment status for code used or prepared by MassPanel.</p></div></header>
      <section className="table-area">
        <div className="hosting-plan-banner"><span><b>Source transparency</b> · Paid hosting and accounts are permitted. Selling MassPanel software requires written authorization under the MassPanel Hosting License 1.0. Upstream components retain their own licences. The complete deployed source and notices are available without charge.</span><span><a className="secondary" href="https://github.com/demassimo/masspanel" target="_blank" rel="noreferrer">GitHub</a> <a className="secondary" href="/masspanel-corresponding-source.tar.gz">Exact source</a></span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Component</th><th>Purpose</th><th>Licence</th><th>Status</th><th>Source</th></tr></thead>
            <tbody>{THIRD_PARTY_COMPONENTS.map(item => <tr key={item.name}><td><b>{item.name}</b><br /><small>{item.version}</small></td><td>{item.purpose}</td><td>{item.license}</td><td>{item.status}</td><td><a href={item.source} target="_blank" rel="noreferrer">{item.source.startsWith('/') ? 'Download source' : 'Upstream repository'}</a></td></tr>)}</tbody>
          </table>
        </div>
        <p className="field-help">The distribution also includes THIRD_PARTY.md, exact source archives, SHA-256 checksums and upstream licence files.</p>
      </section>
    </>;
}
