import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { normalizeSession } from '../lib/normalizeSession.js';
import { DEFAULT_PRODUCT } from '../lib/DEFAULT_PRODUCT.js';
import { dialogs } from '../components/ui/dialogs.js';
import { navigate } from './routes.js';
export function usePanelSession() {
  const [session, setSession] = useState(null),
    [product, setProduct] = useState(DEFAULT_PRODUCT),
    [checking, setChecking] = useState(true);
  useEffect(() => {
    let active = true;
    Promise.allSettled([api('/session'), api('/product')]).then(([s, p]) => {
      if (!active) return;
      if (s.status === 'fulfilled') setSession(normalizeSession(s.value));
      if (p.status === 'fulfilled') setProduct(current => ({
        ...current,
        ...p.value
      }));
      setChecking(false);
    });
    return () => {
      active = false;
    };
  }, []);
  async function logout() {
    try {
      await api('/logout', {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      setSession(null);
      window.history.replaceState({}, '', '/');
    } catch (error) {
      await dialogs.alert('Could not sign out: '+error.message);
    }
  }
  async function impersonate(username) {
    try {
      setSession(normalizeSession(await api(`/users/${encodeURIComponent(username)}/impersonate`, {
        method: 'POST',
        csrf: session.csrf
      })));
      navigate('overview');
    } catch (e) {
      await dialogs.alert(e.message);
    }
  }
  async function stopImpersonation() {
    try {
      setSession(normalizeSession(await api('/impersonation/stop', {
        method: 'POST',
        csrf: session.csrf
      })));
      navigate('overview');
    } catch (e) {
      await dialogs.alert(e.message);
    }
  }
  function login(next) {
    setSession(normalizeSession(next));
    navigate('overview', true);
  }
  return {
    session,
    product,
    checking,
    logout,
    impersonate,
    stopImpersonation,
    login,
    updateProduct: next => setProduct(current => ({
      ...current,
      ...next
    }))
  };
}
