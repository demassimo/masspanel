export function strongMailboxPassword(length = 24) {
  const groups = ['ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789', '!@#$%*-_=+'];
  const all = groups.join('');
  const pick = chars => chars[crypto.getRandomValues(new Uint32Array(1))[0] % chars.length];
  const result = groups.map(pick);
  while (result.length < length) result.push(pick(all));
  for (let i = result.length - 1; i > 0; i -= 1) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result.join('');
}
