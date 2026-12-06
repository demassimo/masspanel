import AnalyticsPage from '../../pages/AnalyticsPage.jsx';
import HostingHealth from '../../pages/HostingHealth.jsx';
import ServerAlerts from '../health/ServerAlerts.jsx';
import FeatureTabs from '../../components/ui/FeatureTabs.jsx';
import PageHeader from '../../components/ui/PageHeader.jsx';
export default function AnalyticsWorkspace({
  session
}) {
  const options = [['traffic', 'Website traffic'], ['resources', 'Server resources'], ['activity', 'Activity atlas'], ['health', 'Health & incidents'], ['crypto', 'Connection security']];
  const query = new URLSearchParams(window.location.search).get('view');
  const view = options.some(([id]) => id === query) ? query : 'traffic';
  return <><FeatureTabs current={view} items={options.map(([id, label]) => ({
      id,
      label,
      href: `/analytics?view=${id}`
    }))} />{view === 'health' ? <><PageHeader title="Hosting health" description="Website checks, incidents and server alerts." /><HostingHealth session={session} /><ServerAlerts session={session} /></> : <AnalyticsPage session={session} view={view} />}</>;
}
