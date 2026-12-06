import { useEffect, useRef, useState } from 'react';
import { subscribeDialogs, settleDialog } from './dialogs.js';
export default function DialogHost() {
  const [request, setRequest] = useState(null),
    [value, setValue] = useState('');
  const ref = useRef(null);
  useEffect(() => subscribeDialogs(next => {
    setRequest(next);
    setValue(next?.defaultValue || '');
  }), []);
  useEffect(() => {
    if (request && !ref.current.open) ref.current.showModal();else if (!request && ref.current.open) ref.current.close();
  }, [request]);
  const password = /password/i.test(request?.message || '');
  return <dialog className="mp-dialog" aria-labelledby="dialog-title" aria-describedby="dialog-message" ref={ref} onCancel={e => {
    e.preventDefault();
    settleDialog(null);
  }}><form onSubmit={e => {
      e.preventDefault();
      settleDialog(request?.kind === 'prompt' ? value : true);
    }}>
 <h2 id="dialog-title">{request?.kind === 'prompt' ? 'Enter details' : request?.kind === 'alert' ? 'Action result' : 'Confirm action'}</h2><p id="dialog-message">{request?.message}</p>
 {request?.kind === 'prompt' ? <label>Value<input aria-label={request.message} type={password ? 'password' : 'text'} autoComplete={password ? 'new-password' : 'off'} value={value} onChange={e => setValue(e.target.value)} autoFocus /></label> : null}
 <footer>{request?.kind !== 'alert' ? <button type="button" autoFocus={request?.kind === 'confirm'} onClick={() => settleDialog(null)}>Cancel</button> : null}<button className="primary" type="submit">{request?.kind === 'alert' ? 'Close' : request?.kind === 'prompt' ? 'Continue' : 'Confirm'}</button></footer>
 </form></dialog>;
}
