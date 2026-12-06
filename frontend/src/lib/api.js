export async function api(path, options = {}) {
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const r = await fetch(`/api${path}`, {
    ...options,
    credentials: 'same-origin',
    headers: {
      ...(isForm ? {} : {
        'Content-Type': 'application/json'
      }),
      ...(options.csrf ? {
        'X-CSRF-Token': options.csrf
      } : {}),
      ...(options.headers || {})
    }
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    const error = new Error(d.error || 'Request failed');
    error.data = d;
    throw error;
  }
  return d;
}
