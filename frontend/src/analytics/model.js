export const sum = events => events.reduce((n, event) => n + event.count, 0);
const names = new Intl.DisplayNames(['en'], { type: 'region' });
export function countryName(code) {
  if (code === 'CYN') return 'Northern Cyprus';
  if (code === 'SOL') return 'Somaliland';
  if (code === 'all') return 'All locations';
  if (code === 'ZZ') return 'Unknown location';
  if (code === 'LOCAL') return 'Private / local';
  try { return names.of(code) || code; } catch { return code; }
}
export const outcomeName = value => ({ success: 'Success', failed: 'Failed', rejected: 'Rejected', quarantined: 'Quarantined', flagged: 'Flagged', no_action: 'No filter action', other: 'Other' }[value] || value);
export function filterEvents(events, filters, ignoreCountry = false) {
  return events.filter(e => e.slot <= filters.cursor && (!filters.attention || e.attention)
    && (ignoreCountry || filters.country === 'all' || filters.country === e.country)
    && (filters.source === 'all' || filters.source === e.source)
    && (filters.outcome === 'all' || filters.outcome === e.outcome)
    && (!filters.query || `${e.action} ${outcomeName(e.outcome)} ${countryName(e.country)}`.toLowerCase().includes(filters.query.toLowerCase())));
}
export function grouped(events, field) {
  const result = new Map();
  for (const event of events) result.set(event[field], (result.get(event[field]) || 0) + event.count);
  return [...result].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}
// Spreadsheet-safe output, including future action names from imported logs.
export const csvCell = value => '"' + String(value).replace(/^[=+@\-\t\r]/, match => "'" + match).replaceAll('"', '""') + '"';
export function eventsCsv(events, atlas) {
  return '\uFEFF' + [['Bucket start (UTC)', 'Country', 'Source', 'Action', 'Result', 'Events'],
    ...events.map(e => [new Date((atlas.start + e.slot * atlas.bucket_seconds) * 1000).toISOString(), countryName(e.country), e.source, e.action, outcomeName(e.outcome), e.count])]
    .map(row => row.map(csvCell).join(',')).join('\r\n');
}
