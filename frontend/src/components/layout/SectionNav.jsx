import { navigationFor } from '../../app/navigation.js';
import { pageLabel } from '../../app/pageLabel.js';
import { ROUTES } from '../../app/routes.js';
export default function SectionNav({
  session,
  page
}) {
  const group = navigationFor(session).find(group => group.pages.includes(page));
  if (!group || group.pages.length < 2) return null;
  return <nav className="section-nav" aria-label={`${group.label} tools`}>{group.pages.map(id => <a key={id} href={ROUTES[id]} aria-current={id === page ? 'page' : undefined}>{pageLabel[id]}</a>)}</nav>;
}
