import AutomationRules from '../features/automation/AutomationRules.jsx';
import MaintenancePanel from '../features/automation/MaintenancePanel.jsx';
import FeatureTabs from '../components/ui/FeatureTabs.jsx';
import PageHeader from '../components/ui/PageHeader.jsx';
export default function AutomationPage({session}) {const view=new URLSearchParams(window.location.search).get('view')==='maintenance'?'maintenance':'rules';return <><FeatureTabs current={view} items={[{id:'rules',label:'Rules & webhooks',href:'/automation'},{id:'maintenance',label:'Automatic maintenance',href:'/automation?view=maintenance'}]}/>{view==='rules'?<AutomationRules session={session}/>:<><PageHeader title="Automatic maintenance" description="Manage routine background work from one place."/><MaintenancePanel session={session}/></>}</>;}
