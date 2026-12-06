import { Emails } from '../features/mail/Emails.jsx';
import EmailDiagnostics from '../features/mail/EmailDiagnostics.jsx';
import HostingHealth from './HostingHealth.jsx';
import FeatureTabs from '../components/ui/FeatureTabs.jsx';
import PageHeader from '../components/ui/PageHeader.jsx';
export default function MailPage({session}) {const view=new URLSearchParams(window.location.search).get('view')==='diagnostics'?'diagnostics':'mailboxes';return <><FeatureTabs current={view} items={[{id:'mailboxes',label:'Mailboxes',href:'/mail'},{id:'diagnostics',label:'Diagnostics',href:'/mail?view=diagnostics'}]}/>{view==='mailboxes'?<Emails session={session}/>:<><PageHeader title="Email diagnostics" description="Check DNS, service connections and mail identity."/><EmailDiagnostics session={session}/>{session.role==='admin'?<HostingHealth session={session} mode="mail"/>:null}</>}</>;}
