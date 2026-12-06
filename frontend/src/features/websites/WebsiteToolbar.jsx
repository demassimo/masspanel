export default function WebsiteToolbar({
  query,
  setQuery,
  owner,
  setOwner,
  status,
  setStatus,
  owners,
  admin
}) {
  return <div className="list-toolbar"><label><span className="sr-only">Search websites</span><input type="search" aria-label="Search websites" placeholder="Search websites" value={query} onChange={e => setQuery(e.target.value)} /></label>
 {admin ? <label><span className="sr-only">Filter by client</span><select aria-label="Filter by client" value={owner} onChange={e => setOwner(e.target.value)}><option value="">All clients</option>{owners.map(name => <option key={name}>{name}</option>)}</select></label> : null}
 <label><span className="sr-only">Filter by status</span><select aria-label="Filter by status" value={status} onChange={e => setStatus(e.target.value)}><option value="">All statuses</option><option value="active">Active</option><option value="suspended">Suspended</option></select></label></div>;
}
