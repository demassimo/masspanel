let listener = null;
const queue = [];
function show(kind, message, defaultValue = '') {
  return new Promise(resolve => {
    queue.push({
      kind,
      message,
      defaultValue,
      resolve
    });
    listener?.(queue[0]);
  });
}
export const dialogs = {
  confirm: message => show('confirm', message),
  prompt: (message, value) => show('prompt', message, value),
  alert: message => show('alert', message)
};
export function subscribeDialogs(callback) {
  listener = callback;
  callback(queue[0] || null);
  return () => {
    listener = null;
    while (queue.length) queue.shift().resolve(null);
  };
}
export function settleDialog(value) {
  queue.shift()?.resolve(value);
  listener?.(queue[0] || null);
}
