import { pagesForSession } from './pagesForSession.js';
export const GROUPS = [{
  id: 'overview',
  label: 'Overview',
  pages: ['overview']
}, {
  id: 'users',
  label: 'Clients',
  pages: ['users', 'store']
}, {
  id: 'websites',
  label: 'Websites',
  pages: ['websites', 'apps', 'files', 'databases']
}, {
  id: 'email',
  label: 'Email',
  pages: ['email']
}, {
  id: 'dns',
  label: 'Domains & DNS',
  pages: ['dns']
}, {
  id: 'analytics',
  label: 'Analytics & Health',
  pages: ['analytics']
}, {
  id: 'backups',
  label: 'Backups',
  pages: ['backups']
}, {
  id: 'security',
  label: 'Security',
  pages: ['firewall', 'ssl', 'security', 'audit']
}, {
  id: 'tools',
  label: 'Server',
  pages: ['tools', 'storage', 'updates', 'imports']
}, {
  id: 'automation',
  label: 'Automation',
  pages: ['automation']
}, {
  id: 'settings',
  label: 'Settings',
  pages: ['settings', 'account', 'licenses']
}, {
  id: 'tickets',
  label: 'Help',
  pages: ['tickets', 'operations']
}];
export const navigationFor = session => {
  const allowed = pagesForSession(session);
  return GROUPS.map(group => ({
    ...group,
    pages: group.pages.filter(page => allowed.includes(page))
  })).filter(group => group.pages.length);
};
export const groupFor = page => GROUPS.find(group => group.pages.includes(page));
