import test from 'node:test';
import assert from 'node:assert/strict';
import { navigationFor } from './navigation.js';
import { ADMIN_PAGES } from './ADMIN_PAGES.js';
import { pagesForSession } from './pagesForSession.js';
import { ROUTES, pageFromPath } from './routes.js';
test('every administrator tool is reachable exactly once in grouped navigation', () => {
  const actual = navigationFor({
    role: 'admin'
  }).flatMap(g => g.pages);
  assert.equal(actual.length, new Set(actual).size);
  assert.deepEqual([...actual].sort(), [...ADMIN_PAGES].sort());
  for (const id of actual) assert.equal(pageFromPath(ROUTES[id]), id);
});
test('client navigation contains no admin tools or disabled hosting features', () => {
  const session = {
    role: 'client',
    features: {
      websites: false,
      mail: false,
      ssl: false,
      files: false,
      databases: false,
      backups: false,
      dns: false,
      wordpress: false,
      cron: false,
      php: false,
      support: false
    }
  };
  const actual = navigationFor(session).flatMap(g => g.pages);
  assert.deepEqual(actual.sort(), pagesForSession(session).sort());
  for (const page of ['users', 'analytics', 'firewall', 'updates', 'automation', 'email', 'security', 'files', 'websites', 'tools']) assert.equal(actual.includes(page), false, page);
});
test('old aliases remain valid', () => {
  assert.equal(pageFromPath('/wordpress'), 'apps');
  assert.equal(pageFromPath('/open-source'), 'licenses');
});
