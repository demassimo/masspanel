import test from 'node:test';
import assert from 'node:assert/strict';
import { filterEvents, grouped, sum, countryName, eventsCsv } from './model.js';
const events = [
  { slot: 0, country: 'ZA', source: 'panel', action: 'login', outcome: 'failed', attention: true, count: 3 },
  { slot: 20, country: 'US', source: 'mail', action: 'reject', outcome: 'rejected', attention: true, count: 5 },
  { slot: 47, country: 'ZA', source: 'panel', action: 'login', outcome: 'success', attention: false, count: 1 },
];
const filters = { country: 'all', source: 'all', outcome: 'all', cursor: 47, attention: false, query: '' };
test('linked filters, replay and totals use counts not aggregate rows', () => {
  assert.equal(sum(filterEvents(events,filters)),9);
  assert.equal(sum(filterEvents(events,{...filters, country:'ZA'})),4);
  assert.equal(sum(filterEvents(events,{...filters, country:'ZA',attention:true})),3);
  assert.equal(sum(filterEvents(events,{...filters, cursor:10})),3);
  assert.equal(sum(filterEvents(events,{...filters,source:'mail',query:'REJECT'})),5);
  assert.equal(sum(filterEvents(events,{...filters,outcome:'success'})),1);
  assert.equal(sum(filterEvents(events,{...filters,country:'ZA'},true)),9);
  assert.deepEqual(grouped(events,'source'),[['mail',5],['panel',4]]);
});
test('unknown and private addresses are not fictional countries', () => {
  assert.equal(countryName('ZZ'),'Unknown location');
  assert.equal(countryName('LOCAL'),'Private / local');
  assert.equal(countryName('ZA'),'South Africa');
});
test('CSV preserves filtered aggregates and neutralizes spreadsheet formulas', () => {
  const csv = eventsCsv([{...events[0], action:'=unsafe,"cell"'}],{start:0,bucket_seconds:60});
  assert.ok(csv.includes('"\'=unsafe,""cell"""'));
  assert.ok(csv.includes('1970-01-01T00:00:00.000Z'));
  assert.ok(!csv.includes('8.8.8.8'));
});
