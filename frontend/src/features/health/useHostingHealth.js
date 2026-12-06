import { useState, useEffect } from 'react';
import { api } from '../../lib/api.js';
export function useHostingHealth(session) {
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState('');
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const refresh = () => api('/hosting-health', {
      signal: controller.signal
    }).then(r => {
      if (active) {
        setData(r);
        setError('');
      }
    }).catch(e => {
      if (active) setError(e.message);
    });
    refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') refresh();
    }, 15000);
    return () => {
      active = false;
      controller.abort();
      clearInterval(timer);
    };
  }, []);
  async function act(action, domain) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      setData(await api('/hosting-health/control', {
        method: 'POST',
        csrf: session.csrf,
        body: JSON.stringify({
          action,
          domain
        })
      }));
      setNotice(action === 'check' ? 'Check queued for the next worker run.' : 'Health preferences updated.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function verify(id) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api(`/backups/${id}/verify`, {
        method: 'POST',
        csrf: session.csrf,
        body: '{}'
      });
      setData(await api('/hosting-health'));
      setNotice('Restore test queued. Live website files will stay in place.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return {
    data,
    error,
    busy,
    notice,
    act,
    verify
  };
}
