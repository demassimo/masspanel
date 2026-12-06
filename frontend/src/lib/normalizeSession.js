export function normalizeSession(value) {
  if (!value || typeof value !== 'object') return null;
  return {
    username: value.username || '',
    role: value.role === 'admin' ? 'admin' : 'client',
    system_username: value.system_username || null,
    csrf: value.csrf || '',
    impersonating_as: value.impersonating_as || null,
    impersonator: value.impersonator || null,
    features: value.features && typeof value.features === 'object' ? value.features : {}
  };
}
