import { useEffect, useState, useCallback } from 'react';
import { api } from '../../lib/api.js';
export function useWebsites(session) {
  const [domains, setDomains] = useState([]),
    [users, setUsers] = useState([]),
    [health, setHealth] = useState(null);
  const [plan, setPlan] = useState({
      allow_domain_creation: false,
      domain_limit: null
    }),
    [error, setError] = useState(''),
    [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setError('');
    try {
      const [d, u] = await Promise.all([api('/domains'), session.role === 'admin' ? api('/users') : Promise.resolve({
        users: []
      })]);
      setDomains(d.domains || []);
      setUsers(u.users || []);
      setPlan({
        allow_domain_creation: d.allow_domain_creation !== false,
        domain_limit: d.domain_limit ?? null
      });
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [session.role]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (session.role !== 'admin') return;
    const controller = new AbortController();
    api('/hosting-health', {
      signal: controller.signal
    }).then(setHealth).catch(() => {});
    return () => controller.abort();
  }, [session.role]);
  return {
    domains,
    users,
    health,
    plan,
    error,
    setError,
    loading,
    load
  };
}
