export default function Notice({
  children,
  tone = 'info'
}) {
  return children ? <div className={`mp-notice ${tone}`} role={tone === 'error' ? 'alert' : 'status'}>{children}</div> : null;
}
