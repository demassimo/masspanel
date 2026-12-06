import {useHostingHealth} from '../features/health/useHostingHealth.js';
import SiteChecks from '../features/health/SiteChecks.jsx';
import MailHealth from '../features/health/MailHealth.jsx';
import RestoreTests from '../features/health/RestoreTests.jsx';
import Notice from '../components/ui/Notice.jsx';
import '../health.css';
export default function HostingHealth({session,mode='sites'}) {
 const state=useHostingHealth(session);const Component=mode==='mail'?MailHealth:mode==='restore'?RestoreTests:SiteChecks;
 return <article className="ops-card hosting-health" id="hosting-health"><Notice tone="error">{state.error}</Notice><Notice>{state.notice}</Notice>{!state.data?<p role="status">Loading health history…</p>:<Component {...state}/>}</article>;
}
