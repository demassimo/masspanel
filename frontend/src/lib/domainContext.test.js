import test from 'node:test';
import assert from 'node:assert/strict';
import { preferredDomain, domainHref } from './domainContext.js';
test('website context is chosen only from authorized resources', () => {
  globalThis.window = {
    location: {
      search: '?domain=other.example'
    }
  };
  const list = [{
    domain: 'first.example'
  }, {
    domain: 'second.example'
  }];
  assert.equal(preferredDomain(list), 'first.example');
  window.location.search = '?domain=second.example';
  assert.equal(preferredDomain(list), 'second.example');
  assert.equal(preferredDomain(list, 'first.example'), 'first.example');
  assert.equal(preferredDomain([]), '');
  delete globalThis.window;
});
test('resource links encode the selected domain', () => {
  assert.equal(domainHref('/files', 'example.com'), '/files?domain=example.com');
});
