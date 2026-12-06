import { useState } from 'react';
import { useEffect } from 'react';
import { api } from '../../lib/api.js';
import { asArray } from '../../lib/asArray.js';
export function Audit() {
  const [x, setX] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    api('/audit').then(d => setX(asArray(d?.items))).catch(x => setError(x.message));
  }, []);
  return <>
      <header className="page-header">
        <div>
          <h1>Audit log</h1>
          <p>Recent administrative activity.</p>
        </div>
      </header>
      {error && <div className="form-error">{error}</div>}
      <section className="audit-list">
        {x.map(i => <div key={i.id}>
            <time>{i.created_at}</time>
            <b>{i.action}</b>
            <span>{i.target || '—'}</span>
            <small>{i.outcome}</small>
          </div>)}
      </section>
    </>;
}
