import { useEffect, useRef } from 'react';
export function Drawer({
  title,
  onClose,
  children,
  className = ''
}) {
  const ref = useRef(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const node = ref.current;
    const focus = document.activeElement;
    node.showModal();
    return () => {
      node.close();
      focus?.focus();
    };
  }, []);
  return <dialog ref={ref} className={`drawer mp-drawer ${className}`} aria-label={title} onCancel={e => {
    e.preventDefault();
    close.current();
  }}>
 <header><h2>{title}</h2><button type="button" aria-label="Close" onClick={onClose}>×</button></header>{children}</dialog>;
}
