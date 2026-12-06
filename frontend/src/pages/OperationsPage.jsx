import { useState,useEffect } from 'react';
import { api } from '../lib/api.js';
import { ROUTES } from '../app/routes.js';
import { pagesForSession } from '../app/pagesForSession.js';
import PageHeader from '../components/ui/PageHeader.jsx';
import Notice from '../components/ui/Notice.jsx';
export default function OperationsPage({session}) {
 const [data,setData]=useState(null),[error,setError]=useState('');const allowed=pagesForSession(session);
 useEffect(()=>{if(window.location.hash==='#hosting-health'&&session.role==='admin'){window.location.replace('/analytics?view=health');return;}api('/onboarding').then(setData).catch(e=>setError(e.message));},[]);
 return <><PageHeader title="Getting started" description="Follow the checklist to prepare your account and websites."><a className="primary" href="/websites">Manage websites</a></PageHeader><Notice tone="error">{error}</Notice><section className="ops-card"><h2>Your setup checklist</h2><div className="ops-row"><div><strong>Protect your account</strong><p>{data?.mfa_enabled?'Two-factor authentication is enabled.':'Set up two-factor authentication and save recovery codes.'}</p></div><a className="secondary" href="/account-security">Account security</a></div><div className="setup-checklist">{!data?<p>Loading checklist…</p>:!data.domains.length?<p>Add your first website to continue.</p>:data.domains.map(site=><article key={site.domain}><h3>{site.domain}</h3>{site.steps.filter(step=>allowed.includes(step.page)).map(step=><div className="ops-row" key={step.label}><span>{step.done?'✓':'○'} {step.label}</span><a className="secondary" href={ROUTES[step.page]}>{step.done?'Review':'Set up'}</a></div>)}</article>)}</div><p>{data?.note}</p></section></>;
}
