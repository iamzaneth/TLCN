import { useId, type ReactNode } from 'react'

/** Keep panel IDs available to the tablist, and mount content when needed. */
export function ExpertTabs({ label, value, onChange, items, keepMounted }: { label: string; value: string; onChange: (key: string) => void; items: { key: string; label: string; content: ReactNode }[]; keepMounted?: string }) {
  const id = useId()
  const selected = items.some(item => item.key === value) ? value : items[0]?.key
  return <div className="ex-tabs">
    <div role="tablist" aria-label={label} className="ex-local-tabs" onKeyDown={event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
      event.preventDefault()
      const index = items.findIndex(item => item.key === selected)
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + items.length) % items.length
      onChange(items[next].key)
      document.getElementById(`${id}-${items[next].key}-tab`)?.focus()
    }}>{items.map(item => <button key={item.key} type="button" id={`${id}-${item.key}-tab`} role="tab" aria-selected={item.key === selected} aria-controls={`${id}-${item.key}-panel`} tabIndex={item.key === selected ? 0 : -1} onClick={() => onChange(item.key)}>{item.label}</button>)}</div>
    {items.map(item => <div key={item.key} id={`${id}-${item.key}-panel`} role="tabpanel" tabIndex={0} aria-labelledby={`${id}-${item.key}-tab`} hidden={item.key !== selected}>{(item.key === selected || item.key === keepMounted) && item.content}</div>)}
  </div>
}
