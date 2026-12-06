import { useState } from 'react';
import { strongMailboxPassword } from './strongMailboxPassword.js';
export function PasswordEditor({
  value,
  onChange,
  required = false,
  placeholder = ''
}) {
  const [visible, setVisible] = useState(false);
  const generate = () => onChange(strongMailboxPassword());
  return <div className="mail-password-editor"><input type={visible ? 'text' : 'password'} autoComplete="new-password" value={value} onChange={e => onChange(e.target.value)} minLength="12" required={required} placeholder={placeholder} /><div><button type="button" className="secondary" onClick={generate}>Generate strong password</button><button type="button" className="secondary" onClick={() => setVisible(!visible)}>{visible ? 'Hide' : 'Show'}</button><button type="button" className="secondary" disabled={!value} onClick={() => navigator.clipboard?.writeText(value)}>Copy</button></div></div>;
}
