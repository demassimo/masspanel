import { date, label } from './format.js';
export default function MailHealth({
  data,
  busy,
  act,
  verify
}) {
  return <>      <section className="health-section"><h3>Mail connections and identity</h3><p>Hourly checks of local SMTP and IMAP greetings and trusted TLS certificates. These checks do not send email or prove inbox delivery.</p>{data.mail ? <><small>Last checked: {date(data.mail.checked_at)}</small>{data.mail.checks.map(check => <div className="ops-row" key={check.name}><div><strong>{check.name}</strong><p>{check.detail}</p></div><span className={`health-badge ${check.status === 'pass' ? 'good' : 'attention'}`}>{check.status}</span></div>)}</> : <p>Waiting for the first mail service check.</p>}</section>
</>;
}
