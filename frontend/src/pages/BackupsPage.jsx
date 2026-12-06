import { Backups } from '../features/backups/Backups.jsx';
import HostingHealth from './HostingHealth.jsx';
import FeatureTabs from '../components/ui/FeatureTabs.jsx';
import PageHeader from '../components/ui/PageHeader.jsx';
export default function BackupsPage({session}) {const admin=session.role==='admin',view=admin&&new URLSearchParams(window.location.search).get('view')==='tests'?'tests':'files';return <>{admin?<FeatureTabs current={view} items={[{id:'files',label:'Website backups',href:'/backups'},{id:'tests',label:'Restore tests',href:'/backups?view=tests'}]}/>:null}{view==='files'?<Backups session={session}/>:<><PageHeader title="Backup restore tests" description="Verify that local website-file archives can be read back safely."/><HostingHealth session={session} mode="restore"/></>}</>;}
