export default function FeatureTabs({
  items,
  current
}) {
  return <nav className="feature-tabs" aria-label="Section views">{items.map(item => <a key={item.id} href={item.href} aria-current={current === item.id ? 'page' : undefined}>{item.label}</a>)}</nav>;
}
