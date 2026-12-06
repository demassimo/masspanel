import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
export default function ActionMenu({
  label = 'More actions',
  items
}) {
  const [open, setOpen] = useState(false),
    [position, setPosition] = useState({
      top: 0,
      left: 0
    });
  const trigger = useRef(null),
    menu = useRef(null),
    id = useId();
  useEffect(() => {
    if (!open) return;
    const box = trigger.current.getBoundingClientRect();
    setPosition({
      top: Math.max(8, Math.min(box.bottom + 6, window.innerHeight - items.length * 44 - 24)),
      left: Math.max(8, Math.min(box.right - 230, window.innerWidth - 238))
    });
    const close = e => {
      if (!menu.current?.contains(e.target) && !trigger.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener('pointerdown', close);
    return () => document.removeEventListener('pointerdown', close);
  }, [open, items.length]);
  useEffect(() => {
    if (open) menu.current?.querySelector('button:not(:disabled),a')?.focus();
  }, [open]);
  function keydown(e) {
    if (e.key === 'Escape') {
      setOpen(false);
      trigger.current.focus();
    }
    if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
      e.preventDefault();
      const options = [...menu.current.querySelectorAll('button:not(:disabled),a')];
      let index = options.indexOf(document.activeElement);
      index = e.key === 'Home' ? 0 : e.key === 'End' ? options.length - 1 : (index + (e.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
      options[index]?.focus();
    }
  }
  return <><button ref={trigger} aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen(!open)}>{label}<span aria-hidden="true">⌄</span></button>{open ? createPortal(<div className="mp-action-menu" role="menu" aria-label={label} id={id} ref={menu} style={position} onKeyDown={keydown} onBlur={e => {
      if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
    }}>{items.map((item, i) => item.href ? <a role="menuitem" key={i} href={item.href}>{item.label}</a> : <button role="menuitem" key={i} disabled={item.disabled} className={item.danger ? 'danger' : ''} onClick={() => {
        setOpen(false);
        trigger.current?.focus();
        item.action();
      }}>{item.label}</button>)}</div>, document.body) : null}</>;
}
