export default function Status({
  children,
  tone = 'neutral'
}) {
  return <span className={`mp-status ${tone}`}><span aria-hidden="true">{tone === 'success' ? '✓' : tone === 'warning' ? '!' : '•'}</span>{children}</span>;
}
