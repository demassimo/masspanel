import { useId } from 'react';
export default function ContextTabs({
  items,
  value,
  onChange,
  label = 'Views'
}) {
  const id = useId();
  function keys(e, index) {
    const delta = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = (index + delta + items.length) % items.length;
    onChange(items[next].id);
    e.currentTarget.parentElement.children[next].focus();
  }
  return <div className="context-tabs" role="tablist" aria-label={label}>{items.map((item, i) => <button id={`${id}-${item.id}`} key={item.id} role="tab" aria-selected={value === item.id} tabIndex={value === item.id ? 0 : -1} onKeyDown={e => keys(e, i)} onClick={() => onChange(item.id)}>{item.label}</button>)}</div>;
}
