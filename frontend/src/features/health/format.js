export const date = value => value ? new Date(value * 1000).toLocaleString() : 'Not checked yet';
export const label = site => site.suspended ? 'Suspended' : !site.enabled ? 'Paused' : !site.last ? 'Waiting' : Date.now() / 1000 - site.last.stamp > 1800 ? 'Overdue' : site.last.state === 'up' ? 'Reachable' : 'Needs attention';
