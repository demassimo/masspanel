import test from 'node:test';
import assert from 'node:assert/strict';
import { dialogs, subscribeDialogs, settleDialog } from './dialogs.js';
test('dialogs are serialized and cancelling cannot approve a queued action', async () => {
  let shown;
  const unsubscribe = subscribeDialogs(value => shown = value);
  const confirm = dialogs.confirm('Delete site?'),
    prompt = dialogs.prompt('New name', 'old');
  assert.equal(shown.message, 'Delete site?');
  settleDialog(null);
  assert.equal(await confirm, null);
  assert.equal(shown.defaultValue, 'old');
  settleDialog('new');
  assert.equal(await prompt, 'new');
  assert.equal(shown, null);
  unsubscribe();
});
test('unmount cancels unresolved confirmations', async () => {
  const unsubscribe = subscribeDialogs(() => {});
  const pending = dialogs.confirm('Restore?');
  unsubscribe();
  assert.equal(await pending, null);
});
